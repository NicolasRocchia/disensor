import json
import os
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

from disensor import gitctx

SRC = Path(__file__).resolve().parents[1] / "src"

# `Á` es 0xC3 0x81 en UTF-8 y 0x81 no existe en cp1252: esa lectura falla. `ó`
# es 0xC3 0xB3, que cp1252 si decodifica, como mojibake. Los dos caminos de #199.
SIN_BYTE_EN_CP1252 = "Ánimo.py"
MOJIBAKE_EN_CP1252 = "información.py"
FUERA_DE_CP1252 = "日本.py"
SIN_COMMITEAR = "Índice.md"

LECTURA = """
import json, sys
from pathlib import Path
from disensor import gitctx, round as ronda
cwd = Path.cwd()
print(json.dumps({
    "status": gitctx.changed_status("main", "rama", cwd),
    "paths": sorted(gitctx.changed_paths("main", "rama", cwd)),
    "tree": gitctx.list_tree("rama", ".", cwd),
    "entry": gitctx.tree_entry("rama", sys.argv[1], cwd) is not None,
    "state": ronda.tree_state(cwd),
}))
"""


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false",
         "-c", "core.precomposeunicode=true", *args],
        cwd=repo, check=True, capture_output=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "a.txt").write_bytes(b"a\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "base")
    git(tmp_path, "checkout", "-q", "-b", "rama")
    (tmp_path / SIN_BYTE_EN_CP1252).write_bytes(b"x = 1\n")
    (tmp_path / MOJIBAKE_EN_CP1252).write_bytes(b"y = 1\n")
    (tmp_path / FUERA_DE_CP1252).write_bytes(b"z = 1\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "cambio")
    (tmp_path / SIN_COMMITEAR).write_bytes(b"z\n")
    return tmp_path


def nfc(texto: str) -> str:
    return unicodedata.normalize("NFC", texto)


def sin_utf8(repo: Path, *argv: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING", "LANG")}
    env.update(PYTHONPATH=str(SRC), PYTHONCOERCECLOCALE="0", LC_ALL="C")
    return subprocess.run(
        [sys.executable, "-X", "utf8=0", *argv], cwd=repo, env=env, capture_output=True, check=False,
    )


def test_paths_outside_ascii_are_read_whatever_the_locale_says(repo: Path):
    r = sin_utf8(repo, "-c", LECTURA, SIN_BYTE_EN_CP1252)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    leido = json.loads(r.stdout)
    esperadas = sorted([SIN_BYTE_EN_CP1252, MOJIBAKE_EN_CP1252, FUERA_DE_CP1252])

    assert {nfc(p): s for p, s in leido["status"].items()} == {p: "A" for p in esperadas}
    assert sorted(nfc(p) for p in leido["paths"]) == esperadas
    assert sorted(nfc(p) for p in leido["tree"]) == sorted([*esperadas, "a.txt"])
    assert leido["entry"] is True
    assert SIN_COMMITEAR in nfc(leido["state"])


def test_the_gate_reaches_a_verdict_and_names_the_paths_in_utf8(repo: Path):
    r = sin_utf8(repo, "-m", "disensor", "gate", "--base", "main", "--head", "rama")
    salida = nfc(r.stdout.decode("utf-8"))
    assert r.returncode == 1, salida + r.stderr.decode("utf-8", "replace")
    for ruta in (SIN_BYTE_EN_CP1252, MOJIBAKE_EN_CP1252, FUERA_DE_CP1252):
        assert ruta in salida


def test_output_that_is_not_utf8_is_an_error_that_says_so(tmp_path: Path, monkeypatch):
    def invalido(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout=b"a\xffb\0", stderr=b"")

    monkeypatch.setattr(gitctx.subprocess, "run", invalido)
    with pytest.raises(gitctx.GitError, match="not valid UTF-8"):
        gitctx.run_git(["ls-tree", "-z", "HEAD"], tmp_path)
    assert gitctx.run_git(["ls-tree", "-z", "HEAD"], tmp_path, text=False).stdout == b"a\xffb\0"


def test_git_is_never_asked_to_decode_with_the_locale(tmp_path: Path, monkeypatch):
    vistos: list[dict] = []
    real = subprocess.run

    def espia(cmd, **kwargs):
        vistos.append(kwargs)
        return real(cmd, **kwargs)

    monkeypatch.setattr(gitctx.subprocess, "run", espia)
    gitctx.run_git(["--version"], tmp_path)
    assert vistos and not any(
        k.get("text") or k.get("universal_newlines") or k.get("encoding") for k in vistos
    )
