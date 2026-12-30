"""Repository scaffolding: `disensor init`.

The package installs once (pipx install disensor); each repository is
initialized once with this command. Idempotent by design: running it again
respects what already exists and reports what it did, so nothing is ever
silently overwritten.

It writes five pieces, the first four optional by flag:
  1. disensor.config.json: the criticality level, versioned with the code.
  2. A CLAUDE.md section: the event-close trigger for Claude Code.
  3. A Claude Code skill with the full filling guide, loaded on demand
     (the same text `disensor guide` prints for any other agent).
  4. .github/workflows/disensor.yml: the CI gate. Written at this version's
     tag and immediately pinned to the commit SHA that tag points at, asking
     the canonical repository (`disensor pin`). A tag can be moved, so it is
     not a root of trust; if there is no network at init time, the tag stays
     and the report says to run `disensor pin` later.
  5. A .gitignore line for informe-residuo.html, the report the gate writes
     on a green verdict: derived, never versioned, and written only when git
     ignores it.

After `pip install disensor` and `disensor init`, the user should not have
to touch anything by hand: Claude knows when (CLAUDE.md) and how (skill),
and CI enforces the result.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import __version__, gitctx
from .guide import guide_text
from .pin import SHA40, USES, PinError, pin_text, resolve_tag_commit

# Los bloques que init escribe llevan version: sin eso, una instalacion vieja
# se queda con el procedimiento viejo para siempre, porque init conserva byte
# por byte lo que ya existe y actualizar el paquete no cambia lo que el agente
# lee. Con la marca, --upgrade sabe que reemplazar y que dejar quieto.
BLOCK_VERSION = "0.15"

CLAUDE_HEADING = "## disensor: residue declaration at event close"

CLAUDE_SECTION = f"""{CLAUDE_HEADING}

Before closing a plan, a diff or an architecture decision that crosses the
impact bar, run the round with `disensor round` and declare it with
`disensor new --round`. The full procedure, including what every exit code
means and when to stop and ask, is the disensor skill
(`.claude/skills/disensor/SKILL.md`); any other agent gets the same text from
`disensor guide`, which prints the runbook and the filling guide.

Three rules that do not depend on remembering the rest: the material is never
pasted between models by hand; a tree that changed during a round is not
declared, it is reported; and the consent to send the material out of this
machine is the owner's to give, so you never run `disensor reviewer consent`
yourself.

<!-- disensor:block v{BLOCK_VERSION} -->
"""

GLOBAL_GUARD = (
    "The following applies ONLY inside repositories whose root contains "
    "`disensor.config.json`:\n\n"
)

SKILL_FRONTMATTER = """---
name: disensor
description: Run an adversarial review round and declare its residue. Use when closing a plan, a diff or an architecture decision, when `disensor round` returns something unexpected, or when filling the declaration it produced.
---

"""

RUNBOOK = f"""# Running a review event

`disensor` does the mechanical half: it decides whether a round is required,
builds the package, runs the reviewer, captures the report and anchors the
result. You do the half that needs judgement: checking findings against the
code, deciding what to incorporate, and telling the story in the pull request.

Never paste material between models by hand. If something cannot be automated,
say so instead of doing it manually and calling it a round.

## 1. Before the round

The tree has to be clean: a diff round reviews commits that already exist.
Commit your work first. The runner will not stash for you.

## 2. Run it

Note the clock before you run it. `metrics.extra_time_sec` in the declaration
is the stopwatch of the whole cycle from this point: the reviewer's runs, your
verification of each finding, the rewriting and the refutations, up to the
validated declaration. It excludes the implementation and the waits for the
owner's answers. Count it from timestamps you actually have (this moment, the
runner's `started_at` and `finished_at`, your commits); do not estimate it, and
leave it out if you did not time it. An absent number is honest; a guessed one
is not.

```
disensor round --gate diff --generator-family <your family> \\
  --generator-model <your exact model name> \\
  --base <target branch> --head HEAD \\
  --result <path outside the repository>
```

