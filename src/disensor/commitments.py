"""The commitments a plan leaves for the diff of the same pull request.

From residue/v0.5 an incorporated finding of a plan gate declaration is a
commitment, unless it closed in the plan itself (closed_in_plan). The diff
round receives each one as its commitment/v1 projection, and the diff
declaration answers it by pair and fingerprint.

The fingerprint is the sha256 of the projection in canonical JSON: sorted keys,
no insignificant whitespace, UTF-8 without escaping. The projection holds only
strings, so this is RFC 8785 for every value it can carry.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from . import gitctx
from .rules import applies_from, validate_artifact

PROJECTION = "commitment/v1"
PROJECTED_FIELDS = ("title", "description", "location", "remedy_adjustment")


@dataclass(frozen=True)
class Commitment:
    plan_event: str
    finding: str
    projection: dict
    commitment_hash: str
    path: str

    @property
    def pair(self) -> tuple[str, str]:
        return self.plan_event, self.finding

    def anchor(self) -> dict:
        return {"plan_event": self.plan_event, "finding": self.finding,
                "commitment_hash": self.commitment_hash}


@dataclass(frozen=True)
class Diagnostic:
    path: str
    reason: str
    detail: str

    def as_dict(self) -> dict:
        return {"path": self.path, "reason": self.reason, "detail": self.detail}


def canonical_bytes(value) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def project(plan_event: str, finding: dict) -> dict:
    out = {"plan_event": plan_event, "finding": finding["id"]}
    for field in PROJECTED_FIELDS:
        if field in finding:
            out[field] = finding[field]
    return out


def commitment_hash(projection: dict) -> str:
    return "sha256:" + hashlib.sha256(canonical_bytes(projection)).hexdigest()


def is_commitment(finding: dict) -> bool:
    kind = (finding.get("fix_verification") or {}).get("type")
    return finding["final_state"] == "incorporated" and kind != "closed_in_plan"


def pair_order(pair: tuple[str, str]) -> tuple[str, int]:
    return pair[0], int(pair[1][1:])


def commitments_of(declaration: dict, path: str) -> tuple[list[Commitment], list[Diagnostic]]:
    """The commitments of a declaration already valid against its schema."""
    if not applies_from(declaration["schema"], "residue/v0.5") or declaration["event"]["gate"] != "plan":
        return [], []
    if declaration["profile"] != "full":
        return [], [Diagnostic(path, "minimized",
                               "a minimized plan carries no text to answer: its commitments are not followed")]
    event = declaration["event"]["event_id"]
    out: list[Commitment] = []
    diagnostics: list[Diagnostic] = []
    for finding in declaration.get("findings", []):
        if not is_commitment(finding):
            continue
        projection = project(event, finding)
        try:
            digest = commitment_hash(projection)
        except UnicodeEncodeError:
            diagnostics.append(Diagnostic(
                path, "unhashable",
                f"finding {finding['id']} carries text that is not valid Unicode, so it has no fingerprint"))
            continue
        out.append(Commitment(event, finding["id"], projection, digest, path))
    return out, diagnostics


def plan_commitments(paths: Iterable[str], rev: str, repo: Path) -> tuple[list[Commitment], list[Diagnostic]]:
    """The commitments of the plans among `paths`, read at `rev`.

    A candidate that cannot be read or does not validate leaves a diagnostic
    instead of stopping the caller: it may have been a plan, so an empty result
    next to a diagnostic means incomplete, not none.
    """
    out: list[Commitment] = []
    diagnostics: list[Diagnostic] = []
    seen: dict[str, str] = {}
    for path in sorted(paths):
        try:
            data = json.loads(gitctx.show_text(rev, path, repo))
        except (gitctx.GitError, UnicodeDecodeError, json.JSONDecodeError):
            diagnostics.append(Diagnostic(path, "unreadable", "not a JSON document at the reviewed head"))
            continue
        if not isinstance(data, dict) or validate_artifact(data):
            diagnostics.append(Diagnostic(path, "invalid", "not a valid declaration at the reviewed head"))
            continue
        found, notes = commitments_of(data, path)
        diagnostics.extend(notes)
        if not found:
            continue
        event = data["event"]["event_id"]
        if event in seen:
            diagnostics.append(Diagnostic(path, "duplicate_event",
                                          f"declares the same event as {seen[event]}"))
            continue
        seen[event] = path
        out.extend(found)
    out.sort(key=lambda c: pair_order(c.pair))
    return out, diagnostics
