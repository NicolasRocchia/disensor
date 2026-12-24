"""Read-only git access for the gate.

Everything the gate decides is derived from git objects, never from the working
tree. In a `pull_request` run the checkout usually leaves the synthetic merge
commit while `pull_request.head.sha` points at the real head: reading files from
disk would classify one tree and validate another.

Two habits here are not stylistic. Paths are enumerated with `-z` because file
names may contain tabs and newlines, and commits are compared as canonical OIDs
because the schema admits abbreviated hashes: an abbreviated `base_commit` is
never textually equal to a full merge-base.
"""
from __future__ import annotations

import contextlib
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import programs

# Toda llamada a git del paquete es una lectura, y una lectura no tiene por que
# ejecutar nada que nombre la configuracion (#77). Sin el lock opcional, git no
# reescribe el indice, y reescribirlo dispara post-index-change desde donde
# diga core.hooksPath, que en una config global relativa (`.githooks`,
# `.husky`) apunta adentro del repositorio leido. Y el monitor del sistema de
# archivos es un programa que consulta todo lo que lee el indice, no solo
# `status`: `ls-files` y `check-ignore` tambien. Vacio lo apaga tanto en el git
# que lo trata como ruta como en el que lo trata como booleano. Los dos llegan
# a los submodulos: el flag por GIT_OPTIONAL_LOCKS y `-c` por
# GIT_CONFIG_PARAMETERS.
# Un `refs/replace` o un `info/grafts` local hace que un hash declarado lea otro
# contenido u otra historia, con `git status` limpio. El flag no apaga los
# grafts: eso lo hace GIT_GRAFT_FILE, en `run_git`, y leer ese archivo vacio
# hace que git avise en cada llamada que los grafts estan deprecados.
READ_ONLY = [
    "--no-optional-locks", "--no-replace-objects",
    "-c", "core.fsmonitor=", "-c", "advice.graftFileDeprecated=false",
]


class GitError(Exception):
    """A git command failed or answered something the gate cannot rely on."""


def run_git(
    args: list[str], cwd: Path, *, text: bool = True, without: tuple[str, ...] = (),
) -> subprocess.CompletedProcess:
    """git by its absolute path, read-only, with an environment that points nowhere relative.

    Every git call of the package goes through here. The program is found in
    the absolute entries of PATH and never in the working directory, which is
    the repository being read (#75); git gets a PATH it cannot turn back into
    that directory when it starts helpers of its own; and it runs with
    `READ_ONLY` in front, so reading does not write the index or consult the
    filesystem monitor (#77). Never raises on a non-zero exit: each caller
    decides what one means. `without` names variables of the user's
    environment this call must not inherit.
    """
    r = subprocess.run(
        [programs.require("git"), *READ_ONLY, *args],
        capture_output=True, cwd=cwd, check=False, env=_git_env(without),
    )
    if not text:
        return r
    # Nunca text=True: decodifica con la pagina local, que en Windows es cp1252
    # salvo PYTHONUTF8, y `python -I` lo ignora. git emite las rutas en UTF-8 (#199).
    try:
        salida = r.stdout.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise GitError(f"git {' '.join(args)}: the output is not valid UTF-8 ({exc})") from exc
    return subprocess.CompletedProcess(r.args, r.returncode, salida, r.stderr.decode("utf-8", "replace"))


def _git_env(without: tuple[str, ...]) -> dict[str, str]:
    env = programs.child_env()
    fuera = {nombre.upper() for nombre in without}
    env = {k: v for k, v in env.items() if k.upper() not in fuera}
    env["GIT_NO_REPLACE_OBJECTS"] = "1"
    env["GIT_GRAFT_FILE"] = os.devnull
    return env


def _git(args: list[str], cwd: Path) -> str:
    r = run_git(args, cwd)
    if r.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {r.stderr.strip() or 'failed'}")
    return r.stdout


# git toma `submodule.<nombre>.ignore` del .gitmodules del checkout, no de los
# commits comparados: con `ignore = all` en la base, un PR que solo mueve un
# gitlink no cambiaba ninguna ruta y el gate daba verde sin declaracion.
SUBMODULES_VISIBLE = "--ignore-submodules=none"