`--generator-model` is your exact model name, the full one and not an alias.
It is the only thing that tells your own model reviewing you
(`same_model_fresh_context`) from another model of your family: without it, a
reviewer of your family is recorded as your own model, the least independence
the round can claim, and the round warns.

Read the exit code, do not guess from the text:

- `0`: the round ran. Its report and result are where you asked for them.
- `3`: no review required. The policy of this repository says these paths do
  not demand one. Go to the pull request; the gate will agree.
- `4`: no reviewer answered. Run `disensor reviewer suggest`. The catalogue is
  a shortcut, not the list of what is allowed: ANY assistant with a command
  line can review, whatever the vendor. Look at what this machine actually has
  without running it: reading a program's `--help` is already running it, and
  a candidate runs only after the OWNER approved it. Its name and its path are
  enough to propose it with `disensor reviewer add`, which prints the entry in
  full and stops; an entry outside the catalogue needs the OWNER to approve it
  with `--yes`, so ask; do not approve it yourself. If the round says the
  material of this repository was not authorised, stop there too: the consent
  to send it out of this machine is the OWNER's, given with
  `disensor reviewer consent <id>`. Never run that command yourself, not even
  after the owner approved the round in the chat: ask them to run it.
- `5`: the tree changed during the round. Do NOT declare. Tell the user what
  appeared: a reviewer that writes is not a reviewer that only reads.
- `6`: could not decide whether a round was needed. Stop and report. This is
  never a green light.

For a plan or an architecture decision, pass `--gate plan --material <file>` or
`--gate architecture --material <file>`: that material does not live in the git
range, and the scope cannot trigger it. Deciding that a plan crosses the impact
bar is your judgement.

## 3. Read the report and verify

Check EVERY finding against the actual code before accepting it. The reviewer
is decorrelated, not right, and an unverified finding is not a finding. Fix
what is real, refute what is not, with evidence.

## 4. If you changed anything, run the round again

The rule is the freshness of the material, not the verdict of the report. If
you incorporated even a minor finding, the material moved and the previous
round no longer covers what is going to be merged. In a diff round HEAD moved,
and `disensor new --round` will refuse the stale result, which is the mechanism
working, not an error to route around. In a plan or an architecture round the
document changes and HEAD does not, so the CLI cannot tell: there, repeating
the round is on you.

## 5. Declare

```
disensor new --gate <plan|diff|architecture> --level <A|B|C> --round <result>
```

The gate is the one the round ran: a result from a plan round declared as
`diff` is refused, because the artifact identifies the review that happened.
It arrives prefilled with what the runner observed: reviewer, anchors, hashes,
the reviewer's wall time as `reviewer_seconds` in the extension space, and the
residue items that a degraded round owes. `metrics.extra_time_sec` is the
whole cycle, not the reviewer: the stopwatch of step 2, counted from
timestamps, or left out. Fill in the findings with
their terminal states and the residue with what stayed open. `disensor guide`
explains every field. Do not invent findings or states: the artifact declares
what happened, not what should have happened.

Then `disensor validate` until it says VALID. The declaration goes in its own
commit, never mixed with code, and the gate reads it from that commit, not from
the working tree: commit it first, then run
`disensor gate --no-comment --base <target branch> --head HEAD` (outside
GitHub Actions the range has to be given) and get it green before the pull
request.

## 6. The pull request

Its body tells the whole event: what changed, which reviewer attacked it, every
finding and what was done with it, and what stayed open. That is what the human
arbiter reads.

Every round prints how the consent it used was given: when, with which
disensor, and whether standard input and output were a terminal. When it says
without an interactive terminal, or that the provenance was not recorded, the
body says so: the owner may not be the one who gave it.

## When to stop and ask

- A risk that somebody has to accept (`owner_decision`).
- A finding escalated without resolution (`escalated_open`).
- No reviewer available, or an entry that needs approval.
- The consent to send the material to a reviewer is missing: the owner gives
  it, never you.
- The tree changed during a round.

