from __future__ import annotations

from typing import TypeGuard

ROUND_EXTENSION = "dev.disensor.round"


def _is_number(value) -> TypeGuard[int | float]:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def reviewer_floor_warning(artifact) -> str | None:
    # Aviso y no regla: el espacio de extensiones queda fuera del protocolo y
    # las reglas no lo interpretan.
    if not isinstance(artifact, dict):
        return None
    metrics = artifact.get("metrics")
    extensions = artifact.get("extensions")
    round_data = extensions.get(ROUND_EXTENSION) if isinstance(extensions, dict) else None
    cycle = metrics.get("extra_time_sec") if isinstance(metrics, dict) else None
    reviewer = round_data.get("reviewer_seconds") if isinstance(round_data, dict) else None
    if not (_is_number(cycle) and _is_number(reviewer) and cycle < reviewer):
        return None
    return (
        f"`metrics.extra_time_sec` is {cycle} and the reviewer alone took {reviewer} seconds "
        f"(`reviewer_seconds` in the `{ROUND_EXTENSION}` extension). The cycle includes the "
        "round, so it cannot cost less: count it from before the round, or leave it out if "
        "you did not time it."
    )
