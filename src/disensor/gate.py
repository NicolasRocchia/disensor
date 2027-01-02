"""CI gate: validates the residue declarations a PR adds and applies policy.

Everything the gate decides comes from git objects in the range
`merge_base..head`, never from the working tree and never from the whole tree.
That is the difference between asking "does this repository contain a valid
declaration" and asking "did this PR declare what it is merging", which is the
only question worth a green check.

Per artifact (on top of R0 to R16 of rules.py):
  G2: the artifact level matches the level declared in the repository.
  G3: Level A blocked while governance is not validated (section 3.1).
  G4: confinement policy per level (section 10).
  G5: the reviewed commit belongs to this PR (descendant of the merge base and
      ancestor of the head), and for a diff gate the reviewed base is the merge
      base: a diff review identifies the pair, not a loose head.

Per PR:
  G1: at least one valid declaration added by this PR.
  G6: coverage. Every changed ordinary path is covered by an artifact whose gate
      the scope policy accepts for it and that qualifies for it, meaning the path
      did not change between the reviewed commit and the head.
  G7: integration witness. Coverage alone is satisfiable by a mosaic: two side
      branches reviewed separately and merged without reviewing the integration,
      where each artifact qualifies for its own path and nobody ever saw the
      combined tree. So one artifact must qualify for every changed path the
      scope policy demands a review for. A path the policy exempts asks for no
      declaration and does not unseat the witness either. One that changed after
      the review does, even if it went back to its state at the base and left the
      diff of the PR: the tree that is merged is not the one reviewed.
  G8: evidence is append-only, and event ids are unique against history.
  G9: a declaration the PR adds states the current schema version. Superseded
      versions stay readable so history is never rewritten; that readability is
      not a way to keep emitting under the older, weaker rules.
  G10: plan follow-up. Every commitment of a plan this PR declares has a row
      with its current fingerprint in a diff declaration that witnesses the PR,
      and no row answers a pair that is not one. Without plans and without
      rows it does nothing; without a diff witness it says it did not evaluate.
  G11: independence floor, off unless the policy sets `minimum_independence`.
      With it, a declaration none of whose reviewers comes from another family
      than the generator stays as a record and covers nothing: it does not
      count for G1, G6, G7 or G10.

The honest limit inherited from the protocol has not moved: the machine detects
the empty field and the generic marker, not the false declaration.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import traceback
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from . import gitctx
from .commitments import commitments_of
from .cost import reviewer_floor_warning
from .render import MARKER, md_code, md_literal, render_comment
from .report import after_gate
from .rules import CURRENT, validate_artifact
from .scope import DEFAULT_SCOPE, ScopeError, accepts_for, floor_patterns, validate_scope

DEFAULT_CONFIG: dict[str, Any] = {
    "criticality_level": "B",
    "level_A_enabled": False,
    "gate": {
        "required": True,
        "level_A_accepted_confinement": ["permissions", "sandbox"],
        "warn_unverified_confinement": True,
        "scope": DEFAULT_SCOPE,
    },
}

V01_CONFIG_KEYS = {"nivel_criticidad", "nivel_A_habilitado"}

KNOWN_CONFIG_KEYS = {"criticality_level", "level_A_enabled", "gate"}
# Una sola fuente: la version vigente la fija el validador, que es quien la
# aplica. Dos constantes con el mismo nombre en dos modulos derivan sin aviso.
CURRENT_SCHEMA = CURRENT

KNOWN_GATE_KEYS = {
    "required", "level_A_accepted_confinement", "warn_unverified_confinement", "scope", "minimum_independence",
}

UNDECIDABLE = 6


class GateFailure(Exception):
    """The gate cannot reach a verdict, so it refuses to give a green check."""


def event_key(raw) -> str:
    """Comparable identity of an event.

    The same UUID has many textual forms (upper case, no dashes, braces, a urn:
    prefix, a trailing space) and the schema declares `format: uuid` without the
    validator asserting it, so comparing raw strings lets a new artifact reuse a
    historical id just by writing it differently.
    """
    text = str(raw).strip()
    # `uuid.UUID` accepts `urn:uuid:` in lower case only, while both the URI
    # scheme and the URN namespace are case insensitive (RFC 3986, RFC 8141), so
    # `URN:UUID:<id>` is the same identity.
    if text[:9].casefold() == "urn:uuid:":
        text = text[9:]
    # RFC 8141 ignores the r-component, q-component and fragment when deciding
    # URN equivalence, so `<uuid>#x` is the same identity as `<uuid>`. Without
    # this, a historical id written that way keys differently from the canonical
    # one and a new artifact reuses it unnoticed.
    for separator in ("?+", "?=", "#"):
        text = text.split(separator, 1)[0]
    try:
        return str(uuid.UUID(text))
    except (ValueError, AttributeError, TypeError):
        # Not a UUID at all, which the schema should not allow. Casefolding errs
        # towards collision, and a false collision blocks a PR while a missed one
        # lets an id be reused: between the two, the gate fails closed.
        return text.casefold()


def is_canonical_uuid(raw) -> bool:
    """Whether an id is a UUID in its one canonical spelling.

    Comparing `event_key(x) == x` is not enough: for a string that is not a UUID
    at all the fallback is the identity, so `not-a-uuid-at-all` and `` would pass
    a check written that way. The parse has to be explicit.
    """
    text = str(raw).strip()
    try:
        return str(uuid.UUID(text)) == raw
    except (ValueError, AttributeError, TypeError):
        return False


@dataclass
class Artifact:
    path: str
    data: dict
    errors: list[str] = field(default_factory=list)
    changed_after: set[str] = field(default_factory=set)
    in_range: bool = False
    reviewed_head: str = ""
    range_reason: str = ""

    @property
    def event(self) -> dict:
        return self.data.get("event", {})

    @property
    def gate(self) -> str:
        return self.event.get("gate", "")

    @property
    def event_id(self) -> str:
        return self.event.get("event_id", "")

    @property
    def valid(self) -> bool:
        return not self.errors

    def qualifies_for(self, path: str) -> bool:
        """The reviewer saw this path in its final state."""
        return self.in_range and path not in self.changed_after


def canonical_repo_path(raw: str, root: Path, label: str) -> str:
    """A repo-relative path that cannot escape the repository.

    `directory: "."` would put the whole repository inside the exempt zone and
    no file would ever count as code, so it is rejected outright.
    """
    if raw is None or not str(raw).strip():
        raise GateFailure(f"{label}: empty path")
    text = str(raw).replace("\\", "/").strip()
    if ":" in text:
        # Drive letters, and git pathspec magic such as `:(top)`, which would make
        # the path mean something other than a plain repository-relative path.
        raise GateFailure(f"{label}: '{raw}' must be a plain repository-relative path")
    pure = PurePosixPath(text)
    if pure.is_absolute():
        raise GateFailure(f"{label}: '{raw}' must be relative to the repository root")
    parts = [p for p in pure.parts if p != "."]
    if any(p == ".." for p in parts):
        raise GateFailure(f"{label}: '{raw}' must not escape the repository")
    if not parts:
        raise GateFailure(
            f"{label}: '{raw}' resolves to the repository root. The evidence directory has to be "
            "a real subdirectory, otherwise every file in the repository falls inside it and "
            "nothing counts as code."
        )
    return "/".join(parts)


def _level_a_without_coverage(config: dict | None) -> bool:
    """La combinacion que el nivel A no admite. `None` es una config ilegible."""
    if not isinstance(config, dict):
        return False
    return (config.get("criticality_level") == "A"
            and config.get("gate", {}).get("required") is False)


def _refuse_level_a_without_coverage(config: dict, where: str) -> None:
    """En nivel A, apagar la cobertura no es una preferencia: la vacia.

    Con `gate.required=false`, un PR de codigo sin declaracion no crea ningun
    revisor sobre el que comprobar el piso, asi que la exigencia de familia
    distinta y endurecimiento probado no se aplica a nada y el gate queda verde.
    El nivel A esta reservado para lo que no se puede deshacer: o significa lo
    que dice o no significa nada.
    """
    if config.get("criticality_level") != "A":
        return
    if config.get("gate", {}).get("required") is False:
        raise GateFailure(
            f"{where}: Level A with gate.required=false. Turning coverage off leaves no "
            "declaration to check the floor against, so the level that demands a cross-family "
            "reviewer with tested hardening would demand it of nothing. Lower the level or "
            "leave coverage on"
        )


def validate_config_shape(config: dict, where: str) -> None:
    old = V01_CONFIG_KEYS & set(config)
    if old:
        raise GateFailure(
            f"{where}: v0.1 Spanish keys found ({', '.join(sorted(old))}). "
            "disensor 0.2 renamed the configuration to English: nivel_criticidad -> "
            "criticality_level, nivel_A_habilitado -> level_A_enabled. "
            "Failing loudly instead of silently applying defaults."
        )
    unknown = set(config) - KNOWN_CONFIG_KEYS
    if unknown:
        raise GateFailure(f"{where}: unknown keys ({', '.join(sorted(unknown))})")
    gate = config.get("gate", {})
    if not isinstance(gate, dict):
        raise GateFailure(f"{where}: 'gate' must be an object")
    unknown_gate = set(gate) - KNOWN_GATE_KEYS
    if unknown_gate:
        raise GateFailure(f"{where}: unknown keys under 'gate' ({', '.join(sorted(unknown_gate))})")
    if "criticality_level" in config and config["criticality_level"] not in ("A", "B", "C"):
        raise GateFailure(f"{where}: criticality_level must be A, B or C")
    # Types are checked one by one and not merely "present": a string
    # `level_A_enabled: "false"` is truthy, so an invalid configuration would
    # switch governance on instead of failing closed, and a string in
    # `level_A_accepted_confinement` turns the `in` check into a substring search.
    kind: type
    for key, kind, kind_name in (
        ("level_A_enabled", bool, "a boolean"),
    ):
        if key in config and not isinstance(config[key], kind):
            raise GateFailure(f"{where}: {key} must be {kind_name}")
    for key, kind, kind_name in (
        ("required", bool, "a boolean"),
        ("warn_unverified_confinement", bool, "a boolean"),
        ("level_A_accepted_confinement", list, "a list"),
    ):
        if key in gate and not isinstance(gate[key], kind):
            raise GateFailure(f"{where}: gate.{key} must be {kind_name}")
    for mode in gate.get("level_A_accepted_confinement", []):
        if not isinstance(mode, str):
            raise GateFailure(f"{where}: gate.level_A_accepted_confinement must hold strings")
    if "minimum_independence" in gate and gate["minimum_independence"] != "cross_family":
        raise GateFailure(
            f"{where}: gate.minimum_independence must be \"cross_family\", or be left out to demand nothing"
        )
    try:
        validate_scope(gate.get("scope", DEFAULT_SCOPE))
    except ScopeError as exc:
        raise GateFailure(f"{where}: {exc}") from exc


def merge_config(raw: dict) -> dict:
    combined = {k: v for k, v in DEFAULT_CONFIG.items() if k != "gate"}
    combined.update({k: v for k, v in raw.items() if k != "gate"})
    gate = dict(DEFAULT_CONFIG["gate"])
    gate.update(raw.get("gate", {}))
    combined["gate"] = gate
    return combined


def load_config_at(rev: str, config_path: str, repo_dir: Path) -> tuple[dict, str]:
    """Policy as of the current tip of the target branch.

    Reading it from the target and not from the head is what makes a PR that
    changes the policy be judged by the previous one, and it dissolves the
    deadlock of the obvious alternative, where the PR that relaxes the
    configuration is rejected by the very rule it is trying to change.

    From the *tip* and not from the merge base, which is a different question:
    the merge base is as old as the branch, so a branch created before the
    repository tightened its policy would drag the weaker one along and be judged
    by a rule the target abandoned. The scope of the PR is measured against the
    merge base; the policy in force is the one the target has today.
    """
    if not gitctx.path_exists(rev, config_path, repo_dir):
        return merge_config({}), (
            f"no {config_path} on the target branch: safe defaults apply "
            "(gate required, level B, everything demands a diff review)"
        )
    raw = json.loads(gitctx.show_text(rev, config_path, repo_dir))
    if not isinstance(raw, dict):
        raise GateFailure(f"{config_path} on the target branch is not an object")
    validate_config_shape(raw, f"{config_path} (target branch)")
    return merge_config(raw), f"policy read from {config_path} at the tip of the target branch"


GITHUB_API = "https://api.github.com"
_OID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


SIN_VEREDICTO = "Without the current base of the pull request there is no verdict"


@dataclass(frozen=True)
class PullRequest:
    number: int
    repo: str
    base_ref: str
    head_sha: str


def _event() -> object:
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if not (event_path and Path(event_path).exists()):
        return {}
    with open(event_path, encoding="utf-8") as f:
        return json.load(f)


def _api_json(path: str, what: str) -> object:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise GateFailure(
            f"the gate reads {what} from the GitHub API, and GITHUB_TOKEN is not set. Pass the "
            "token, as the action does, or explicit --base and --head"
        )
    api = (os.environ.get("GITHUB_API_URL") or GITHUB_API).rstrip("/")
    req = urllib.request.Request(f"{api}{path}", headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "disensor-gate",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        raise GateFailure(
            f"the GitHub API answered HTTP {exc.code} to reading {what}. {SIN_VEREDICTO}"
        ) from exc
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as exc:
        raise GateFailure(f"the GitHub API could not be read for {what} ({exc}). {SIN_VEREDICTO}") from exc


def current_pull_request(event: dict) -> PullRequest:
    pr = event.get("pull_request") or {}
    number = pr.get("number") if isinstance(pr, dict) else None
    repository = event.get("repository") or {}
    repo = os.environ.get("GITHUB_REPOSITORY") or (
        repository.get("full_name") if isinstance(repository, dict) else None
    )
    if not isinstance(number, int) or isinstance(number, bool) or not isinstance(repo, str) or not repo:
        raise GateFailure(
            "the event names no pull request number or no repository, so the current base of "
            "the pull request cannot be read"
        )
    que = f"pull request #{number} of {repo}"
    data = _api_json(f"/repos/{repo}/pulls/{number}", que)
    if not isinstance(data, dict):
        data = {}
    base = data.get("base")
    head = data.get("head")
    base_repo = base.get("repo") if isinstance(base, dict) else None
    base_ref = base.get("ref") if isinstance(base, dict) else None
    head_sha = head.get("sha") if isinstance(head, dict) else None
    if not (
        data.get("number") == number
        and isinstance(base_repo, dict)
        and isinstance(base_repo.get("full_name"), str)
        and base_repo["full_name"].lower() == repo.lower()
        and isinstance(base_ref, str) and base_ref
        and isinstance(head_sha, str) and _OID.fullmatch(head_sha)
    ):
        raise GateFailure(
            f"the GitHub API answered for {que} with something that is not that pull request. "
            f"{SIN_VEREDICTO}"
        )
    return PullRequest(number=number, repo=repo, base_ref=base_ref, head_sha=head_sha)


def branch_tip(repo: str, branch: str) -> str:
    # La punta de la rama y no el `base.sha` del pull request: de ese no esta
    # probado que siga cada push al destino, y la politica que manda es la de
    # la punta sobre la que se va a mergear.
    que = f"the branch {branch} of {repo}"
    data = _api_json(f"/repos/{repo}/git/ref/heads/{urllib.parse.quote(branch, safe='/')}", que)
    obj = data.get("object") if isinstance(data, dict) else None
    sha = obj.get("sha") if isinstance(obj, dict) else None
    if not (
        isinstance(data, dict)
        and data.get("ref") == f"refs/heads/{branch}"
        and isinstance(obj, dict) and obj.get("type") == "commit"
        and isinstance(sha, str) and _OID.fullmatch(sha)
    ):
        raise GateFailure(
            f"the GitHub API answered for {que} with something that is not the tip of that "
            f"branch. {SIN_VEREDICTO}"
        )
    return sha


def pr_range(base: str | None, head: str | None) -> tuple[str | None, str | None, bool]:
    # Un rango explicito no vuelve soportada a la cola: un workflow que le pasa
    # al gate el base_sha y el head_sha del grupo pide justo lo que no se juzga.
    queued = os.environ.get("GITHUB_EVENT_NAME") == "merge_group"
    if base and head and not queued:
        return base, head, False
    event = {} if queued else _event()
    if queued or (isinstance(event, dict) and "merge_group" in event):
        raise GateFailure(
            "this is a merge_group event, and the merge queue is not supported. The range of a "
            "merge group can gather several pull requests, so membership, coverage and the "
            "integration witness (G5 to G7) would be judged over commits no pull request gate "
            "saw together. Run the gate on pull_request with a strict required check; a queue "
            "that waits for this check will not get a verdict from it."
        )
    if isinstance(event, dict) and event:
        pr = event.get("pull_request") or {}
        head = head or (pr.get("head") or {}).get("sha")
        # La base no sale del payload: un re-run lo reusa entero, y tras un
        # cambio de destino su base es la de otra rama, con otra politica.
        if not base and pr:
            actual = current_pull_request(event)
            return branch_tip(actual.repo, actual.base_ref), head, True
        return base, head, False
    return base, head, False


def is_immediate_json(path: str, evidence_root: str) -> bool:
    """Whether a path git lists is a `.json` directly under the evidence directory.

    The one reading of "this could be a declaration" by its place, shared by
    what a PR adds and by the history its ids are checked against. A
    subdirectory is not evidence in either: its files enter as ordinary
    changes, so they cannot later count as records the gate has to parse.
    """
    prefix = evidence_root + "/"
    relative = path[len(prefix):] if path.startswith(prefix) else ""
    return bool(relative) and "/" not in relative and relative.endswith(".json")


REGULAR_FILE_MODES = ("100644", "100755")


def evidence_files(rev: str, evidence_root: str, repo_dir: Path) -> list[tuple[str, str]]:
    """(oid, path) of the files at `rev` that can be declarations.

    Place and kind, as `classify_changes` reads what a PR adds: an immediate
    `.json` that is a regular file. Every reader of the evidence at a
    revision goes through here, the ids the gate takes as used, the panel and
    the report. A symlink or a gitlink under such a name entered as an
    ordinary change. Read as history it failed every later PR, and no PR
    could take it out, because removing what is under the evidence directory
    is a mutation; and git hands over the blob of a symlink like any other,
    so one whose target text is a declaration would be shown as evidence the
    gate never admitted.
    """
    return [(oid, path) for mode, oid, path in gitctx.tree_files(rev, evidence_root, repo_dir)
            if mode in REGULAR_FILE_MODES and is_immediate_json(path, evidence_root)]


def classify_changes(
    status: dict[str, str], evidence_root: str, merge_base: str, head: str, repo_dir: Path,
) -> tuple[list[str], list[str], list[str]]:
    """Split the changed paths into new artifacts, evidence mutations and code.

    Anything added under the evidence directory that is not an immediate regular
    `.json` blob is classified as an ordinary change. Otherwise the evidence
    directory becomes a place to park code where the gate does not look.
    """
    new_artifacts: list[str] = []
    mutations: list[str] = []
    ordinary: list[str] = []
    prefix = evidence_root + "/"
    for path in sorted(status):
        if not path.startswith(prefix):
            ordinary.append(path)
            continue
        if gitctx.path_exists(merge_base, path, repo_dir):
            mutations.append(path)
            continue
        entry = gitctx.tree_entry(head, path, repo_dir)
        if is_immediate_json(path, evidence_root) and entry is not None and entry[0] in REGULAR_FILE_MODES:
            new_artifacts.append(path)
        else:
            ordinary.append(path)
    return new_artifacts, mutations, ordinary


def pr_declarations(artifacts: list[Artifact], new_paths: list[str], evidence_root: str, merge_base: str,
                    head: str, repo_dir: Path) -> set[str]:
    # Ademas de las nuevas, las que el PR agrego y saco antes del merge: es lo
    # que se hace con una que quedo fuera de rango tras mergear el destino, y
    # como no esta ni en la base ni en el head no toca el arbol que se mergea.
    # Solo si lo que vio cada revision que la tiene detras era una declaracion:
    # un JSON cualquiera bajo la evidencia puede ser algo que el codigo lee.
    out = set(new_paths)
    for path in set().union(*(a.changed_after for a in artifacts)) - out:
        if (is_immediate_json(path, evidence_root)
                and not gitctx.path_exists(merge_base, path, repo_dir)
                and not gitctx.path_exists(head, path, repo_dir)
                and all(_was_declaration(a.reviewed_head, path, repo_dir)
                        for a in artifacts if path in a.changed_after)):
            out.add(path)
    return out


def _was_declaration(rev: str, path: str, repo_dir: Path) -> bool:
    entry = gitctx.tree_entry(rev, path, repo_dir)
    if entry is None or entry[0] not in REGULAR_FILE_MODES:
        return False
    try:
        data = json.loads(gitctx.show_text(rev, path, repo_dir))
    except (json.JSONDecodeError, gitctx.GitError, UnicodeDecodeError):
        return False
    if not isinstance(data, dict) or validate_artifact(data):
        return False
    event = data.get("event")
    event_id = event.get("event_id") if isinstance(event, dict) else None
    return is_canonical_uuid(event_id) and PurePosixPath(path).name == f"{event_id}.json"


def check_range_membership(a: Artifact, merge_base: str, head: str, repo_dir: Path) -> None:
    """G5, for every gate and not only for diff.

    Without this a plan or an architecture artifact can qualify while pointing at
    a side commit, or at one that has nothing to do with this PR.
    """
    declared = a.event.get("head_commit", "")
    try:
        reviewed_head = gitctx.resolve_declared_commit(declared, repo_dir)
    except gitctx.GitError as exc:
        a.range_reason = f"[G5] reviewed commit {declared} does not resolve in this repository: {exc}"
        return
    if not gitctx.is_ancestor(merge_base, reviewed_head, repo_dir) or not gitctx.is_ancestor(reviewed_head, head, repo_dir):
        a.range_reason = f"[G5] reviewed commit {declared} is not part of this PR"
        return
    if a.gate == "diff":
        declared_base = a.event.get("base_commit")
        if not declared_base:
            a.range_reason = (
                "[G5] diff gate without base_commit: a diff review identifies the pair "
                "(reviewed base, reviewed head), not a loose head"
            )
            return
        try:
            reviewed_base = gitctx.resolve_declared_commit(declared_base, repo_dir)
        except gitctx.GitError as exc:
            a.range_reason = f"[G5] base_commit {declared_base} does not resolve in this repository: {exc}"
            return
        if reviewed_base != merge_base:
            a.range_reason = (
                f"[G5] the reviewed base ({declared_base}) is not the base of this PR "
                f"({merge_base[:7]}): the diff that is going to be merged is not the one reviewed"
            )
            return
    a.reviewed_head = reviewed_head
    a.changed_after = gitctx.changed_paths(reviewed_head, head, repo_dir)
    a.in_range = True


def judge_artifact(artifact: Artifact, path: str, config: dict, historical: set[str], merge_base: str,
                   head: str, repo_dir: Path, *, current_schema: bool = True) -> list[str]:
    """What one declaration a PR adds has to pass on its own, once its schema did.

    G9 (the current schema), G8 (a canonical id, the file named after it, the
    id unused in the evidence of the target and earlier in the PR), G2 and G3
    (the level), G4 (confinement and hardening in Level A) and G5 (the
    reviewed commits belong to the PR). The errors land in `artifact.errors`,
    the warnings come back, and `historical` gains the id when it is new.

    Shared with the branch walk of the report, which judges every merge of a
    branch the way the gate judged its PR. That walk passes
    `current_schema=False`: a superseded schema was the one in force when an
    old merge happened, and G9 exists to keep new evidence current, not to
    rewrite what the history looks like.
    """
    warnings: list[str] = []
    if artifact.errors:
        return warnings
    gate_cfg = config["gate"]
    # G9: the schema keeps reading superseded versions so that historical
    # declarations stay valid without being rewritten (evidence is
    # append-only). That readability must not become a way to keep emitting
    # under the older, weaker rules: what a PR ADDS declares the current
    # version. Same shape as G6, where a past declaration stays valid and
    # stops being sufficient.
    declared_version = artifact.data.get("schema") if isinstance(artifact.data, dict) else None
    if current_schema and declared_version != CURRENT_SCHEMA:
        artifact.errors.append(
            f"[G9] the declaration this PR adds states '{declared_version}' and the current "
            f"schema is {CURRENT_SCHEMA}. Superseded versions are still read so history is "
            f"never rewritten, but new evidence is emitted under the rules in force."
        )
        return warnings

    own: list[str] = []
    ev = artifact.event
    # A new artifact has to carry a canonical UUID, full stop. Chasing every
    # equivalent spelling instead (URN prefixes, the `?+`, `?=` and `#`
    # components RFC 8141 ignores, empty or blank ids) is a losing game while
    # the validator does not assert `format: uuid`. Demanding the canonical
    # form closes all of them at once, and `event_key` stays for reading
    # history, which may hold artifacts written before this rule existed.
    if not is_canonical_uuid(artifact.event_id):
        own.append(
            f"[G8] event_id '{artifact.event_id}' is not a canonical UUID. Identity has to have "
            "one spelling: otherwise the same event written differently looks like two."
        )
    # PurePosixPath: the path comes from git, where only `/` separates. With
    # Path, a backslash in the name is a separator on Windows and the verdict
    # depends on where the gate runs.
    if PurePosixPath(path).name != f"{artifact.event_id}.json":
        own.append(f"[G8] the file has to be named `{artifact.event_id}.json`")
    # Checked against history AND against the artifacts this same PR already
    # added: two files in one PR can spell the same id differently and each
    # one, on its own, looks unique.
    if event_key(artifact.event_id) in historical:
        own.append(
            f"[G8] event_id {artifact.event_id[:8]} already exists in the evidence of this "
            "repository or earlier in this PR: reusing it breaks the identity of the record"
        )
    else:
        historical.add(event_key(artifact.event_id))
    if ev.get("criticality_level") != config["criticality_level"]:
        own.append(
            f"[G2] artifact level ({ev.get('criticality_level')}) differs from the one declared "
            f"in the repository ({config['criticality_level']})"
        )
    if ev.get("criticality_level") == "A" and not config.get("level_A_enabled", False):
        own.append(
            "[G3] Level A blocked: data governance (section 10) is not validated in this "
            "repository (level_A_enabled=false). Applying the protocol at Level A in this "
            "situation is not half-compliance: it is a violation."
        )
    for r in artifact.data.get("actors", {}).get("reviewers", []):
        conf = r["confinement"]
        if ev.get("criticality_level") == "A" and conf["mode"] not in gate_cfg["level_A_accepted_confinement"]:
            own.append(
                f"[G4] reviewer {r['reviewer_id']}: confinement '{conf['mode']}' not admitted in "
                "Level A (the reviewer only reads, and that is guaranteed with permissions, not "
                "with the brief)"
            )
        if ev.get("criticality_level") == "A" and r.get("hardening") != "verified":
            # El campo es opcional en el esquema, asi que omitirlo evitaba
            # R12 y pasaba el nivel A: la exigencia vivia solo en el camino
            # feliz del runner, que es justo el que no recorre quien arma la
            # declaracion a mano.
            declarado = r.get("hardening", "not declared")
            own.append(
                f"[G4] reviewer {r['reviewer_id']}: hardening '{declarado}' in Level A. The "
                "level reserved for what cannot be undone demands a reviewer whose "
                "neutralisation of project instructions was tested, and that has to be "
                "declared"
            )
        if not conf["verified"] and gate_cfg.get("warn_unverified_confinement", True):
            warnings.append(
                f"{path}: confinement of reviewer {r['reviewer_id']} without post-run verification"
            )
    floor = reviewer_floor_warning(artifact.data)
    if floor:
        warnings.append(f"{path}: {floor}")

    check_range_membership(artifact, merge_base, head, repo_dir)
    if artifact.range_reason:
        own.append(artifact.range_reason)

    if own:
        artifact.errors = own
    return warnings


@dataclass(frozen=True)
class GateContext:
    """Rango y política ya resueltos: lo que hay que mirar antes de decidir nada."""

    root: Path
    evidence_root: str
    config_path: str
    base_oid: str
    head_oid: str
    merge_base: str
    config: dict
    policy_note: str
    status: dict
    new_paths: list
    mutations: list
    ordinary: list


@dataclass(frozen=True)
class ReviewRequirement:
    """Si este rango exige una declaración, y de qué compuerta.

    Tres estados y no un booleano, porque "no hace falta una ronda" y "el PR
    esta bien" son preguntas distintas: con `gate.required=false` y evidencia
    historica modificada no hace falta ronda nueva, y el gate falla igual. Un
    llamador que solo reciba si/no no puede distinguir "segui tranquilo" de
    "hay un problema anterior a la ronda".
    """

    status: str  # "not_required" | "required" | "blocked"
    code: str = ""  # gate_not_required | all_exempt | scope_demands | no_common_gate
    accepted_gates: tuple = ()
    reason: str = ""
    demanding: tuple = ()
    notes: tuple = ()


def resolve_context(directory, config_path, base, head, repo_dir: Path) -> GateContext:
    """Resuelve el rango y la politica del destino, o falla cerrado.

    El orden importa y es el mismo que usa el gate: primero el rango, despues
    la politica, porque la politica se lee de la punta del destino y no puede
    depender del rango que ella misma va a juzgar.
    """
    repo_dir = Path(repo_dir)
    root = gitctx.repo_root(repo_dir)
    evidence_root = canonical_repo_path(directory, root, "--directory")
    cfg_path = canonical_repo_path(config_path, root, "--config")

    base, head, base_from_api = pr_range(base, head)
    if not base or not head:
        raise GateFailure(
            "the PR range is missing. The gate runs on pull_request events, or with explicit "
            "--base and --head. Without a range there is nothing to decide, and a control that "
            "cannot decide does not pass."
        )
    try:
        base_oid = gitctx.resolve_commit(base, repo_dir)
    except gitctx.GitError as exc:
        if not base_from_api:
            raise
        raise GateFailure(
            f"the current base of the pull request, {base}, is not in this checkout: the target "
            "branch moved after it was fetched. Run the gate again"
        ) from exc
    head_oid = gitctx.resolve_commit(head, repo_dir)
    try:
        mb = gitctx.merge_base(base_oid, head_oid, repo_dir)
    except gitctx.GitError as exc:
        raise GateFailure(f"{exc}. Check out with fetch-depth: 0 so the whole range is available.") from exc

    config, policy_note = load_config_at(base_oid, cfg_path, repo_dir)
    status = gitctx.changed_status(mb, head_oid, repo_dir)
    new_paths, mutations, ordinary = classify_changes(status, evidence_root, mb, head_oid, repo_dir)
    return GateContext(
        root=root,
        evidence_root=evidence_root,
        config_path=cfg_path,
        base_oid=base_oid,
        head_oid=head_oid,
        merge_base=mb,
        config=config,
        policy_note=policy_note,
        status=status,
        new_paths=new_paths,
        mutations=mutations,
        ordinary=ordinary,
    )


def classify_requirement(ctx: GateContext) -> ReviewRequirement:
    """Decide sobre un contexto ya resuelto. Sin git, sin disco: pura."""
    # Las mutaciones de evidencia (G8) NO entran aca: son un defecto del PR
    # ortogonal a la necesidad de ronda, el gate las reporta por su cuenta y
    # sigue evaluando el resto. Quedan en el contexto para que `round` pueda
    # advertir sin mezclar las dos preguntas.
    if (ctx.config.get("criticality_level") == "A"
            and not ctx.config["gate"].get("required", True)):
        # El gate rechaza esta politica, asi que el preflight no puede contestar
        # que no hace falta ronda: son las dos caras de la misma decision, y que
        # difieran es exactamente lo que esta funcion existe para impedir.
        return ReviewRequirement(
            status="blocked",
            code="level_a_without_coverage",
            reason=(
                "the policy declares Level A with gate.required=false. With coverage off there "
                "is no declaration to check the floor against, and the gate refuses it: fix the "
                "policy before running a round against it"
            ),
        )
    if not ctx.config["gate"].get("required", True):
        return ReviewRequirement(
            status="not_required",
            code="gate_not_required",
            reason=(
                "the policy at the tip of the target branch declares gate.required=false: "
                "coverage is not demanded, not even for the floor"
            ),
        )

    scope = ctx.config["gate"].get("scope", DEFAULT_SCOPE)
    floor = floor_patterns(ctx.config_path, ctx.evidence_root)
    accepts: dict = {}
    notes: list = []
    for path in ctx.ordinary:
        allowed, rule = accepts_for(path, scope, floor)
        accepts[path] = allowed
        notes.append(f"`{path}`: {', '.join(allowed) if allowed else 'exempt'} (rule `{rule}`)")

    demanding = [p for p in ctx.ordinary if accepts[p]]
    if not demanding:
        return ReviewRequirement(
            status="not_required",
            code="all_exempt",
            reason="every changed path is exempt by a policy someone wrote in the target on purpose",
            notes=tuple(notes),
        )

    # G7: una sola declaracion tiene que servir para todas las rutas, asi que
    # la compuerta pedida es la interseccion y no la union. Sin interseccion no
    # hay ronda posible que cubra el PR entero, y eso es un bloqueo de politica,
    # no una ronda pendiente.
    common = set(accepts[demanding[0]])
    for path in demanding[1:]:
        common &= set(accepts[path])
    if not common:
        return ReviewRequirement(
            status="blocked",
            code="no_common_gate",
            reason=(
                "[G7] the changed paths admit no gate in common, so no single declaration can "
                "cover this PR. Split it, or widen the scope policy."
            ),
            demanding=tuple(demanding),
            notes=tuple(notes),
        )

    return ReviewRequirement(
        status="required",
        code="scope_demands",
        accepted_gates=tuple(sorted(common)),
        demanding=tuple(demanding),
        notes=tuple(notes),
    )


def review_requirement(directory, config_path, base, head, repo_dir: Path):
    """Las dos capas juntas, que es lo que usa cualquiera fuera del gate."""
    ctx = resolve_context(directory, config_path, base, head, repo_dir)
    return ctx, classify_requirement(ctx)


def meets_independence(data: dict, config: dict) -> bool:
    """Whether a valid declaration reaches the independence floor of the policy.

    One reviewer from another family is enough, and the others can be of the
    generator's own. Families are compared instead of reading `independence`:
    R4 ties one to the other, and a declaration older than v0.4 has no such
    field.
    """
    if config["gate"].get("minimum_independence") is None:
        return True
    actors = data["actors"]
    return any(r["family"] != actors["generator"]["family"] for r in actors["reviewers"])


def _below_floor_error(below: list[Artifact]) -> str:
    def described(a: Artifact) -> str:
        reviewers = ", ".join(
            f"reviewer {r['reviewer_id']}: {r.get('independence', 'not declared')}"
            for r in a.data["actors"]["reviewers"]
        )
        return f"{a.event_id[:8]} ({reviewers})"

    return (
        f"[G11] not counted as coverage: {'; '.join(described(a) for a in below)}. The policy of the "
        "target sets gate.minimum_independence to cross_family, and no reviewer there comes from "
        "another family than the generator. The declaration can stay as a record. A round with a "
        "reviewer from another family is still due: if this machine has none, leave the pull request "
        "open and run it where there is one."
    )


@dataclass(frozen=True)
class Coverage:
    errors: list[str]
    notes: list[str]
    demanding: list[str]
    witnesses: list[Artifact]


def assess_coverage(
    artifacts: list[Artifact], ordinary: list[str], config: dict, evidence_root: str, config_path: str,
    declarations: set[str],
) -> Coverage:
    """G1, G6, G7 and G11: every path covered, and somebody saw the whole final tree.

    El alcance por ruta lo resuelve `accepts_for`, la misma funcion que usa
    `classify_requirement`: la cobertura se evalua sobre exactamente las rutas
    que la clasificacion declaro exigentes.
    """
    errors: list[str] = []
    notes: list[str] = []
    scope = config["gate"].get("scope", DEFAULT_SCOPE)
    floor = floor_patterns(config_path, evidence_root)
    usable: list[Artifact] = []
    below: list[Artifact] = []
    for a in artifacts:
        if a.valid:
            (usable if meets_independence(a.data, config) else below).append(a)

    accepts: dict[str, list[str]] = {}
    for path in ordinary:
        allowed, rule = accepts_for(path, scope, floor)
        accepts[path] = allowed
        accepted = ", ".join(md_literal(g) for g in allowed) if allowed else "exempt"
        notes.append(f"{md_code(path)}: {accepted} (rule {md_code(rule)})")

    demanding = [p for p in ordinary if accepts[p]]
    if not demanding:
        # Every changed path is exempt by a policy someone wrote in the base on
        # purpose. Demanding a declaration anyway would contradict the exemption.
        return Coverage(errors, notes, demanding, [])

    if not usable and below:
        errors.append(_below_floor_error(below))
        return Coverage(errors, notes, demanding, [])

    if not usable:
        errors.append(
            "[G1] this PR changes paths that require review and adds no valid residue "
            "declaration. The declaration lists concrete residue or says explicitly that "
            "there was none; an empty field is not a declaration."
        )
        return Coverage(errors, notes, demanding, [])

    for path in demanding:
        if not any(a.gate in accepts[path] and a.qualifies_for(path) for a in usable):
            stale = [a for a in usable if a.gate in accepts[path] and a.in_range and path in a.changed_after]
            if stale:
                errors.append(
                    f"[G6] `{path}` changed after the review that claims to cover it "
                    f"({', '.join(a.event_id[:8] for a in stale)}): the declaration is stale"
                )
            else:
                errors.append(
                    f"[G6] `{path}` is not covered by any declaration of this PR "
                    f"(accepted gates: {', '.join(accepts[path])})"
                )

    required_gates = set(accepts[demanding[0]])
    for path in demanding[1:]:
        required_gates &= set(accepts[path])
    if not required_gates:
        errors.append(
            "[G7] the changed paths admit no common gate, so no single review can witness "
            "the integrated tree. Split the PR or widen the scope policy."
        )
        return Coverage(errors, notes, demanding, [])

    # El testigo tiene que haber visto el arbol que se mergea, y una ruta que
    # cambio despues de su ronda y volvio a la base ya no esta en `demanding`
    # pero igual cambia ese arbol. Lo unico que se commitea despues sin
    # cambiarlo son las declaraciones del PR.
    declarations = set(declarations)

    def changed_behind(a: Artifact) -> set[str]:
        return {p for p in a.changed_after - declarations if accepts_for(p, scope, floor)[0]}

    candidates = [a for a in usable if a.gate in required_gates and a.in_range]
    witnesses = [a for a in candidates if not changed_behind(a)]
    reverted = sorted({p for a in candidates for p in changed_behind(a) - set(ordinary)})
    if not witnesses and reverted and not any(set(demanding) & a.changed_after for a in candidates):
        shown = ", ".join(md_code(p) for p in reverted[:5])
        more = f" and {len(reverted) - 5} more" if len(reverted) > 5 else ""
        errors.append(
            f"[G7] {shown}{more} changed after the review that would witness this PR "
            f"({', '.join(a.event_id[:8] for a in candidates)}) and is back to its state at the "
            "base, so it is not in the diff of the PR. The tree that is going to be merged is "
            "not the one that was reviewed: one review has to reach the head."
        )
    elif not witnesses:
        errors.append(
            "[G7] no declaration saw the final tree of this PR. Coverage path by path is not "
            "enough: two side branches reviewed separately and then merged cover every path "
            "between them while nobody reviewed the integration. One review "
            f"({' or '.join(sorted(required_gates))}) has to reach the head with no path that "
            "requires review changed behind it."
        )
    if errors and below:
        errors.append(_below_floor_error(below))
    return Coverage(errors, notes, demanding, witnesses)


FOLLOWUP_PRECEDENCE = ("unanswered", "finding", "confirmed")


@dataclass(frozen=True)
class Followup:
    errors_by_file: dict[str, list[str]]
    notes: list[str]
    outcomes: dict[tuple[str, str], str]
    evaluated: bool

    @property
    def errors(self) -> list[str]:
        return [f"`{path}`: {e}" for path, errs in self.errors_by_file.items() for e in errs]


def _commitment_name(pair: tuple[str, str]) -> str:
    return f"{pair[1]} of plan {pair[0][:8]}"


def assess_followups(artifacts: list[Artifact], witnesses: list[Artifact]) -> Followup:
    """G10: what the diff did with each commitment of the plans of this PR.

    Coverage of the set: a commitment needs one row with its current
    fingerprint among the diff witnesses, and between witnesses the negative
    answer wins. A row that answers an earlier text does not count.
    """
    usable = [a for a in artifacts if a.valid]
    errors: dict[str, list[str]] = {}
    notes: list[str] = []
    commitments = []
    for a in usable:
        found, diagnostics = commitments_of(a.data, a.path)
        commitments.extend(found)
        for d in diagnostics:
            if d.reason == "unhashable":
                errors.setdefault(a.path, []).append(
                    f"[G10] {d.detail}: the diff cannot answer it by pair and fingerprint")
            else:
                notes.append(f"`{a.path}`: {d.detail}")
    current = {c.pair: c for c in commitments}
    for a in usable:
        for row in a.data.get("plan_followups", []):
            pair = (row["plan_event"], row["finding"])
            if pair not in current:
                errors.setdefault(a.path, []).append(
                    f"[G10] plan_followups answers {_commitment_name(pair)}, which is not a commitment "
                    "of a plan this pull request declares")
            elif row["commitment_hash"] != current[pair].commitment_hash:
                notes.append(f"`{a.path}`: its row for {_commitment_name(pair)} answers an earlier text "
                             "of the commitment, and does not count")
    if not commitments:
        return Followup(errors, notes, {}, False)
    diff_witnesses = [w for w in witnesses if w.gate == "diff"]
    if not diff_witnesses:
        notes.append(f"the follow-up of {len(commitments)} plan commitment(s) was not evaluated: no diff "
                     "declaration witnesses the tree of this pull request")
        return Followup(errors, notes, {}, False)
    outcomes: dict[tuple[str, str], str] = {}
    for c in commitments:
        answers = [row["outcome"] for w in diff_witnesses for row in w.data.get("plan_followups", [])
                   if (row["plan_event"], row["finding"]) == c.pair and row["commitment_hash"] == c.commitment_hash]
        if answers:
            outcomes[c.pair] = min(answers, key=FOLLOWUP_PRECEDENCE.index)
            continue
        errors.setdefault(c.path, []).append(
            f"[G10] commitment {c.finding} has no row with its current fingerprint in the diff declaration "
            f"that witnesses this pull request ({', '.join(w.event_id[:8] for w in diff_witnesses)}). The "
            "diff says what it did with it: confirmed, a finding with plan_origin, or unanswered with its cause")
    return Followup(errors, notes, outcomes, True)


def followup_lines(followup: Followup) -> list[str]:
    lines = []
    for outcome in reversed(FOLLOWUP_PRECEDENCE):
        pairs = sorted(p for p, o in followup.outcomes.items() if o == outcome)
        if pairs:
            lines.append(f"{outcome}: " + ", ".join(md_code(f"{p[0][:8]} {p[1]}") for p in pairs))
    return lines + [md_literal(n) for n in followup.notes]


def post_comment(body: str, judged_head: str) -> str:
    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    try:
        event = _event()
    except (OSError, ValueError) as exc:
        return f"the event cannot be read ({exc}): comment not posted"
    event = event if isinstance(event, dict) else {}
    pr = (event.get("pull_request") or {}).get("number")
    if not (token and repo and pr):
        return "no token, repository or PR number: comment not posted"
    api = (os.environ.get("GITHUB_API_URL") or GITHUB_API).rstrip("/")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "disensor-gate",
    }
    try:
        req = urllib.request.Request(
            f"{api}/repos/{repo}/issues/{pr}/comments?per_page=100", headers=headers
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            comments = json.load(resp)
        existing = next(
            (c for c in comments
             if MARKER in (c.get("body") or "") and (c.get("user") or {}).get("type") == "Bot"),
            None,
        )
        # Hay un solo comentario del gate por PR: una corrida sobre un head
        # viejo, un re-run por ejemplo, lo pisaria con el veredicto de otro
        # arbol. Se mira justo antes de escribir, y aun asi no es atomico.
        try:
            actual = current_pull_request(event)
        except GateFailure as exc:
            return f"comment not posted: {exc}"
        if actual.head_sha != judged_head.lower():
            nota = (
                f"This run judged {judged_head}, and the pull request is now at {actual.head_sha}: "
                "the gate's comment is left to the run on the current head."
            )
            write_summary(nota)
            return f"comment not touched. {nota}"
        data = json.dumps({"body": body}).encode("utf-8")
        if existing:
            req = urllib.request.Request(
                f"{api}/repos/{repo}/issues/comments/{existing['id']}",
                data=data, headers=headers, method="PATCH",
            )
        else:
            req = urllib.request.Request(
                f"{api}/repos/{repo}/issues/{pr}/comments",
                data=data, headers=headers, method="POST",
            )
        with urllib.request.urlopen(req, timeout=30):
            pass
        return "comment updated" if existing else "comment posted"
    except Exception as exc:  # the comment is best effort; the summary is normative
        return f"could not post the comment: {exc}"


def write_summary(body: str) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(body + "\n")


SCOPE_LINES_MAX = 50
SCOPE_CHARS_MAX = 20_000


def scope_lines(notes: list[str]) -> list[str]:
    """The notes of "Scope applied" that fit in the comment, and how many were left out.

    One line per changed path has no ceiling of its own, and GitHub refuses a
    comment over 65,536 characters: the PR would be left with no comment at all.
    """
    shown: list[str] = []
    used = 0
    for note in notes:
        if len(shown) == SCOPE_LINES_MAX or used + len(note) > SCOPE_CHARS_MAX:
            break
        shown.append(note)
        used += len(note)
    left = len(notes) - len(shown)
    if left:
        shown.append(f"and {left} more path(s), judged by the same policy")
    return shown


def run_gate(directory: Path | str, config_path: Path | str, base: str | None,
             head: str | None, repo_dir: Path, post: bool = True,
             report: bool = True, report_out: str | None = None) -> int:
    try:
        return _run_gate(directory, config_path, base, head, repo_dir, post, report, report_out)
    except (GateFailure, gitctx.GitError, ScopeError, json.JSONDecodeError) as exc:
        body = (
            f"{MARKER}\n## Residue declaration\n\n**The gate could not reach a verdict.**\n\n- {exc}\n\n"
            "A compliance control that cannot decide does not pass: it fails."
        )
        write_summary(body)
        print(body)
        print(f"\n[gate] FAILED: {exc}")
        return UNDECIDABLE


def _run_gate(directory, config_path, base, head, repo_dir: Path, post: bool,
              report: bool = True, report_out: str | None = None) -> int:
    # El rango y la politica se resuelven con la misma funcion que usa
    # `disensor round`: dos implementaciones de esta decision divergirian, y
    # divergirian justo en los casos que importan (politica del destino,
    # merge-base, required=false, compuerta comun).
    ctx = resolve_context(directory, config_path, base, head, repo_dir)
    repo_dir = Path(repo_dir)
    root, evidence_root, cfg_path = ctx.root, ctx.evidence_root, ctx.config_path
    base_oid, head_oid, mb = ctx.base_oid, ctx.head_oid, ctx.merge_base
    config, policy_note = ctx.config, ctx.policy_note
    gate_cfg = config["gate"]
    new_paths, mutations, ordinary = ctx.new_paths, ctx.mutations, ctx.ordinary

    gate_errors: list[str] = []
    warnings: list[str] = []
    errors_by_file: dict[str, list[str]] = {}

    for path in mutations:
        errors_by_file[path] = [
            "[G8] evidence already present at the base of the PR was modified, deleted or renamed. "
            "A declaration is a record of what happened: it is written once and never rewritten."
        ]

    # The identity of a record is the event_id it declares, not the name of the
    # file. Reading only the file names misses an artifact from before 0.4, when
    # the name did not have to match, whose id a new artifact could reuse.
    # From the target tip, like the policy: an id already recorded on the target
    # after this branch was created is just as taken, and reading only the merge
    # base would let an old branch reuse it.
    historical: set[str] = set()
    for _oid, p in evidence_files(base_oid, evidence_root, repo_dir):
        historical.add(event_key(PurePosixPath(p).stem))
        try:
            past = json.loads(gitctx.show_text(base_oid, p, repo_dir))
        except (json.JSONDecodeError, gitctx.GitError, UnicodeDecodeError) as exc:
            # Not a warning: if a historical artifact cannot be read, its
            # event_id is unknown and a new artifact could reuse it. Warning
            # would make the uncertainty visible while still handing out a green
            # check, which is the failure mode this whole gate exists to avoid.
            gate_errors.append(
                f"[G8] historical evidence `{p}` cannot be read ({exc}), so the uniqueness of "
                "event ids cannot be guaranteed against it"
            )
            continue
        event = past.get("event") if isinstance(past, dict) else None
        past_id = event.get("event_id") if isinstance(event, dict) else None
        if isinstance(past_id, str) and past_id.strip():
            historical.add(event_key(past_id))

    # Sin schema fijo: cada declaracion se valida contra la version que declara.
    # Pasar uno solo aca hacia que una declaracion historica se midiera con la
    # forma vigente y fuera rechazada por no tener campos que su version no
    # conocia, que es lo contrario de conservar la historia legible.
    artifacts: list[Artifact] = []
    for path in new_paths:
        try:
            data = json.loads(gitctx.show_text(head_oid, path, repo_dir))
        except (json.JSONDecodeError, gitctx.GitError, UnicodeDecodeError) as exc:
            errors_by_file[path] = [f"invalid JSON: {exc}"]
            continue
        artifact = Artifact(path=path, data=data, errors=validate_artifact(data))
        artifacts.append(artifact)
        warnings.extend(judge_artifact(artifact, path, config, historical, mb, head_oid, repo_dir))
        if artifact.errors:
            errors_by_file[path] = artifact.errors

    valid = [a for a in artifacts if a.valid]
    required = gate_cfg.get("required", True)

    if config.get("criticality_level") == "A" and not required:
        # La politica que gobierna este PR deja el nivel A sin nada sobre que
        # aplicar el piso, y eso falla cerrado. Pero no puede trabar el PR que
        # viene a arreglarlo: si el head la repara, el repositorio necesita
        # poder mergearlo, o queda sin salida.
        gate_errors.append(
            f"[G3] {cfg_path} declares Level A with gate.required=false. With coverage off there "
            "is no declaration to check the floor against, so the level that demands a "
            "cross-family reviewer with tested hardening would demand it of nothing. Repairing "
            "this policy is an administrative step, like the initial activation: the gate cannot "
            "wave through the PR that fixes the rules it is judging by"
        )

    witnesses: list[Artifact] = []
    if required:
        coverage = assess_coverage(
            artifacts, ordinary, config, evidence_root, cfg_path,
            pr_declarations(artifacts, new_paths, evidence_root, mb, head_oid, repo_dir),
        )
        gate_errors.extend(coverage.errors)
        coverage_notes, witnesses = coverage.notes, coverage.witnesses
    else:
        coverage_notes = []
        warnings.append(
            "the policy at the base of the PR declares gate.required=false: coverage is not "
            "demanded, but the declarations this PR does add are still validated"
        )
        if gate_cfg.get("minimum_independence") is not None:
            warnings.append(
                "gate.minimum_independence has no effect while gate.required=false: it decides which "
                "declarations count as coverage, and coverage is not demanded"
            )

    if gitctx.path_exists(head_oid, cfg_path, repo_dir):
        try:
            head_raw = json.loads(gitctx.show_text(head_oid, cfg_path, repo_dir))
            if not isinstance(head_raw, dict):
                raise GateFailure("the configuration is not an object")
            validate_config_shape(head_raw, f"{cfg_path} (head of the PR)")
            # Una forma invalida en el head es un problema del futuro y avisa.
            # Dejar el nivel A sin cobertura no: si esto se mergea, el proximo
            # PR de codigo pasa sin declaracion y el piso no tiene sobre que
            # aplicarse. El gate protege el merge, y este lo debilita.
            if (head_raw.get("criticality_level") == "A"
                    and head_raw.get("gate", {}).get("required") is False):
                gate_errors.append(
                    f"[G3] {cfg_path} at the head of the PR leaves Level A with "
                    "gate.required=false. Merging it would turn coverage off for the level "
                    "reserved for what cannot be undone, and the floor would have no "
                    "declaration to apply to"
                )
            base_raw = (
                json.loads(gitctx.show_text(base_oid, cfg_path, repo_dir))
                if gitctx.path_exists(base_oid, cfg_path, repo_dir)
                else None
            )
            if head_raw != base_raw:
                warnings.append(
                    f"this PR changes {cfg_path}. It is judged by the policy at the base; the new "
                    "one governs from the merge onwards."
                )
        except (GateFailure, json.JSONDecodeError, gitctx.GitError, UnicodeDecodeError) as exc:
            # The configuration at the head does not govern this PR, so an
            # unusable one warns and never decides the verdict.
            warnings.append(f"the configuration left at the head is not usable: {exc}")
    else:
        warnings.append(f"this PR leaves the repository without {cfg_path}")

    followup = assess_followups(artifacts, witnesses)
    for path, errs in followup.errors_by_file.items():
        errors_by_file.setdefault(path, []).extend(errs)

    body = render_comment([a.data for a in valid], errors_by_file, gate_errors)
    body += f"\n\nPolicy: {policy_note}."
    seguimiento = followup_lines(followup)
    if seguimiento:
        body += "\n\nPlan follow-up:\n" + "\n".join(f"- {line}" for line in seguimiento)
    if coverage_notes:
        body += "\n\nScope applied:\n" + "\n".join(f"- {n}" for n in scope_lines(coverage_notes))
    if warnings:
        # Un aviso puede citar la declaracion (el reviewer_id) o la
        # configuracion del head: el mismo escape que el resto del comentario (#85).
        body += "\n\nWarnings:\n" + "\n".join(f"- {md_literal(w)}" for w in warnings)

    write_summary(body)
    if post:
        print(f"[gate] {post_comment(body, head_oid)}")

    failed = bool(gate_errors or errors_by_file)
    print(body)
    print(f"\n[gate] {'FAILED' if failed else 'OK'}: {len(valid)} valid artifact(s), "
          f"{len(errors_by_file)} with errors, {len(gate_errors)} global error(s)")
    # The document is the last thing of an event: with a green verdict, the
    # report of the declarations at the judged head, read from the same git
    # objects. It never touches the verdict (best effort, never silent), and
    # its line is the last one of the output.
    if not failed and report:
        print(after_gate(root, evidence_root, head_oid, repo_dir, report_out, base=base_oid, config_path=cfg_path))
    return 1 if failed else 0


def main_gate(args) -> int:
    # Un crash no puede salir con el 1 de Python: es el codigo del rojo, y un CI
    # que lee el codigo de salida lo tomaria por un PR que no cumple.
    try:
        return run_gate(
            directory=args.directory,
            config_path=args.config,
            base=args.base,
            head=args.head,
            repo_dir=Path.cwd(),
            post=not args.no_comment,
            report=not getattr(args, "no_report", False),
            report_out=getattr(args, "report_out", None),
        )
    except Exception as exc:
        traceback.print_exc()
        print(f"\n[gate] FAILED: unexpected error, no verdict: {type(exc).__name__}: {exc}")
        return UNDECIDABLE