<!-- disensor:block v{BLOCK_VERSION} -->
"""


CHECKOUT = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1"

WORKFLOW = f"""# Generated by disensor init. The gate validates the declarations each PR adds.
#
# Before this workflow means anything, see "Deployment requirements" in the
# disensor README: a strict required check, CODEOWNERS over this file and over
# the configuration, and a ruleset defined outside this repository. The gate
# must be pinned by commit SHA: a tag can be moved, so it is not a root of
# trust for the code that decides whether a merge is allowed. init pins it
# automatically when it can reach the repository; if a tag reference is still
# below, run `disensor pin`. The checkout is pinned to a commit for the same
# reason; nothing here moves it, so a Dependabot entry for github-actions is
# what keeps it current.
name: disensor
on:
  pull_request:
    # `edited` runs the gate again when the base of the PR changes; without it
    # the check stays green from the old base. Do not filter it with `if:`: a
    # skipped job counts as passed for a required check.
    types: [opened, synchronize, reopened, edited]
concurrency:
  group: disensor-gate-${{{{ github.event.pull_request.number }}}}
  cancel-in-progress: true
permissions:
  contents: read
  pull-requests: write
jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - uses: {CHECKOUT}
        with:
          fetch-depth: 0   # the gate fails closed without the PR commit range
      - uses: NicolasRocchia/disensor@v{__version__}
