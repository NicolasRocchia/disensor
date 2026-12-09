import re
import sys

HEADER = "**The gate failed.**"
G9 = re.compile(r"^- `[^`]+`: \[G9\] the declaration this PR adds states '([^']*)' "
                r"and the current schema is (\S+?)\. ")
G1 = re.compile(r"^- \[G1\] ")


def rejections(output: str) -> list[str] | None:
    lines = output.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith(HEADER)), None)
    if start is None:
        return None
    found = []
    for line in lines[start + 1:]:
        if not line.strip():
            break
        found.append(line)
    return found


def judge(old: str, new: str, output: str, code: int) -> list[str]:
    if code == 0:
        return []
    if code != 1:
        return [f"el gate no dio veredicto (exit {code})"]
    lines = rejections(output)
    if lines is None:
        return ["exit 1 sin la lista de rechazos"]
    transitions = [line for line in lines if G9.match(line)]
    problems = []
    for line in lines:
        m = G9.match(line)
        if m:
            if m.groups() != (old, new):
                problems.append(f"un G9 de otra transición que {old} a {new}: {line}")
        elif not (transitions and G1.match(line)):
            problems.append(f"un rechazo que no es el cambio de versión: {line}")
    if not transitions:
        problems.append(f"exit 1 sin ningún G9 de {old} a {new}")
    return problems


def verdict(old: str, new: str, outcome: str, output: str, code: int) -> list[str]:
    if old == new:
        return [] if outcome == "success" else [
            f"la Action terminó en {outcome} con el gate fijado y este árbol en la misma versión ({new})"]
    return judge(old, new, output, code)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    old, new, outcome, path, code = argv
    output = ""
    if old != new:
        with open(path, encoding="utf-8", errors="replace") as f:
            output = f.read()
        print(output)
    problems = verdict(old, new, outcome, output, int(code))
    if problems:
        for p in problems:
            print(f"::error::{p}")
        return 1
    if old != new:
        print(f"El gate de este árbol rechaza solo la transición de {old} a {new}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
