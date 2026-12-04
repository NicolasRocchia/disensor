from __future__ import annotations

import json
from pathlib import Path

import pytest

from disensor.cli import build_parser
from disensor.cost import reviewer_floor_warning

EXAMPLE = Path(__file__).resolve().parents[1] / "spec" / "examples" / "example_2_diff_gate.json"

CASES = [
    pytest.param(118, 322, True, id="below"),
    pytest.param(322, 322, False, id="equal"),
    pytest.param(440, 322, False, id="above"),
    pytest.param(None, 322, False, id="no-cycle"),
    pytest.param(118, None, False, id="no-reviewer"),
    pytest.param(None, None, False, id="neither"),
]


def declaration(cycle, reviewer) -> dict:
    a = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    if cycle is not None:
        a["metrics"]["extra_time_sec"] = cycle
    if reviewer is not None:
        a["extensions"] = {"dev.disensor.round": {"reviewer_seconds": reviewer}}
    return a


def validate(tmp_path: Path, artifact: dict) -> int:
    path = tmp_path / "a.json"
    path.write_text(json.dumps(artifact), encoding="utf-8")
    args = build_parser().parse_args(["validate", str(path)])
    return args.func(args)


@pytest.mark.parametrize("cycle, reviewer, warns", CASES)
def test_validate_warns_only_when_the_cycle_is_below_the_reviewer_time(
        tmp_path, capsys, cycle, reviewer, warns):
    assert validate(tmp_path, declaration(cycle, reviewer)) == 0
    out = capsys.readouterr().out
    assert ": VALID" in out
    assert ("warning:" in out) is warns
    if warns:
        assert "`metrics.extra_time_sec` is 118 and the reviewer alone took 322 seconds" in out


def test_an_invalid_declaration_below_the_floor_gets_the_warning_too(tmp_path, capsys):
    a = declaration(118, 322)
    del a["findings"]
    assert validate(tmp_path, a) == 1
    out = capsys.readouterr().out
    assert ": INVALID" in out
    assert "warning: `metrics.extra_time_sec` is 118" in out


@pytest.mark.parametrize("artifact", [
    pytest.param([], id="not-an-object"),
    pytest.param({"metrics": [], "extensions": []}, id="containers-of-another-type"),
    pytest.param({"metrics": {"extra_time_sec": 1},
                  "extensions": {"dev.disensor.round": "322"}}, id="extension-not-an-object"),
    pytest.param({"metrics": {"extra_time_sec": 0},
                  "extensions": {"dev.disensor.round": {"reviewer_seconds": True}}},
                 id="reviewer-a-boolean"),
    pytest.param({"metrics": {"extra_time_sec": "FILL_IN"},
                  "extensions": {"dev.disensor.round": {"reviewer_seconds": 322}}},
                 id="cycle-still-a-marker"),
    pytest.param({"metrics": {"extra_time_sec": float("nan")},
                  "extensions": {"dev.disensor.round": {"reviewer_seconds": 322}}},
                 id="cycle-nan"),
])
def test_any_other_shape_reads_as_absent(artifact):
    assert reviewer_floor_warning(artifact) is None