"""

PULL_REQUEST_TYPES = ("opened", "synchronize", "reopened", "edited")

TRIGGER_WARNING = (
    "the gate does not run again when the base of a pull request changes, so its check stays "
    "green from the old base. Under `on:` > `pull_request:` add "
    "`types: [opened, synchronize, reopened, edited]` (all four: a list replaces the defaults), "
    "and do not filter `edited` with `if:`, since a skipped job counts as passed for a required check"
)

GATE_JOB_WARNING = (
    "the job that runs the gate has an `if:`, a `needs:` or a `continue-on-error:`, so nothing "
    "here can show that its check means the gate ran and passed. A job skipped by a condition, "
    "or because a job it needs failed, counts as passed for a required check, and "
    "`continue-on-error` turns a failing gate green. Remove them from that job, or check each one"
)

GATE_USES = "NicolasRocchia/disensor@"


# Sin PyYAML a proposito, como los tests. Se lee solo la forma de bloque que
# escribe init; lo que no se sabe leer cae del lado del aviso, nunca del lado
# de un workflow que ya esta bien.
def _sangria(linea: str) -> int:
    return len(linea) - len(linea.lstrip(" "))


def _bloque(lineas: list[str], clave: str) -> list[str]:
    try:
        inicio = next(i for i, l in enumerate(lineas) if re.fullmatch(clave, l))
    except StopIteration:
        return []
    bloque = []
    for l in lineas[inicio + 1:]:
        if l and _sangria(l) == 0:
            break
        if l:
            bloque.append(l)
    return bloque


def _hijos(bloque: list[str]) -> list[list[str]]:
    if not bloque:
        return []
    nivel = _sangria(bloque[0])
    hijos: list[list[str]] = []
    for l in bloque:
        if _sangria(l) == nivel:
            hijos.append([l])
        elif _sangria(l) > nivel and hijos:
            hijos[-1].append(l)
    return hijos


def _sin_comentarios(texto: str) -> list[str]:
    return [l.split("#", 1)[0].rstrip() for l in texto.splitlines()]


def _pull_request_types(texto: str) -> set[str] | None:
    disparadores = _hijos(_bloque(_sin_comentarios(texto), r"""["']?on["']?:"""))
    eventos = [h for h in disparadores if h[0].strip() == "pull_request:"]
    if not eventos:
        return None
    for campo in _hijos(eventos[0][1:]):
        m = re.fullmatch(r"\s*types:\s*(.*)", campo[0])
        if not m:
            continue
        valor = m.group(1).strip()
        if valor.startswith("[") and valor.endswith("]"):
            items = valor[1:-1].split(",")
        elif not valor:
            entradas = [re.fullmatch(r"\s*-\s*(.*)", l) for l in campo[1:]]
            items = [e.group(1) for e in entradas if e]
            if len(items) != len(entradas):
                return None
        else:
            return None
        return {item.strip().strip("'\"") for item in items if item.strip()}
    return set()


def _reruns_on_base_change(texto: str) -> bool:
    tipos = _pull_request_types(texto)
    return tipos is not None and set(PULL_REQUEST_TYPES) <= tipos


def _gate_job_may_not_count(texto: str) -> bool:
    jobs = [j for j in _hijos(_bloque(_sin_comentarios(texto), "jobs:")) if any(GATE_USES in l for l in j)]
    condicion = re.compile(r"\s*(-\s*)?(if|needs|continue-on-error)\s*:")
    return any(condicion.match(l) for j in jobs for l in j[1:])

V01_CONFIG_KEYS = {"nivel_criticidad", "nivel_A_habilitado"}


def _is_git_repo(cwd: Path) -> bool:
    r = gitctx.run_git(["rev-parse", "--is-inside-work-tree"], cwd)
    return r.returncode == 0 and r.stdout.strip() == "true"


# Todo lo que init escribe va en bytes, como `_write_gitignore` y el pin (#82).
# El modo texto convierte CRLF en LF al leer y, en Windows, cada LF en CRLF al
# escribir: un CLAUDE.md en LF al que init le agregaba su seccion volvia entero
# en CRLF, lineas ajenas incluidas, y `--upgrade` lo repetia en cada
# actualizacion. Un archivo nuevo va en LF; en uno que ya existe, lo que init
# agrega toma el final de linea que el archivo ya usa, y lo demas no se toca.
def _read_as_is(path: Path) -> tuple[str, str]:
    """The text as it is on disk, and the line ending it uses."""
    text = path.read_bytes().decode("utf-8")
    return text, "\r\n" if "\r\n" in text else "\n"


def _write(path: Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8"))


def _write_config(root: Path, level: str, report: list[str]) -> None:
    path = root / "disensor.config.json"
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = {}
        if V01_CONFIG_KEYS & set(existing):
            report.append(
                f"WARNING {path.name}: kept, but it uses v0.1 Spanish keys; the gate will "
                "refuse them. Rename: nivel_criticidad -> criticality_level, "
                "nivel_A_habilitado -> level_A_enabled."
            )
        else:
            report.append(f"kept    {path.name} (already exists)")
        return
    config = {"criticality_level": level, "level_A_enabled": False}
    _write(path, json.dumps(config, indent=2) + "\n")
    report.append(f"created {path.name} (criticality_level={level})")


def _write_claude(path: Path, section: str, label: str, report: list[str]) -> None:
    if path.exists():
        content, newline = _read_as_is(path)
        if CLAUDE_HEADING in content:
            report.append(f"kept    {label} (disensor section already present)")
            return
        plain = content.replace("\r\n", "\n")
        joiner = "" if plain.endswith("\n\n") else ("\n" if plain.endswith("\n") else "\n\n")
        _write(path, content + (joiner + section).replace("\n", newline))
        report.append(f"updated {label} (disensor section appended)")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    _write(path, section)
    report.append(f"created {label}")


def _write_skill(base: Path, label: str, report: list[str]) -> None:
    path = base / ".claude" / "skills" / "disensor" / "SKILL.md"
    if path.exists():
        report.append(f"kept    {label} (already exists)")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    _write(path, SKILL_FRONTMATTER + RUNBOOK)
    report.append(f"created {label}")


GITIGNORE_ENTRY = "informe-residuo.html"


def _write_gitignore(root: Path, report: list[str]) -> None:
    """The report the gate writes on green is derived, never versioned.

    The gate writes it only when git ignores it: `round` demands a clean tree
    and `git status` does not list ignored files, so without this line the
    first report would break the next round. Appended, never rewritten; the
    file keeps its own line endings.
    """
    path = root / ".gitignore"
    if path.exists():
        text = path.read_bytes().decode("utf-8")
        present = {line.strip() for line in text.splitlines()}
        if GITIGNORE_ENTRY in present or "/" + GITIGNORE_ENTRY in present:
            report.append(f"kept    .gitignore ({GITIGNORE_ENTRY} already ignored)")
            return
        newline = "\r\n" if "\r\n" in text else "\n"
        joiner = "" if not text or text.endswith(("\n", "\r\n")) else newline
        path.write_bytes((text + joiner + GITIGNORE_ENTRY + newline).encode("utf-8"))
        report.append(f"updated .gitignore ({GITIGNORE_ENTRY})")
        return
    path.write_bytes((GITIGNORE_ENTRY + "\n").encode("utf-8"))
    report.append(f"created .gitignore ({GITIGNORE_ENTRY})")


def _write_workflow(root: Path, report: list[str]) -> None:
    path = root / ".github" / "workflows" / "disensor.yml"
    rel = path.relative_to(root)
    if path.exists():
        report.append(f"kept    {rel} (already exists)")
        _warn_trigger(path.read_bytes().decode("utf-8"), rel, report)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    _write(path, WORKFLOW)
    # The README requires pinning by SHA, so the scaffold should not leave the
    # user out of compliance with the tool's own doctrine. Resolution needs
    # network; without it the tag stays and the report says what is missing.
    try:
        sha = resolve_tag_commit(__version__)
    except PinError as exc:
        report.append(
            f"created {rel} (tag v{__version__}; could not resolve it to its commit SHA: "
            f"{exc} Run `disensor pin` to finish the pinning)"
        )
        return
    text = path.read_bytes().decode("utf-8")
    new, _ = pin_text(text, sha, __version__)
    path.write_bytes(new.encode("utf-8"))
    report.append(f"created {rel} (pinned to {sha}, the commit of tag v{__version__})")


def _incompatible(args) -> str | None:
    """La contradiccion se contesta antes de escribir nada.

    Estaba despues de `_write_config`, asi que una invocacion rechazada dejaba
    un `disensor.config.json` versionado y ni siquiera lo informaba: quien
    trata el exit 1 como "no hizo nada" se encontraba con un archivo nuevo.
    """
    if args.claude_global and getattr(args, "only_skill", False):
        return (
            "init: --claude-global writes the CLAUDE.md section in your home, and --only-skill "
            "asks for no CLAUDE.md section. Pick one"
        )
    return None


def main_init(args) -> int:
    root = Path.cwd()
    choque = _incompatible(args)
    if choque:
        print(choque)
        return 1
    if getattr(args, "upgrade", False) or getattr(args, "show", False):
        return upgrade(root, args)
    report: list[str] = []

    if not _is_git_repo(root):
        report.append("WARNING: this directory is not a git repository; scaffolding anyway")

    _write_config(root, args.level, report)

    if args.claude_global:
        home = Path.home()
        _write_claude(
            home / ".claude" / "CLAUDE.md",
            GLOBAL_GUARD + CLAUDE_SECTION,
            "~/.claude/CLAUDE.md (global)",
            report,
        )
        if not args.no_skill:
            _write_skill(home, "~/.claude/skills/disensor/SKILL.md (global)", report)
    elif getattr(args, "only_skill", False):
        # La seccion de CLAUDE.md le habla a Claude Code. Un repositorio cuyo
        # agente es otro quiere el runbook igual, y hasta ahora no habia forma
        # de pedirlo: --no-claude saltea las dos y --no-skill deja justo la que
        # no le sirve.
        report.append("skipped CLAUDE.md (--only-skill)")
        _write_skill(root, ".claude/skills/disensor/SKILL.md", report)
    elif not args.no_claude:
        _write_claude(root / "CLAUDE.md", CLAUDE_SECTION, "CLAUDE.md", report)
        if not args.no_skill:
            _write_skill(root, ".claude/skills/disensor/SKILL.md", report)
    else:
        report.append("skipped CLAUDE.md and skill (--no-claude)")

    if args.no_workflow:
        report.append("skipped .github/workflows/disensor.yml (--no-workflow)")
    else:
        _write_workflow(root, report)
    _write_gitignore(root, report)

    for line in report:
        print(line)
    print(
        "\nNext: `disensor reviewer suggest` lists the reviewers this machine can run, "
        "`disensor round` runs the adversarial round and `disensor new --round` starts the "
        "declaration from its result. To drive the round by hand instead, `disensor prompt "
        "--gate <plan|diff|architecture>` prints the brief for the reviewer. The skill or "
        "`disensor guide` explains every field, and `disensor validate` checks the "
        "declaration before committing."
    )
    return 0


# Lo que init escribio en versiones anteriores, por HASH del bloque completo.
# Buscar una frase adentro aceptaria un bloque que el usuario edito en otra
# linea, que es exactamente lo que no se puede pisar: el bloque tiene que ser
# lo que una version conocida escribio, entero. Los finales de linea se
# normalizan antes de hashear para que CRLF, autocrlf o un formateador no
# cuenten como una edicion del usuario.
#
# La marca de version no alcanza para reconocer: el texto de la seccion de
# CLAUDE.md cambio en la 0.9.2 sin que la marca dejara de decir v0.9, asi que
# hay dos bloques "v0.9" en el mundo. Se reconocen los dos por hash, y la skill
# de 0.9.0 a 0.10.0 tambien. Con la marca v0.11 paso lo mismo: la skill de
# 0.12.0 sumo el parrafo de reviewer_seconds sin cambiar la marca, asi que hay
# dos skills "v0.11" (0.11.0, y 0.12.0 a 0.12.1) y una sola seccion de
# CLAUDE.md. Se registraron cuando el runbook paso a pedir el cronometro del
# ciclo (#114; la variante de 0.11.0 la cazo la ronda adversarial de ese
# cambio). La marca v0.13 tuvo un solo texto de cada bloque, de 0.13.0 a
# 0.14.0, y se registro cuando el runbook paso a pedir --generator-model
# (#79). Los textos exactos estan en tests/bloques/.
KNOWN_BLOCKS = {
    "claude": {
        "efc57db2d88bbc34bc9455b99fdb6e93033cece2d65dc3de99ddc87fedfc2e4d": "0.7",
        "48e27292f5ee748b8d01cd3e6fad34a44434885a2b080329d7f61f5d1c660d2f": "0.9",  # 0.9.0 y 0.9.1
        "f019e46fa120f33ba052934a2a3224c986a6168197f810d382b75cf8297f0462": "0.9",  # 0.9.2 a 0.10.0
        "a17940e14b2b3cc94b04ed160ed5e32df924ad386d0ef8e7c56e1dc7701ffa07": "0.11",  # 0.11.0 a 0.12.1
        "956ccf75ed632db2e4a68a8ee23d21ede01714482f335951e4efffeec311f9e7": "0.13",  # 0.13.0 a 0.14.0
    },
    "skill": {
        "652619d1d7a5906f13f8f476ec883c6acf4c047b5398640bd8ab06806e06db9a": "0.9",  # 0.9.0 a 0.10.0
        "dd6ff218e83e61a7abf484dc626138b8ff004433bd6fcd35ca17950536159449": "0.11",  # 0.11.0
        "b32e021113e0ec359ee700440b823d60deaa483dce89f29a0ea5650a100aa31e": "0.11",  # 0.12.0 a 0.12.1
        "d9749a1259a80c4d9cfd0f1ef3a2fd468728f8b75ae5936d5eb2e262e3022796": "0.13",  # 0.13.0 a 0.14.0
    },
}


def _block_hash(text: str) -> str:
    return hashlib.sha256(text.replace("\r\n", "\n").strip().encode("utf-8")).hexdigest()

UPGRADE_CONFLICT = 3


def _managed_version(text: str) -> str | None:
    """Which version wrote this block, if it still says so."""
    marca = re.search(r"<!-- disensor:block v([0-9.]+) -->", text)
    return marca.group(1) if marca else None


def _upgrade_claude(path: Path, section: str, label: str, report: list[str]) -> int:
    if not path.exists():
        report.append(f"absent {label} (run init without --upgrade to create it)")
        return 0
    content, newline = _read_as_is(path)
    if CLAUDE_HEADING not in content:
        report.append(f"absent {label} (no disensor section to upgrade)")
        return 0

    inicio = content.index(CLAUDE_HEADING)
    fin = _section_end(content, inicio)
    actual = content[inicio:fin]
    version = _managed_version(actual)

    if version == BLOCK_VERSION:
        report.append(f"current {label} (block v{BLOCK_VERSION})")
        return 0

    esperado = _known_claude_block(actual, version)
    if esperado is None:
        report.append(
            f"CONFLICT {label}: the disensor section was edited, or comes from a version this "
            f"disensor does not recognise. Nothing was touched. See `disensor init --upgrade "
            f"--show` for the new text and replace it yourself if you want it"
        )
        return UPGRADE_CONFLICT

    nuevo = (section.rstrip("\n") + "\n").replace("\n", newline)
    _write(path, content[:inicio] + nuevo + content[fin:])
    report.append(f"upgraded {label} (v{version or 'pre-0.8'} -> v{BLOCK_VERSION})")
    return 0


def _section_end(content: str, inicio: int) -> int:
    """Where the disensor section ends: the next heading of the same level, or EOF."""
    siguiente = content.find("\n## ", inicio + 1)
    return len(content) if siguiente == -1 else siguiente + 1


def _known_claude_block(actual: str, version: str | None) -> str | None:
    """Whether this block is, in full, something a known version wrote.

    A single line added by the user makes the hash differ, and then nothing is
    touched. That is the intended outcome: the safe answer to "I am not sure
    whose text this is" is to leave it alone and say so. The marker says which
    version wrote the block; only the hash says that nobody edited it since.
    """
    return actual if _block_hash(actual) in KNOWN_BLOCKS["claude"] else None


def upgrade(root: Path, args) -> int:
    report: list[str] = []
    peor = 0

    if args.show:
        print("# CLAUDE.md section\n")
        print(CLAUDE_SECTION)
        print("\n# .claude/skills/disensor/SKILL.md\n")
        print(SKILL_FRONTMATTER + RUNBOOK)
        return 0

    if getattr(args, "only_skill", False):
        # El camino de migracion es justamente el que usa quien ya tenia una
        # instalacion vieja y ahora opera con otro agente: si aca se toca
        # CLAUDE.md, la bandera no cumple donde mas hace falta.
        report.append("skipped CLAUDE.md (--only-skill)")
        peor = max(peor, _upgrade_skill(root, ".claude/skills/disensor/SKILL.md", report))
    elif args.claude_global:
        # Las mismas ramas que main_init: quien instalo en el home actualiza el
        # home. La guarda global queda antes del encabezado y no se toca.
        home = Path.home()
        peor = max(peor, _upgrade_claude(
            home / ".claude" / "CLAUDE.md", CLAUDE_SECTION, "~/.claude/CLAUDE.md (global)", report,
        ))
        if not args.no_skill:
            peor = max(peor, _upgrade_skill(home, "~/.claude/skills/disensor/SKILL.md (global)", report))
    elif not args.no_claude:
        peor = max(peor, _upgrade_claude(root / "CLAUDE.md", CLAUDE_SECTION, "CLAUDE.md", report))
        if not args.no_skill:
            peor = max(peor, _upgrade_skill(root, ".claude/skills/disensor/SKILL.md", report))

    if not args.no_workflow:
        _upgrade_workflow(root, report)
    # Idempotente y solo agrega: una instalacion anterior no tenia la entrada,
    # y sin ella el gate no escribe el informe.
    _write_gitignore(root, report)

    for line in report:
        print(line)
    if peor == UPGRADE_CONFLICT:
        print(
            "\nSomething was edited and stayed as it is. That is the safe outcome, not a "
            "failure: nothing of yours was overwritten."
        )
    return peor


def _upgrade_skill(base: Path, label: str, report: list[str]) -> int:
    path = base / ".claude" / "skills" / "disensor" / "SKILL.md"
    if not path.exists():
        report.append(f"absent {label}")
        return 0
    actual, newline = _read_as_is(path)
    version = _managed_version(actual)
    if version == BLOCK_VERSION:
        report.append(f"current {label} (block v{BLOCK_VERSION})")
        return 0
    if _block_hash(actual) in KNOWN_BLOCKS["skill"]:
        origen = f"runbook v{version}"
    # La skill de 0.7 era la guia de llenado entera, reconocible por su titulo.
    elif version is None and guide_text().split("\n", 1)[0] in actual:
        origen = "guide"
    else:
        report.append(
            f"CONFLICT {label}: it was edited, or comes from a version "
            "this disensor does not recognise. Nothing was touched"
        )
        return UPGRADE_CONFLICT
    _write(path, (SKILL_FRONTMATTER + RUNBOOK).replace("\n", newline))
    report.append(f"upgraded {label} ({origen} -> runbook v{BLOCK_VERSION})")
    return 0


def _upgrade_workflow(root: Path, report: list[str]) -> None:
    """The pinned Action has to understand what the CLI now emits.

    A 0.8 CLI emitting residue/v0.4 against an Action still pinned to 0.7 gets
    the declaration rejected by a gate that never heard of that version, and the
    person finds out after doing all the work.
    """
    path = root / ".github" / "workflows" / "disensor.yml"
    if not path.exists():
        return
    rel = path.relative_to(root)
    texto = path.read_bytes().decode("utf-8")
    # Antes que el pin, que vuelve temprano sin red, sin referencias o ya al dia.
    _warn_trigger(texto, rel, report)
    # Un workflow que quedo en el TAG de esta version (init sin red) no esta
    # al dia: un tag se puede mover, y el README exige el pin por SHA. Antes
    # se informaba `current` y se volvia sin resolver nada, asi que esa
    # instalacion seguia en el tag aunque ahora hubiera red, y sin el aviso
    # que manda a `disensor pin` (#121).
    en_tag_actual = f"@v{__version__}" in texto
    try:
        sha = resolve_tag_commit(__version__)
    except PinError as exc:
        if en_tag_actual:
            report.append(
                f"WARNING {rel}: still on tag v{__version__}, not pinned to its commit SHA. "
                f"Could not resolve it ({exc}) Run `disensor pin` when you have network"
            )
        elif _pinned_to_current(texto):
            # Avisar que el gate es mas viejo que el CLI, y que va a rechazar
            # el esquema, era falso para el estado final que init y pin
            # producen (ronda 1 de #121). Pero el comentario lo escribe pin y
            # lo edita cualquiera, y un SHA copiado a mano puede estar mal
            # (pin.py): sin red nadie confirma que ese commit sea el del tag,
            # asi que no se informa `current`, se avisa que esta sin verificar
            # y se manda a pin (ronda 2 de #121).
            report.append(
                f"WARNING {rel}: pinned by SHA with the `# v{__version__}` comment, but nothing "
                f"offline confirms that commit is the one tag v{__version__} points at ({exc}) "
                f"Run `disensor pin` when you have network to confirm it"
            )
        else:
            report.append(
                f"WARNING {rel}: the pinned gate is older than this CLI, and it "
                f"will reject the schema this version emits. Could not resolve the new pin ({exc}) "
                f"Run `disensor pin` when you have network"
            )
        return
    nuevo, matches = pin_text(texto, sha, __version__)
    if not matches:
        return
    if nuevo == texto:
        report.append(f"current {rel} (pinned to {sha}, the commit of tag v{__version__})")
        return
    path.write_bytes(nuevo.encode("utf-8"))
    report.append(f"upgraded {rel} (pinned to {sha}, the commit of tag v{__version__})")


def _warn_trigger(texto: str, rel: Path, report: list[str]) -> None:
    # Se avisa y no se reescribe: el archivo puede tener jobs ajenos, y sumarle
    # `edited` los haria correr en cada edicion, salteados si filtran por accion.
    if not _reruns_on_base_change(texto):
        report.append(f"WARNING {rel}: {TRIGGER_WARNING}")
    if _gate_job_may_not_count(texto):
        report.append(f"WARNING {rel}: {GATE_JOB_WARNING}")


def _pinned_to_current(texto: str) -> bool:
    """A `uses:` line with a 40-hex SHA and the `# v<this version>` comment `pin` writes.

    Syntax only: the comment is editable metadata, so this says what the line
    claims, never that the SHA is the commit of that tag. Only the resolved tag
    can say that, and offline the caller reports the claim as unverified.
    """
    for m in USES.finditer(texto):
        if SHA40.fullmatch(m.group("ref")) and m.group("tail").strip() == f"# v{__version__}":
            return True
    return False