DIFF_ARGS = [
    "-c", "core.quotepath=true",
    "diff-tree", "-p", SUBMODULES_VISIBLE, "--unified=3", "--no-color", "--no-ext-diff",
    "--no-textconv", "-M",
]
DIFF_ENV_DROPPED = ("GIT_DIFF_OPTS", "GIT_EXTERNAL_DIFF")


EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
# Atributos leidos de un arbol vacio: un `-diff` del propio repositorio ya no
# convierte un archivo de texto en un marcador binario. Es una opcion global de
# git 2.41 en adelante.
ATTRIBUTES_IGNORED = f"--attr-source={EMPTY_TREE}"
ATTRIBUTES_IGNORED_SINCE = (2, 41)
# Lo que mira la heuristica de git (buffer_is_binary) para decidir que un blob
# es binario: un NUL en sus primeros bytes.
FIRST_FEW_BYTES = 8000


def git_version(cwd: Path) -> tuple[int, int]:
    m = re.search(r"(\d+)\.(\d+)", _git(["version"], cwd))
    return (int(m[1]), int(m[2])) if m else (0, 0)


def diff_bytes(base: str, head: str, cwd: Path, *, ignore_attributes: bool = False) -> bytes:
    """The change of a diff round, as git wrote it, for a package that carries it (#152).

    `diff-tree` and not `git diff`: the porcelain reads the user's diff
    configuration (`diff.noprefix` drops the a/ and b/ prefixes) and the
    plumbing does not, except `core.quotepath`, which is pinned to its default.
    `GIT_DIFF_OPTS` wins even over an explicit `--unified`, so it is not
    inherited. Bytes and not text: a blob does not have to be UTF-8, and the
    hash the round records has to tell two such changes apart. The output can
    still differ between git versions, which is why that hash travels.
    """
    prefijo = [ATTRIBUTES_IGNORED] if ignore_attributes else []
    r = run_git([*prefijo, *DIFF_ARGS, base, head], cwd, text=False, without=DIFF_ENV_DROPPED)
    if r.returncode != 0:
        detalle = (r.stderr or b"").decode("utf-8", "replace").strip()
        raise GitError(f"git diff-tree {base} {head}: {detalle or 'failed'}")
    return r.stdout or b""


@dataclass(frozen=True)
class BinaryEntry:
    status: str
    old_path: str | None
    new_path: str | None
    old_oid: str | None
    new_oid: str | None
    binary_content: bool

    @property
    def path(self) -> str:
        return self.new_path or self.old_path or ""


_ZERO_OID = re.compile(r"0+")
_ENTRY_ARGS = ["diff-tree", "-r", "-z", SUBMODULES_VISIBLE, "--no-ext-diff", "--no-textconv", "-M"]


def _git_bytes(args: list[str], cwd: Path) -> bytes:
    r = run_git(args, cwd, text=False, without=DIFF_ENV_DROPPED)
    if r.returncode != 0:
        detalle = (r.stderr or b"").decode("utf-8", "replace").strip()
        raise GitError(f"git {' '.join(args)}: {detalle or 'failed'}")
    return r.stdout or b""


def _path(raw: bytes) -> str:
    return raw.decode("utf-8", "surrogateescape")


def _blob_prefix(oid: str, cwd: Path) -> bytes:
    # Solo el prefijo que mira la heuristica, sin cargar el blob: un binario de
    # varios GB llega al paquete como un marcador y no tiene por que pasar
    # entero por la memoria del runner.
    with subprocess.Popen(
        [programs.require("git"), *READ_ONLY, "cat-file", "blob", oid],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd, env=_git_env(DIFF_ENV_DROPPED),
    ) as proc:
        assert proc.stdout is not None and proc.stderr is not None  # los dos son PIPE
        prefijo = proc.stdout.read(FIRST_FEW_BYTES)
        if len(prefijo) == FIRST_FEW_BYTES:
            proc.kill()
            return prefijo
        error = proc.stderr.read()
        if proc.wait() != 0:
            detalle = error.decode("utf-8", "replace").strip()
            raise GitError(f"git cat-file blob {oid}: {detalle or 'failed'}")
        return prefijo


