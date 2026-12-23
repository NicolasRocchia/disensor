"""Command line interface: disensor {init, new, validate, gate, report, ...}.

v0.1 was published with Spanish subcommands and flags; they remain as
aliases (nuevo, validar, and the Spanish long flags) so existing scripts
and muscle memory keep working.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .brief import GATES, main_prompt
from .cost import reviewer_floor_warning
from .gate import main_gate
from .guide import main_guide, main_hash
from .init import main_init
from .pack import main_pack
from .pin import main_pin
from .report import DEFAULT_DIRECTORY, DEFAULT_OUT, iso_date, main_report
from .reviewers import main_reviewer
from .round import main_round
from .rules import validate_artifact
from .template import main_new


HELP_AFTER_INVALID = """
What to do next:
  disensor guide                     what every field expects, rule by rule
  disensor prompt --gate <plan|diff|architecture>
                                     the brief for the reviewer, if the round has not happened yet

A freshly created template is invalid on purpose: it is a form to fill with what
actually happened in the round, not a file to commit as it comes."""


def main_validate(args) -> int:
    # Sin esquema fijo: cada declaracion se valida contra la version que
    # declara. Cargar uno solo aca hacia que una declaracion historica valida
    # fuera rechazada por no tener campos que su version no conocia, que es
    # justo lo contrario de lo que el versionado promete.
    failed = False
    invalid_artifact = False
    for path in args.files:
        try:
            with open(path, encoding="utf-8") as f:
                artifact = json.load(f)
        except OSError as exc:
            print(f"{path}: cannot read ({exc.strerror or exc})")
            failed = True
            continue
        except UnicodeDecodeError:
            print(f"{path}: not UTF-8. A declaration is a UTF-8 JSON file; a shell redirection "
                  "can write another encoding without saying so")
            failed = True
            continue
        except json.JSONDecodeError as exc:
            print(f"{path}: not valid JSON ({exc})")
            failed = True
            continue
        errors = validate_artifact(artifact)
        print(f"{path}: {'VALID' if not errors else 'INVALID'}")
        for msg in errors:
            print(f"  {msg}")
        floor = reviewer_floor_warning(artifact)
        if floor:
            print(f"  warning: {floor}")
        failed = failed or bool(errors)
        invalid_artifact = invalid_artifact or bool(errors)
    if invalid_artifact:
        # The rule labels say what is wrong and nothing about where to look. For
        # someone on their first artifact that is a dead end, and the first
        # rejection is where people give up. Only shown for an artifact that was
        # read and rejected: after a missing file it would be noise.
        print(HELP_AFTER_INVALID)
    return 1 if failed else 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="disensor",
        description="Residue declaration of adversarial review (controlled disagreement).",
    )
    # El primer comando que un desconocido tipea despues de instalar. Corta e
    # imprime antes de validar el subcomando requerido, que es el estandar de
    # argparse; sin esto salia con un error de uso y codigo 2.
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="Scaffold a repository: config, CLAUDE.md section, filling skill, CI workflow and the .gitignore line for the report.")
    init.add_argument("--level", "--nivel", choices=["A", "B", "C"], default="B")
    # Los tres dicen cual del par CLAUDE.md/skill se escribe, asi que no pueden
    # convivir: resolver la contradiccion por orden de rama hace que una bandera
    # que prometio no escribir algo lo escriba igual.
    par = init.add_mutually_exclusive_group()
    par.add_argument("--no-claude", action="store_true", help="Do not touch CLAUDE.md nor the skill.")
    par.add_argument("--no-skill", action="store_true", help="Write the CLAUDE.md section but not the skill.")
    par.add_argument("--only-skill", action="store_true",
                     help="Write the skill but not the CLAUDE.md section, for a repository whose "
                          "agent is not Claude Code.")
    init.add_argument("--claude-global", action="store_true",
                      help="Write the Claude Code section and skill to ~/.claude instead of the repo. "
                           "With --upgrade, those are the ones brought up to date.")
    init.add_argument("--no-workflow", action="store_true", help="Do not write the CI workflow.")
    init.add_argument("--upgrade", action="store_true",
                      help="Bring the managed blocks of an older installation up to this version. "
                           "Only migrates what is still byte-identical to a known version; "
                           "anything edited is left alone and reported.")
    init.add_argument("--show", action="store_true",
                      help="Print what --upgrade would write, to resolve a conflict by hand.")
    init.set_defaults(func=main_init)

    new = sub.add_parser("new", aliases=["nuevo"],
                         help="Create an artifact template for the current event.")
    new.add_argument("--directory", "--directorio", default=".residue")
    new.add_argument("--gate", "--compuerta", choices=["plan", "diff", "architecture"], default="diff")
    new.add_argument("--level", "--nivel", choices=["A", "B", "C"], default="B")
    new.add_argument("--profile", "--perfil", choices=["full", "minimized"], default="full")
    new.add_argument("--round", metavar="RESULT", action="append",
                     help="Result of `disensor round` (or - for standard input): prefills what "
                          "the runner observed and anchors the declaration to the commits it "
                          "actually reviewed. Repeat it for an event with several rounds, oldest "
                          "first: the last one is the round the declaration is anchored to, and "
                          "the others are recorded with it.")
    new.set_defaults(func=main_new)

    validate = sub.add_parser("validate", aliases=["validar"],
                              help="Validate artifacts against the schema and rules R0 to R16.")
    validate.add_argument("files", nargs="+")
    validate.set_defaults(func=main_validate)

    gate = sub.add_parser(
        "gate",
        help="CI gate: validates the declarations this PR adds and applies policy G1 to G10.",
        # `help` solo se ve en el listado de `disensor --help`; `description` es lo
        # que muestra `disensor gate --help`, que es donde alguien mira cuando
        # quiere saber que hace este subcomando.
        description=(
            "CI gate: validates the residue declarations this PR adds and applies policy "
            "G1 to G10. Everything it decides comes from git objects in the merge-base..head "
            "range, never from the working tree."
        ),
    )
    gate.add_argument("--directory", "--directorio", default=".residue")
    gate.add_argument("--config", default="disensor.config.json")
    gate.add_argument("--base", default=None, help="Base SHA of the PR (defaults to the GitHub event).")
    gate.add_argument("--head", "--cabeza", default=None, help="Head SHA of the PR (defaults to the GitHub event).")
    gate.add_argument("--no-comment", "--sin-comentario", action="store_true",
                      help="Do not post a comment on the PR.")
    gate.add_argument("--no-report", action="store_true",
                      help="Do not write the residue report when the verdict is green.")
    gate.add_argument("--report-out", metavar="FILE", default=None,
                      help="Where to write the report on a green verdict (default: "
                           "informe-residuo.html at the repository root, only if git ignores it).")
    gate.set_defaults(func=main_gate)

    prompt = sub.add_parser(
        "prompt",
        help="Print the adversarial brief to hand to the reviewer from another model family.",
    )
    prompt.add_argument("--gate", "--compuerta", choices=list(GATES), default="diff")
    prompt.add_argument("--hash", action="store_true",
                        help="Print only the sha256: of the brief, the value prompt_hash expects.")
    prompt.add_argument("--output", "--salida", metavar="FILE",
                        help="Write the brief to a file, keeping the bytes the hash is computed over. "
                             "Safer than shell redirection, which on some shells re-encodes the output.")
    prompt.set_defaults(func=main_prompt)

    pin = sub.add_parser(
        "pin",
        help="Pin the gate Action to the commit SHA of its release tag, rewriting the workflows in place.",
        description=(
            "Asks the canonical repository which commit the release tag points at and "
            "rewrites every .github/workflows/ file that uses the Action to that SHA. "
            "A tag can be moved, so it is not a root of trust for the code that decides "
            "whether a merge is allowed; the commit SHA is. Annotated tags are resolved "
            "to the commit they wrap, never to the tag object."
        ),
    )
    pin.add_argument(
        "version", nargs="?", default=None,
        help="Release to pin, with or without the leading v (default: the installed version).",
    )
    pin.set_defaults(func=main_pin)

    pack = sub.add_parser(
        "pack",
        help="Print the full package for the reviewer: confinement, material and the brief.",
        description=(
            "The operational package of a round: the confinement rules, which repository and "
            "which material, where the report goes, and the packaged brief verbatim. A diff "
            "gate takes --base and --head; a plan or architecture gate takes --material, "
            "because that material usually does not live in the git range."
        ),
    )
    pack.add_argument("--gate", "--compuerta", choices=list(GATES), default="diff")
    pack.add_argument("--base", default=None, help="Base of the range (a diff gate needs it).")
    pack.add_argument("--head", "--cabeza", default=None, help="Head of the range (a diff gate needs it).")
    pack.add_argument("--material", default=None,
                      help="File with the plan or decision under review, or - for standard input.")
    pack.add_argument("--inline", action="store_true",
                      help="Diff gate: put the diff of the range inside the package, as a round "
                           "does for a reviewer that cannot run git.")
    pack.add_argument("--branch", default=None,
                      help="Branch name, for the reviewer's context. Delivery only: not in the hash.")
    pack.add_argument("--report", default=None,
                      help="Absolute path, outside the repository, where the reviewer must write.")
    pack.add_argument("--repository", default=None,
                      help="Path of the repository (defaults to the working directory). The package "
                           "names it by its origin URL, normalised, and resolves --base and --head "
                           "against it.")
    pack.add_argument("--directory", "--directorio", default=".residue",
                      help="Diff gate: the evidence directory, where the plans of the pull request "
                           "whose commitments travel in the package are read from.")
    pack.add_argument("--output", "--salida", metavar="FILE",
                      help="Write the package to a file, keeping its bytes. The pack_hash printed is "
                           "of the canonical package, delivery lines excluded.")
    pack.set_defaults(func=main_pack)

    rnd = sub.add_parser(
        "round",
        help="Run the adversarial round: package, reviewer, report and structured result.",
        description=(
            "Orchestrates the mechanical half of a round. It asks the policy whether a round "
            "is required at all, refuses to run on a dirty tree (a diff round reviews commits "
            "that already exist), picks the best reviewer registered on this machine, runs it, "
            "captures the report and emits a result anchored to the commits reviewed. It never "
            "reads the report: judging what the reviewer said is the assistant's work."
        ),
    )
    rnd.add_argument("--gate", "--compuerta", choices=list(GATES), default="diff")
    rnd.add_argument("--generator-family", required=True,
                     choices=["anthropic", "openai", "google", "meta", "mistral", "other"],
                     help="Family of the assistant that produced the material, to keep R4.")
    rnd.add_argument("--generator-model", default=None,
                     help="Exact model name of the generator, spelled as a reviewer of its family "
                          "was registered: the only thing that tells the generator's own model "
                          "(same_model_fresh_context) from another model of the family. Without "
                          "it, a reviewer of that family is recorded as the same model, the "
                          "least independence the round can claim.")
    rnd.add_argument("--base", default=None,
                     help="Target of the range (diff gate). For plan and architecture, the commit "
                          "whose configuration sets the criticality level; left out, HEAD's does.")
    rnd.add_argument("--head", "--cabeza", default=None)
    rnd.add_argument("--material", default=None,
                     help="Plan or decision under review (plan and architecture gates).")
    rnd.add_argument("--config", default="disensor.config.json")
    rnd.add_argument("--directory", "--directorio", default=".residue")
    rnd.add_argument("--repository", default=None)
    rnd.add_argument("--report", default=None,
                     help="Where to leave the reviewer's report: a file that does not exist yet, "
                          "outside the repository (default: a private temporary directory).")
    rnd.add_argument("--result", default=None,
                     help="File for the structured result, outside the repository. Left out or "
                          "-, the result goes to standard output, for a pipe.")
    rnd.add_argument("--timeout", type=int, default=900)
    rnd.add_argument("--check", action="store_true",
                     help="Only answer whether a round is required, without running one.")
    rnd.set_defaults(func=main_round)

    reviewer = sub.add_parser(
        "reviewer",
        help="Register and list the reviewers this machine can run.",
        description=(
            "The reviewers live on the machine, never in the repository: an entry is "
            "executable code, and a pull request that could add one would run commands on "
            "the machine of whoever reviews it. The assistant discovers and proposes; an "
            "entry outside the packaged catalogue needs the owner to approve it."
        ),
    )
    racc = reviewer.add_subparsers(dest="reviewer_action", required=True)

    rsug = racc.add_parser("suggest", help="Which catalogued reviewers this machine has (offline).")
    rsug.set_defaults(func=main_reviewer)

    rlist = racc.add_parser("list", help="Reviewers already registered.")
    rlist.set_defaults(func=main_reviewer)

    radd = racc.add_parser("add", help="Register a reviewer.")
    radd.add_argument("id")
    radd.add_argument("--family", choices=["anthropic", "openai", "google", "meta", "mistral", "other"])
    radd.add_argument("--model")
    radd.add_argument("--stdin", choices=["pack"], default=None,
                      help="Pass the package on standard input instead of as an argument.")
    radd.add_argument("--egress", choices=["local", "cloud", "unknown"], default="unknown")
    radd.add_argument("--material", choices=["agentic", "inline"], default=None,
                      help="How an entry outside the catalogue gets the change of a diff round: "
                           "agentic reads the range with git itself; inline, the default, gets "
                           "the diff inside its package. A catalogued recipe brings its own.")
    radd.add_argument("--max-inline-bytes", type=int, default=None, metavar="N",
                      help="Largest package with material inside (a diff round for an inline "
                           "reviewer, a plan, an architecture decision) this reviewer takes, in "
                           "UTF-8 bytes. Set it to what fits in the model's effective context "
                           "window with room for the answer: the round cannot see a backend cut "
                           "the prompt. ollama and entries outside the catalogue take no such "
                           "package without it.")
    radd.add_argument("--yes", action="store_true",
                      help="Approve exactly what the command prints before writing it.")
    radd.add_argument("--executable", metavar="PATH",
                      help="Absolute path of the native binary, for a catalogued recipe under "
                           "an isolation policy whose launcher this version cannot see through. "
                           "The entry is registered with unverified hardening: the hostile test "
                           "ran against the binary the installation resolves, not a file named "
                           "by hand.")
    # REMAINDER y no nargs=+: el argv de un revisor esta lleno de cosas que
    # parecen flags nuestros (-c, --model), y argparse las reclamaria para si.
    # Todo lo que sigue a --command es del revisor.
    radd.add_argument("--command", nargs=argparse.REMAINDER,
                      help="argv of the reviewer, everything after this flag. "
                           "Placeholders: {pack}, {report}.")
    radd.set_defaults(func=main_reviewer)

    rcon = racc.add_parser(
        "consent",
        help="Authorise sending this repository's material to a registered cloud reviewer.",
        description=(
            "Consent is scoped: it covers this repository, this recipe and these executable "
            "bytes. Authorising one project does not authorise the next one, and a changed "
            "command or a replaced binary invalidates it."
        ),
    )
    rcon.add_argument("id")
    rcon.add_argument("--revoke", action="store_true", help="Withdraw a consent already given.")
    rcon.set_defaults(func=main_reviewer)

    rrm = racc.add_parser("remove", help="Remove a registered reviewer.")
    rrm.add_argument("id")
    rrm.set_defaults(func=main_reviewer)

    rlog = racc.add_parser(
        "login",
        help="Sign a reviewer's isolated home in, as the owner (recipes under an isolation policy).",
        description=(
            "A reviewer under an isolation policy runs from its own CODEX_HOME, with nothing "
            "of this machine's codex configuration in it, so it needs its own credentials. "
            "This runs the CLI's login with that home and the terminal inherited: the owner "
            "completes it in the browser, or with --device-auth, or pipes a key to "
            "--with-api-key. disensor never reads, copies or stores credentials."
        ),
    )
    rlog.add_argument("id")
    rlog.add_argument("--status", action="store_true",
                      help="Only ask the CLI whether the isolated home is signed in.")
    rlog.add_argument("--device-auth", action="store_true",
                      help="Use the CLI's device code flow instead of the browser callback.")
    rlog.add_argument("--with-api-key", action="store_true",
                      help="The CLI reads the key from standard input; disensor does not.")
    rlog.set_defaults(func=main_reviewer)

    report = sub.add_parser(
        "report",
        help="Write a self-contained HTML report of the residue declarations: what stayed open, "
             "each declaration, the corpus and the cases.",
        description=(
            "Reads the declarations of a directory and writes ONE HTML file: CSS and JS inline, no "
            "network, opens with a double click and travels by mail. It reads, it does not validate: "
            "a file that is not the shape of a declaration is listed at the end and the rest goes on. "
            "The report cannot say that a residue item closed, because the artifact has no field for "
            "that; it says 'declared open on <date>, no later evidence of closure'. Exit codes: 0 "
            "written; 1 the directory holds no declaration; 2 the directory does not exist; 3 the "
            "output could not be written or was refused."
        ),
    )
    report.add_argument("--residue", "--directory", "--directorio", default=DEFAULT_DIRECTORY,
                        help="Directory of declarations, relative to the repository root (default: .residue).")
    report.add_argument("--out", "--output", "--salida", default=DEFAULT_OUT, metavar="FILE",
                        help=f"Output file, relative to the repository root (default: {DEFAULT_OUT}).")
    report.add_argument("--open", action="store_true", help="Open the report in the system browser.")
    report.add_argument("--since", type=iso_date, default=None, metavar="DATE",
                        help="Only declarations whose event.created_at falls on or after this date "
                             "(YYYY-MM-DD). A declaration whose date cannot be read is kept and marked.")
    report.add_argument("--branch", default="HEAD", metavar="REF",
                        help="Branch whose first-parent history the Tablero view crosses with the declarations "
                             "at its tip, to list the merges that demanded a review and carry none (default: HEAD).")
    report.add_argument("--config", default="disensor.config.json", metavar="FILE",
                        help="Configuration file, read at the tip of --branch, that decides which merges demanded "
                             "a review: the same file the gate runs with (default: disensor.config.json).")
    report.add_argument("--quiet", action="store_true", help="Print nothing on success.")
    report.set_defaults(func=main_report)

    guide = sub.add_parser(
        "guide",
        help="Print the event runbook and the artifact filling guide (for any coding agent or human).",
    )
    guide.add_argument("--lang", "--idioma", choices=["en", "es"], default="en",
                       help="Language of the filling guide. The English text is the normative one; "
                            "the runbook is English only.")
    parte = guide.add_mutually_exclusive_group()
    parte.add_argument("--runbook", action="store_true",
                       help="Only the event runbook: the same text init installs as a Claude Code skill.")
    parte.add_argument("--filling", "--llenado", action="store_true",
                       help="Only the artifact filling guide.")
    guide.set_defaults(func=main_guide)

    hash_ = sub.add_parser("hash", help="Compute the sha256:<hex> value for prompt_hash from a file or text.")
    src = hash_.add_mutually_exclusive_group(required=True)
    src.add_argument("file", nargs="?", help="File to hash (e.g. the adversarial brief).")
    src.add_argument("--text", help="Hash this literal text instead of a file.")
    hash_.set_defaults(func=main_hash)
    return p


def _utf8_output() -> None:
    # Una salida redirigida en Windows es cp1252, tambien bajo `python -I`: una
    # ruta que no entra ahi revienta en print() y el gate queda sin veredicto (#199).
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="backslashreplace")


def main() -> None:
    _utf8_output()
    args = build_parser().parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