def binary_entries(base: str, head: str, cwd: Path, *, ignore_attributes: bool = False) -> list[BinaryEntry]:
    # Un renombre es una sola entrada del diff y el marcador es del par, asi que
    # numstat y raw se cruzan por (viejo, nuevo). Si el contenido es binario lo
    # dicen los blobs y no los atributos, que son justo lo que puede mentir.
    prefijo = [ATTRIBUTES_IGNORED] if ignore_attributes else []
    numstat = _git_bytes([*prefijo, *_ENTRY_ARGS, "--numstat", base, head], cwd).split(b"\0")
    marcados: set[tuple[str, str]] = set()
    i = 0
    while i < len(numstat):
        campo = numstat[i]
        if not campo:
            i += 1
            continue
        partes = campo.split(b"\t", 2)
        if len(partes) != 3:
            raise GitError("malformed git diff-tree --numstat output")
        if partes[2]:
            par, i = (_path(partes[2]), _path(partes[2])), i + 1
        else:
            if i + 2 >= len(numstat):
                raise GitError("malformed git diff-tree --numstat output: rename without paths")
            par, i = (_path(numstat[i + 1]), _path(numstat[i + 2])), i + 3
        if partes[0] == b"-" and partes[1] == b"-":
            marcados.add(par)

    raw = _git_bytes([*prefijo, *_ENTRY_ARGS, "--raw", "--no-abbrev", base, head], cwd).split(b"\0")
    out: list[BinaryEntry] = []
    i = 0
    while i < len(raw):
        cabecera = raw[i]
        if not cabecera:
            i += 1
            continue
        if not cabecera.startswith(b":"):
            raise GitError("malformed git diff-tree --raw output")
        modo_viejo, modo_nuevo, oid_viejo, oid_nuevo, estado = cabecera[1:].decode("ascii").split(" ")
        letra = estado[0]
        if letra in "RC":
            if i + 2 >= len(raw):
                raise GitError("malformed git diff-tree --raw output: rename without paths")
            viejo, nuevo, i = _path(raw[i + 1]), _path(raw[i + 2]), i + 3
        else:
            if i + 1 >= len(raw):
                raise GitError("malformed git diff-tree --raw output: status without path")
            viejo = nuevo = _path(raw[i + 1])
            i += 2
        if (viejo, nuevo) not in marcados:
            continue
        lados = []
        for modo, oid in ((modo_viejo, oid_viejo), (modo_nuevo, oid_nuevo)):
            lados.append(None if _ZERO_OID.fullmatch(oid) or modo == "160000" else oid)
        contenido = any(b"\0" in _blob_prefix(oid, cwd) for oid in lados if oid)
        out.append(BinaryEntry(
            status=letra,
            old_path=None if letra == "A" else viejo,
            new_path=None if letra == "D" else nuevo,
            old_oid=lados[0],
            new_oid=lados[1],
            binary_content=contenido,
        ))
    return sorted(out, key=lambda e: (e.path.encode("utf-8", "surrogateescape"), e.old_path or ""))


_FULL_OID = re.compile(r"[0-9a-f]{40}")
_BATCH_OID = re.compile(rb"[0-9a-f]{40}(?:[0-9a-f]{24})?")
# Por encima de esto recorrer el grafo en Python cuesta mas que preguntarle a
# git, que acota la caminata con los numeros de generacion.
GRAPH_LIMIT = 20000
_FALLBACK = object()
_TREE_MODE = "040000"
_GITLINK_MODE = "160000"


class _BatchUnusable(Exception):
    pass


class _Batch:
    def __init__(self, cwd: Path):
        self._proc = subprocess.Popen(
            [programs.require("git"), *READ_ONLY, "cat-file", "--batch"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            cwd=cwd, env=_git_env(()),
        )
        assert self._proc.stdin is not None and self._proc.stdout is not None  # los dos son PIPE
        self._stdin, self._stdout = self._proc.stdin, self._proc.stdout

    def ask(self, name: str) -> tuple[str, str, bytes] | None:
        try:
            self._stdin.write(name.encode("utf-8") + b"\n")
            self._stdin.flush()
            header = self._stdout.readline()
            if header.endswith(b" missing\n"):
                return None
            parts = header.rstrip(b"\n").split(b" ")
            if len(parts) != 3 or not _BATCH_OID.fullmatch(parts[0]) or not parts[2].isdigit():
                raise _BatchUnusable(f"unexpected answer for {name}")
            size = int(parts[2])
            body = self._stdout.read(size + 1)
        except (OSError, ValueError) as exc:
            raise _BatchUnusable(str(exc)) from exc
        if len(body) != size + 1 or body[-1:] != b"\n":
            raise _BatchUnusable(f"truncated answer for {name}")
        return parts[0].decode("ascii"), parts[1].decode("ascii"), body[:-1]

    def close(self) -> None:
        try:
            self._stdin.close()
            self._proc.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            self._proc.kill()
            self._proc.wait()
        finally:
            self._stdout.close()


class _Session:
    """Reads of one repository answered by one `cat-file --batch` and the commit graph.

    Every answer is either what the plain git call would have said or
    `_FALLBACK`, and then the caller makes that call.
    """

    def __init__(self, cwd: Path):
        self.cwd = cwd
        self._batch: _Batch | None = None
        self._batch_dead = False
        self._trees: dict[str, dict[bytes, tuple[str, str]]] = {}
        self._roots: dict[str, str] = {}
        self._graph: dict[str, tuple[str, ...]] | None = None
        self._graph_asked = False

    def close(self) -> None:
        if self._batch is not None:
            self._batch.close()
            self._batch = None
        self._batch_dead = True

    def _ask(self, name: str):
        if self._batch_dead or "\n" in name:
            return _FALLBACK
        try:
            if self._batch is None:
                self._batch = _Batch(self.cwd)
            return self._batch.ask(name)
        except (_BatchUnusable, OSError, UnicodeEncodeError):
            self.close()
            return _FALLBACK

    def blob(self, rev: str, path: str):
        if not _FULL_OID.fullmatch(rev):
            return _FALLBACK
        found = self._ask(f"{rev}:{path}")
        if found is _FALLBACK or found is None:
            return found
        return found[2] if found[1] == "blob" else _FALLBACK

    def is_commit(self, oid: str) -> bool:
        found = self._ask(oid)
        return found is not _FALLBACK and found is not None and found[1] == "commit"

    def _tree(self, oid: str):
        if oid not in self._trees:
            found = self._ask(oid)
            if found is _FALLBACK or found is None or found[1] != "tree":
                return _FALLBACK
            width = len(found[0]) // 2
            raw, entries, i = found[2], {}, 0
            while i < len(raw):
                space = raw.index(b" ", i)
                nul = raw.index(b"\0", space)
                entries[raw[space + 1:nul]] = (raw[i:space].decode("ascii").zfill(6), raw[nul + 1:nul + 1 + width].hex())
                i = nul + 1 + width
            self._trees[oid] = entries
        return self._trees[oid]

    def _root(self, rev: str):
        if not _FULL_OID.fullmatch(rev):
            return _FALLBACK
        if rev not in self._roots:
            found = self._ask(f"{rev}^{{tree}}")
            if found is _FALLBACK or found is None or found[1] != "tree":
                return _FALLBACK
            self._roots[rev] = found[0]
        return self._tree(self._roots[rev])

    def entry(self, rev: str, path: str):
        """What `tree_entry` answers, `None` included, or `_FALLBACK`."""
        if not _plain_path(path):
            return _FALLBACK
        try:
            tree = self._root(rev)
            parts = path.encode("utf-8").split(b"/")
            for i, name in enumerate(parts):
                if tree is _FALLBACK:
                    return _FALLBACK
                found = tree.get(name)
                if found is None:
                    return None
                mode, oid = found
                if i == len(parts) - 1:
                    return mode, _entry_type(mode), oid
                if mode != _TREE_MODE:
                    return None
                tree = self._tree(oid)
        except (ValueError, UnicodeError):
            return _FALLBACK
        return _FALLBACK

    def files(self, rev: str, prefix: str):
        """(mode, oid, path) of what `ls-tree -r` lists under `prefix`, in its order, or `_FALLBACK`."""
        try:
            top = self.entry(rev, prefix)
            if top is _FALLBACK:
                return _FALLBACK
            if top is None:
                return []
            out: list[tuple[str, str, str]] = []
            pending = [(top[0], top[2], prefix)]
            while pending:
                mode, oid, path = pending.pop()
                if mode != _TREE_MODE:
                    out.append((mode, oid, path))
                    continue
                tree = self._tree(oid)
                if tree is _FALLBACK:
                    return _FALLBACK
                pending.extend(
                    (child_mode, child_oid, f"{path}/{name.decode('utf-8')}")
                    for name, (child_mode, child_oid) in reversed(tree.items())
                )
            return out
        except (ValueError, UnicodeError):
            return _FALLBACK

    def graph(self) -> dict[str, tuple[str, ...]] | None:
        if not self._graph_asked:
            self._graph_asked = True
            r = run_git(["rev-list", "--parents", f"--max-count={GRAPH_LIMIT + 1}", "--all", "HEAD"], self.cwd)
            lines = r.stdout.splitlines() if r.returncode == 0 else []
            if lines and len(lines) <= GRAPH_LIMIT:
                self._graph = {oid: tuple(parents) for oid, *parents in (line.split() for line in lines)}
        return self._graph

    def _ancestors(self, oid: str, graph: dict[str, tuple[str, ...]], stop: str | None = None) -> set[str] | None:
        seen = {oid}
        pending = [oid]
        while pending:
            for parent in graph[pending.pop()]:
                if parent not in graph:
                    return None
                if parent not in seen:
                    if parent == stop:
                        return {stop}
                    seen.add(parent)
                    pending.append(parent)
        return seen

    def is_ancestor(self, ancestor: str, descendant: str) -> bool | None:
        graph = self.graph()
        if graph is None or ancestor not in graph or descendant not in graph:
            return None
        if ancestor == descendant:
            return True
        reached = self._ancestors(descendant, graph, stop=ancestor)
        return None if reached is None else reached == {ancestor}

    def merge_bases(self, a: str, b: str) -> list[str] | None:
        graph = self.graph()
        if graph is None or a not in graph or b not in graph:
            return None
        of_a, of_b = self._ancestors(a, graph), self._ancestors(b, graph)
        if of_a is None or of_b is None:
            return None
        common = of_a & of_b
        if not common:
            return None
        below: set[str] = set()
        pending = [parent for oid in common for parent in graph[oid]]
        while pending:
            oid = pending.pop()
            if oid not in below:
                below.add(oid)
                pending.extend(graph[oid])
        return sorted(common - below)


def _plain_path(path: str) -> bool:
    return bool(path) and "\n" not in path and all(part not in ("", ".", "..") for part in path.split("/"))


def _entry_type(mode: str) -> str:
    return {_TREE_MODE: "tree", _GITLINK_MODE: "commit"}.get(mode, "blob")


_session: _Session | None = None


@contextlib.contextmanager
def reading_session(cwd: Path):
    """Batch the reads of the report: thousands of them cost one process each (#195).

    Only the report opens one. Outside it every function here runs the same
    git commands it always ran, so the verdict of the gate never depends on
    this code.
    """
    global _session
    if _session is not None:
        yield
        return
    _session = _Session(Path(cwd).resolve())
    try:
        yield
    finally:
        session, _session = _session, None
        session.close()


def _active(cwd: Path) -> _Session | None:
    if _session is None or Path(cwd).resolve() != _session.cwd:
        return None
    return _session


def _git_z(args: list[str], cwd: Path) -> list[str]:
    """Run a NUL-separated git command and return its non-empty fields."""
    return [f for f in _git(args, cwd).split("\0") if f]


def repo_root(cwd: Path) -> Path:
    return Path(_git(["rev-parse", "--show-toplevel"], cwd).strip())


def root_or_self(path: Path) -> Path:
    """The root of the worktree that contains `path`, or `path` itself outside one.

    `round` and `reviewer consent` both start here, so the repository a consent
    names is the one the round asks about from any subdirectory (#79).
    """
    try:
        return repo_root(path)
    except GitError:
        return path


def repository_identity(root: Path) -> str:
    """What a round and a consent call this repository: its normalised origin, or its root.

    Without a remote the identity is the path, which is why `root` has to be
    the root (`root_or_self`) and never the working directory.
    """
    return canonical_repository(root) or str(root)


def resolve_commit(rev: str, cwd: Path) -> str:
    """Canonical OID of a commit. Raises if unknown or ambiguous."""
    if not rev or not rev.strip():
        raise GitError("empty commit reference")
    out = _git(["rev-parse", "--verify", "--end-of-options", f"{rev}^{{commit}}"], cwd)
    oid = out.strip()
    if len(oid) != 40:
        raise GitError(f"'{rev}' did not resolve to a single commit")
    return oid


def resolve_declared_commit(declared: str, cwd: Path) -> str:
    if not re.fullmatch(r"[0-9a-f]{7,40}", declared or ""):
        raise GitError("it is not a commit hash")
    session = _active(cwd)
    if session is not None and len(declared) == 40 and session.is_commit(declared):
        return declared
    # No con resolve_commit: rev-parse prefiere un ref al prefijo de un objeto,
    # asi que un tag llamado como el hash abreviado ganaba, aun habiendo dos
    # commits con ese prefijo. --disambiguate lista objetos y nunca refs.
    candidates = _git(["rev-parse", f"--disambiguate={declared}"], cwd).split()
    commits = [oid for oid in candidates if _git(["cat-file", "-t", oid], cwd).strip() == "commit"]
    if not commits:
        raise GitError("no commit has that hash")
    if len(commits) > 1:
        raise GitError(f"{len(commits)} commits share that prefix, so only the full hash names one")
    if len(commits[0]) != 40:
        raise GitError("it did not resolve to a single commit")
    return commits[0]


def merge_base(base: str, head: str, cwd: Path) -> str:
    """The single merge base of the PR.

    `--all` on purpose: a criss-cross history can have several merge bases, and
    then there is no defined review scope to speak of. Better to say so than to
    silently pick one.
    """
    session = _active(cwd)
    bases = session.merge_bases(base, head) if session is not None else None
    if bases is None:
        bases = [line.strip() for line in _git(["merge-base", "--all", base, head], cwd).splitlines() if line.strip()]
    if not bases:
        raise GitError(f"no merge base between {base[:7]} and {head[:7]}")
    if len(bases) > 1:
        raise GitError(
            f"{len(bases)} merge bases between {base[:7]} and {head[:7]} (criss-cross history): "
            "the review scope of this PR is not defined"
        )
    return bases[0]


def is_ancestor(ancestor: str, descendant: str, cwd: Path) -> bool:
    session = _active(cwd)
    if session is not None:
        known = session.is_ancestor(ancestor, descendant)
        if known is not None:
            return known
    r = run_git(["merge-base", "--is-ancestor", ancestor, descendant], cwd)
    if r.returncode not in (0, 1):
        raise GitError(f"could not compare {ancestor[:7]} and {descendant[:7]}: {r.stderr.strip()}")
    return r.returncode == 0


def changed_status(a: str, b: str, cwd: Path) -> dict[str, str]:
    """Map path -> status letter for the a..b range.

    `--no-renames` keeps the output to A/M/D: a rename shows up as a delete plus
    an add, which is what the gate wants, since a renamed artifact is a mutated
    artifact.
    """
    fields = _git_z(
        ["--literal-pathspecs", "diff", SUBMODULES_VISIBLE, "--no-renames", "--name-status", "-z", f"{a}..{b}"],
        cwd,
    )
    out: dict[str, str] = {}
    i = 0
    while i < len(fields):
        if i + 1 >= len(fields):
            raise GitError("malformed git diff output: status without path")
        out[fields[i + 1]] = fields[i][0]
        i += 2
    return out


def changed_paths(a: str, b: str, cwd: Path) -> set[str]:
    """Paths whose git entry differs between a and b.

    git diff compares the whole entry, so this covers content, mode changes,
    deletions and type changes, which is exactly what "the reviewer saw this
    path in its final state" needs to mean.
    """
    return set(
        _git_z(
            ["--literal-pathspecs", "diff", SUBMODULES_VISIBLE, "--no-renames", "--name-only", "-z", f"{a}..{b}"],
            cwd,
        )
    )


def tree_entry(rev: str, path: str, cwd: Path) -> tuple[str, str, str] | None:
    """(mode, type, oid) of a path at a revision, or None if absent."""
    session = _active(cwd)
    if session is not None:
        found = session.entry(rev, path)
        if found is not _FALLBACK:
            return found
    if "\\" in path:
        return _entry_in_parent_tree(rev, path, cwd)
    out = _git_z(["--literal-pathspecs", "ls-tree", "-z", "--full-tree", rev, "--", path], cwd)
    if not out:
        return None
    meta, _, _name = out[0].partition("\t")
    parts = meta.split()
    if len(parts) < 3:
        return None
    return parts[0], parts[1], parts[2]


def _entry_in_parent_tree(rev: str, path: str, cwd: Path) -> tuple[str, str, str] | None:
    """`tree_entry` for a path that holds a backslash, read from its parent tree.

    Git for Windows turns the backslash of a pathspec into a separator, even
    under `--literal-pathspecs`: `ls-tree -- <path>` finds nothing there, and a
    file that exists for the gate on Linux is absent for it on Windows.
    `<rev>:<dir>` is not a pathspec and is read as written on every system.
    `--full-tree` because without it ls-tree filters by the directory it runs in.
    """
    _git(["cat-file", "-e", f"{rev}^{{tree}}"], cwd)
    parent, _, name = path.rpartition("/")
    r = run_git(["ls-tree", "-z", "--full-tree", f"{rev}:{parent}"], cwd)
    if r.returncode != 0:
        return None
    for entry in r.stdout.split("\0"):
        meta, _, entry_name = entry.partition("\t")
        parts = meta.split()
        if entry_name == name and len(parts) >= 3:
            return parts[0], parts[1], parts[2]
    return None


def list_tree(rev: str, prefix: str, cwd: Path) -> list[str]:
    """Every file path under a prefix at a revision."""
    return _git_z(
        ["--literal-pathspecs", "ls-tree", "-r", "-z", "--name-only", "--full-tree", rev, "--", prefix],
        cwd,
    )


def tree_files(rev: str, prefix: str, cwd: Path) -> list[tuple[str, str, str]]:
    """(mode, oid, path) of every file under a prefix at a revision, in the order of the tree."""
    session = _active(cwd)
    if session is not None:
        found = session.files(rev, prefix)
        if found is not _FALLBACK:
            return found
    r = run_git(["--literal-pathspecs", "ls-tree", "-r", "-z", "--full-tree", rev, "--", prefix], cwd)
    if r.returncode != 0:
        raise GitError(f"git ls-tree {rev[:7]} -- {prefix}: {r.stderr.strip() or 'failed'}")
    out: list[tuple[str, str, str]] = []
    for entry in r.stdout.split("\0"):
        meta, _, name = entry.partition("\t")
        parts = meta.split()
        if len(parts) >= 3 and name:
            out.append((parts[0], parts[2], name))
    return out


def show_text(rev: str, path: str, cwd: Path) -> str:
    session = _active(cwd)
    if session is not None:
        found = session.blob(rev, path)
        if found is None:
            raise GitError(f"could not read {path} at {rev[:7]}")
        if found is not _FALLBACK:
            return found.decode("utf-8")
    r = run_git(["show", f"{rev}:{path}"], cwd, text=False)
    if r.returncode != 0:
        raise GitError(f"could not read {path} at {rev[:7]}")
    return r.stdout.decode("utf-8")


def path_exists(rev: str, path: str, cwd: Path) -> bool:
    return tree_entry(rev, path, cwd) is not None


def canonical_repository(cwd: Path) -> str:
    """A stable identity for the repository, the same one from every spelling.

    `git@host:owner/name.git` and `https://host/owner/name` are the same place,
    so both have to reduce to the same string or a declaration produced under
    one spelling would look like it came from another repository. The HOST
    stays: a mirror on a different service shares the commits and is NOT the
    same repository, which is the case this identity exists to separate.
    """
    r = run_git(["config", "--get", "remote.origin.url"], cwd)
    return normalize_repository(r.stdout.strip() if r.returncode == 0 else "")


def normalize_repository(url: str) -> str:
    """The canonical form of a repository URL, whatever spelling it arrived in.

    Both sides of any comparison have to go through here, or the same place
    written two ways looks like two repositories and the check rejects a
    legitimate result.
    """
    if not url:
        return ""
    url = url.strip()
    for prefijo in ("ssh://", "https://", "http://", "git://"):
        url = url.removeprefix(prefijo)
    if "@" in url:
        url = url.split("@", 1)[1]
    return url.replace(":", "/", 1).removesuffix(".git").rstrip("/")
