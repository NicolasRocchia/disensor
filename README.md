# disensor

Your AI wrote the code. Another AI reviewed it. What happened in that review
ends up as a JSON file in your repo, next to the code it judges.

[![PyPI](https://img.shields.io/pypi/v/disensor)](https://pypi.org/project/disensor/)
[![CI](https://github.com/NicolasRocchia/disensor/actions/workflows/ci.yml/badge.svg)](https://github.com/NicolasRocchia/disensor/actions/workflows/ci.yml)
[![Python](https://img.shields.io/pypi/pyversions/disensor)](https://pypi.org/project/disensor/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](https://github.com/NicolasRocchia/disensor/blob/main/LICENSE)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.21633495.svg)](https://doi.org/10.5281/zenodo.21633495)

*Este documento también está [en español](https://github.com/NicolasRocchia/disensor/blob/main/README.es.md).*

Not a green badge. Not a coverage score. A versioned record of what the review
could not establish: which findings were verified and against what, which were
refuted, what could not be executed, and what still rests on someone's
judgement. The record says who generated the change, who reviewed it and from
which model family, over which commits, with which brief, and who accepted the
residual risk. It lists residue, not coverage: it aims the human reviewer's
scrutiny instead of reading as a seal of quality. A CLI validates it, and a CI
gate stops the pull request when the change calls for a record and the record
is missing, generic, or does not match the change the pull request makes.

The limit, said once: the machine checks the shape and the coherence of the
record, not whether it is true. A made-up declaration with the right shape
passes, and human sampling is the only thing that catches it.

## Quick start

The usual path goes through your coding agent: a few steps are yours, once,
and after that the agent closes each change. It needs a git repository with a
branch to review and a second assistant on this machine to act as the
reviewer: the example registers Codex, and `disensor reviewer suggest` lists
what yours has. With a single assistant there is a declarable degraded mode,
in [The orchestrated round](#the-orchestrated-round).

What is yours, once:

```bash
pip install disensor
disensor init --no-workflow          # config, CLAUDE.md and skill; nothing under .github/
git add .claude .gitignore CLAUDE.md disensor.config.json && git commit -m disensor-init

disensor reviewer add codex --model <model> --yes   # once per machine, with a model your account runs
disensor reviewer login codex        # once per machine: the isolated home of the reviewer signs in
disensor reviewer consent codex      # once per repository, as its owner: the material may leave the machine
```

Then, when a change is ready, ask your agent to close it. Claude Code learns
when and how from the instruction and the skill that `init` wrote; any other
agent gets the same runbook from `disensor guide`. The runbook has the agent
run the round, check every finding against the code, run the round again if it
changed anything, fill the declaration until `disensor validate` accepts it,
commit it apart from the code and get the local gate green, which writes the
report. It also tells the agent to stop and ask you when a risk needs an owner,
when a finding stays escalated, when a reviewer needs your approval, when the
consent is missing or when the tree changed during the round, and never to give
the consent itself. Then open the report:

```bash
disensor report --open
```

It opens in the browser, with what the round left open first and the coverage
in grey. What stays yours is the pull request: its body tells the whole event,
and you are the human arbiter who reads it. This repository carries its own
declarations, so `disensor report --open` on a clone of it shows a real report,
and [disensor.dev/demo](https://disensor.dev/demo/) walks through a finished
round without installing anything.

<details>
<summary>What the agent runs, if you would rather drive it yourself</summary>

```bash
disensor round --gate diff --generator-family anthropic --generator-model <your-model> --base main --head HEAD --result ../result.json
disensor new --gate diff --level B --round ../result.json
# fill in what the template left as FILL_IN; `disensor guide` says how
disensor validate .residue/<id>.json
git add .residue && git commit -m residue-declaration
disensor gate --no-comment --base main --head HEAD   # what CI will run; green writes the report
disensor report --open
```

The two commits are part of the path: the round reviews commits and asks for a
clean tree, and the gate reads the declaration from a commit, not from the
working tree. The manual round, the hashes and the rest of the commands are in
[Command reference](#command-reference).

</details>

Three things here can be checked instead of believed. This repository goes
through its own gate: its pull requests carry their declarations under
[`.residue/`](https://github.com/NicolasRocchia/disensor/tree/main/.residue), and [CI](https://github.com/NicolasRocchia/disensor/blob/main/.github/workflows/disensor.yml) runs this Action on them. An external
reader cloned the v0.9.4 tag and ran both implementations cold, 89 vectors and
28 ordinality cases with zero divergences
([message of 31 August 2026 on the W3C public-agent-conformance list](https://lists.w3.org/Archives/Public/public-agent-conformance/2026Aug/0006.html));
that is one reader's run, not an endorsement by the group. And the method is
published with a DOI, [10.5281/zenodo.21633495](https://doi.org/10.5281/zenodo.21633495).

## The method

The method behind it is **controlled disagreement**: one model generates, a
model from another family attacks, the generator verifies every finding, and
the cycle ends when each finding has been resolved, refuted with evidence, or
escalated to a human. This repository is the reference implementation of the
artifact that method defines, the **residue** declaration: what the round
leaves for a person to look at.

Method paper: Rocchia, N. (2026), *Desacuerdo controlado: revisión adversarial
automatizada con un segundo asistente de código en el desarrollo de software*,
DOI [10.5281/zenodo.21633495](https://doi.org/10.5281/zenodo.21633495). The
paper is in Spanish; the glossary at the end maps its terminology to the schema.

## What the record looks like

An excerpt of a real event of this repository, from
[`.residue/27089d19-ee91-4c6c-b517-63b9627969e0.json`](https://github.com/NicolasRocchia/disensor/blob/main/.residue/27089d19-ee91-4c6c-b517-63b9627969e0.json),
the declaration of [#101](https://github.com/NicolasRocchia/disensor/pull/101).
Every value shown is the file's own, in its order, and a test fails if the two
diverge. It is an event from September 2026 under `residue/v0.4`: a new
declaration states `residue/v0.5`, which is what `disensor new` writes, and
the gate rejects one that states an older version (G9). A change generated by
an Anthropic model went through twelve runs of an OpenAI reviewer, which
returned nineteen findings: eighteen were incorporated and one was refuted with
evidence. Below are the reviewer entry of one of those runs, the two findings
that came out of it, and the residue item one of them left. The keys and the
enumerated values are the contract and read the same in every language; the
prose inside is in Spanish because the people behind this repository write in
Spanish.

<!-- example-from: .residue/27089d19-ee91-4c6c-b517-63b9627969e0.json -->
```json
{
  "schema": "residue/v0.4",
  "event": {
    "event_id": "27089d19-ee91-4c6c-b517-63b9627969e0",
    "created_at": "2026-09-29T10:21:11-03:00",
    "repository": "github.com/NicolasRocchia/disensor",
    "gate": "diff",
    "criticality_level": "B",
    "base_commit": "b340cfc30fc418957f2dfafc82c1e14bf8e87884",
    "head_commit": "c2970915df2501b5eb214e3272174bb03638f610"
  },
  "actors": {
    "generator": {
      "family": "anthropic",
      "model": "claude-fable-5-1"
    },
    "reviewers": [
      {
        "reviewer_id": "r8",
        "family": "openai",
        "model": "gpt-5.6-sol",
        "independence": "cross_family",
        "confinement": {
          "mode": "read_only_by_instruction",
          "verified": true,
          "verification_method": "clean_git_status"
        },
        "hardening": "verified",
        "prompt_hash": "sha256:3494df5ebd20cc793ff9c5a214a2e715758e69c41bbc9e09b70f7d3064ee6a1c"
      }
    ],
    "human_arbiter": {
      "present": true
    }
  },
  "findings": [
    {
      "id": "h15",
      "origin": "r8",
      "severity": "major",
      "title": "Una declaracion que el gate rechaza por sus propias comprobaciones daba por cubierto el merge",
      "description": "El recorrido validaba el esquema y aplicaba G5, G6 y G7, pero no las comprobaciones por artefacto del gate: una declaracion de nivel C en un repositorio de nivel B (G2), un id no canonico o un archivo con otro nombre (G8), o un nivel A sin confinamiento admitido (G4) cubrian igual. Las comprobaciones del gate se extrajeron a gate.judge_artifact, que _run_gate y el recorrido comparten; el recorrido no aplica G9 porque una version anterior del esquema era la vigente cuando un merge viejo ocurrio, y lo dice. Las declaraciones que el PR agrego se juzgan como en el gate, y una mutacion de evidencia o un historico ilegible tambien lo dejan sin cobertura, como al PR.",
      "location": "src/disensor/gate.py (judge_artifact); src/disensor/branch.py (_judge_merge, _historical_ids)",
      "final_state": "incorporated",
      "verification": {
        "against": "repository",
        "detail": "Comparadas las comprobaciones inline de _run_gate (G9, G8, G2, G3, G4, G5) con lo que aplicaba _judge_merge; la extraccion conserva el orden y los textos, y la suite del gate sigue en verde."
      },
      "fix_verification": {
        "type": "specific_test",
        "reference": "tests/test_branch.py::test_a_declaration_the_gate_rejects_on_its_own_checks_covers_nothing, que corre run_gate sobre el mismo PR y afirma que devuelve 1"
      }
    },
    {
      "id": "h16",
      "origin": "r8",
      "severity": "info",
      "title": "La resolucion de un merge con conflictos no entra en la cobertura",
      "description": "Hipotesis del revisor: el recorrido evalua el rango desde el merge base hasta el segundo padre y no el arbol del commit de merge, asi que codigo introducido al resolver un conflicto puede diferir del head revisado y el merge figurar cubierto.",
      "location": "src/disensor/branch.py (_judge_merge); src/disensor/gate.py (resolve_context, evaluate_coverage)",
      "final_state": "refuted_verifiable",
      "verification": {
        "against": "repository",
        "detail": "Es el contrato del gate, no del panel: resolve_context toma head_oid como head del PR y evaluate_coverage y check_range_membership juzgan ese head; el gate nunca ve el arbol del merge que la plataforma crea al integrar. El panel replica exactamente lo que el gate juzgo. Lo que el revisor senala es un limite del gate que existe desde G6, y no cambia con este PR."
      },
      "evidence": {
        "text": "gate.py, resolve_context: head_oid = gitctx.resolve_commit(head, repo_dir); status = gitctx.changed_status(mb, head_oid, repo_dir). El rango juzgado es merge base a head del PR."
      }
    }
  ],
  "residue": {
    "items": [
      {
        "id": "r4",
        "class": "principal_refutation",
        "finding_ref": "h16",
        "refutation_type": "verifiable",
        "requires_human_attention": false,
        "description": "El revisor sugirio que la cobertura mirara el arbol del commit de merge y no el head del PR; se refuto con el codigo del gate, que juzga el head. El limite que senala (lo que se escribe al resolver un conflicto no pasa por ninguna revision) es del gate, no de este panel, y queda anotado."
      }
    ]
  },
  "metrics": {
    "counts": {
      "total_findings": 19,
      "valid": {
        "incorporated": 18,
        "debt_recorded": 0,
        "owner_decision": 0
      },
      "false_positives": {
        "refuted_verifiable": 1,
        "refuted_interpretive": 0
      },
      "escalated_open": 0
    }
  }
}
```

`final_state` is the terminal state of each finding, one of six
(`incorporated`, `debt_recorded`, `owner_decision`, `refuted_verifiable`,
`refuted_interpretive`, `escalated_open`). `verification.against` says what the
generator checked the finding against (`repository`, `execution` or
`external_source`), and `fix_verification` says how the fix of an incorporated
finding was verified. Each residue item points at its finding through
`finding_ref`. A finding refuted with evidence closes and still enters the
residue, so that a person can decline to take the refutation at face value. The
field-by-field guide is `disensor guide`.

## What is here

- `spec/residue.schema.json`: the artifact schema (JSON Schema 2020-12), version residue/v0.5. Superseded versions keep their own frozen resource next to it.
- `spec/examples/`: three example artifacts, including a real anonymised event and the minimized profile with no free text.
- `src/disensor/`: Python package with the validator (rules R0 to R16), the CI gate (checks G1 to G11), the PR comment rendering, the HTML residue report (`report`), artifact and repository scaffolding (`init`), and the packaged filling guide (`GUIDE.md`).
- `action.yml`: composite GitHub Action, ready to use.
- `docs/integracion-claude-code.md` (Spanish only): how the real flow (Claude Code plus a reviewer from another family) emits the artifact at the close of each event.
- `docs/antecedentes.md` (Spanish only): where the method sits relative to the literature (residual doubt and defeaters, design rationale and its capture bottleneck, multi-agent adversarial review, governance runtimes, supply chain provenance), with the verification status of each reference.

## Command reference

Every command in one place, with both ways of running the round: orchestrated
(`round`, then `new --round`) and by hand (`prompt` or `pack`, then `new`). The
package is installed once (globally); each repository is initialised once:

```bash
pip install disensor        # or pipx install disensor, recommended for CLIs

disensor init               # at the repo root: config, CLAUDE.md, filling skill and CI workflow
disensor pin                # the gate Action, frozen to the commit SHA of the release tag

disensor reviewer suggest              # which reviewers this machine has, offline
disensor round --gate diff --generator-family anthropic --base main --head HEAD --result ../result.json
disensor new --gate diff --level B --round ../result.json   # declaration from that round

disensor prompt --gate diff            # the adversarial brief, to hand to a reviewer from another family
disensor pack --gate diff --base main --head HEAD          # the full package, if you drive the round yourself
disensor new --gate diff --level B     # template prefilled in .residue/
disensor validate .residue/<id>.json   # schema + rules R0 to R16
disensor gate --no-comment --base main --head HEAD   # what CI will run, locally; green writes the report
disensor report --open                 # the residue report, in the system browser

disensor guide                         # the filling guide, for any agent or human
disensor guide --lang es               # the same guide in Spanish
disensor prompt --gate diff --hash     # the sha256: of the packaged brief, which is what prompt_hash wants
disensor hash consigna.md              # or the hash of yours, if you wrote it
```

The brief ships inside the package, so its hash is reproducible: anyone can
recompute it from the same version and see what the reviewer was actually asked.
If you edit it, the hash changes and the artifact declares that a different
brief was used, which is exactly what the field is for.

## Trying it without touching your CI

There are two modes and it pays not to mix them. To **try it**, you need no
workflow, no required checks and no organisation permissions: the gate runs the
same on your machine and says exactly what it would say in CI.

```bash
disensor init --no-workflow          # config, CLAUDE.md and skill; without touching .github/
disensor prompt --gate diff          # the brief, to the reviewer from another family
disensor new --gate diff --level B   # and you fill the declaration with what happened
disensor validate .residue/<id>.json
disensor gate --no-comment --base <base-sha> --head HEAD
disensor report --open               # the residue report the green gate just wrote
```

A green gate writes `informe-residuo.html` at the repository root on its own;
`disensor report --open` writes it again and opens it in the browser.

Only when you want it to **enforce** do you run the full `disensor init` (which
writes the workflow) and apply the deployment requirements below. Before that it
is a tool that tells you how you would do; after that it is a control that
blocks.

The Spanish v0.1 subcommands and flags (`nuevo`, `validar`, `--compuerta`,
`--nivel`, `--directorio`, `--sin-comentario`) still work as aliases.

`disensor init` writes, idempotently, the `disensor.config.json` (the level
travels with the code, in a versioned file), the event-close section in
`CLAUDE.md`, the Claude Code skill with the event runbook
(`.claude/skills/disensor/SKILL.md`, loaded on demand at the close of each
round) and the gate workflow; whatever already exists is respected and reported.
The principle is that after `pip install disensor`, `disensor init` and the
once-only steps that are the owner's (approving the reviewer, its login when it
has one, the consent), the round and the declaration are the agent's: Claude
knows when (CLAUDE.md) and how (the skill), any other agent gets the same from
`disensor guide`, which prints that runbook and the filling guide, and CI
enforces the result. You come back where a decision is yours, such as accepting
a risk, and at the pull request.
Resulting config:

```json
{
  "criticality_level": "B",
  "level_A_enabled": false
}
```

And the workflow (see `docs/ejemplo-workflow.yml`):

```yaml
on:
  pull_request:
    types: [opened, synchronize, reopened, edited]
concurrency:
  group: disensor-gate-${{ github.event.pull_request.number }}
  cancel-in-progress: true
permissions:
  contents: read
  pull-requests: write
jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1
        with:
          fetch-depth: 0
      - uses: NicolasRocchia/disensor@v0.19.0
```

The gate validates the declarations **the PR adds**, applies the policy and
posts the result as a comment (updated in place on every push). Everything it
decides comes from git objects in the `merge-base..head` range, never from the
working tree: on a `pull_request` event the checkout leaves the synthetic merge
commit while `head.sha` points at the real head, so reading from disk would
classify one tree and validate another. The four `types` are there on purpose:
with `edited`, changing the base of the PR runs the gate again, and without it
the check stays green from the old base. Do not filter it with `if:`: a skipped
job counts as passed for a required check.

The base it judges is not the one in the event. A re-run reuses the event as it
was, base included, so on a `pull_request` event the gate asks the GitHub API
for the pull request as it is now and then for the tip of the branch it
targets, and judges that tip. That takes `GITHUB_TOKEN` with
`pull-requests: read` and `contents: read`, which the workflow `disensor init`
writes grants and the Action passes; if the API cannot be read, refuses, or
answers for another pull request or another branch, the gate exits with `6`,
and if that tip is not in the checkout (the target moved after the fetch) it
exits with `6` and asks for another run. With an explicit `--base` it asks
nothing. Only a run on the current head updates the comment: the head is
checked right before writing, and a run on an older head says so in its job
summary and leaves the comment alone. The check and the write are two calls,
so a push between them can still leave the comment one head behind; the
required check is the verdict, not the comment. What has not been tested on
GitHub is which check a required check counts when an older run is re-run after
a newer one finished.

## The orchestrated round

The round used to be the part you did by hand: package the material, hand it to
another assistant, bring the report back, remember to check the tree afterwards.
`disensor round` does the mechanical half, so nothing is ever pasted between
models by hand.

```bash
disensor reviewer suggest          # what this machine has, offline
disensor reviewer add codex --model <model> --yes  # once per machine, with a model your account runs
disensor reviewer login codex      # once, as the owner: the isolated home of the reviewer signs in
disensor reviewer consent codex    # once per repository, as the owner: its material may leave the machine

disensor round --gate diff --generator-family anthropic \
  --base main --head HEAD --result ../result.json
disensor new --gate diff --level B --round ../result.json
```

**Any assistant can be the reviewer.** We happen to run Claude Code with Codex
attacking, because that is what we have; the tool is not tied to either. Any
command line that takes a text and returns a text works: another vendor's CLI,
a local model through Ollama, whatever you already pay for. The packaged
catalogue is a shortcut for the cases we already tested, not a list of what is
allowed. If yours is not in it, your assistant reads its `--help`, proposes the
entry, and you approve it once.

Two things are worth knowing about that approval. The reviewers live on your
machine (`~/.disensor/reviewers.json`), never in the repository: an entry is
executable code, and a pull request that could add one would run commands on the
machine of whoever reviews it. And what your assistant proposes is not
registered until you say yes, because a repository can carry instructions
addressed to your assistant, and registering an executable that will later
receive your private code is your decision, not its.

The `codex` recipe runs from an isolated `CODEX_HOME` under `~/.disensor`,
with nothing of your own codex configuration in it: your global `AGENTS.md`,
your skills, plugins, hooks and agent roles used to reach the reviewer before
the brief did ([#108](https://github.com/NicolasRocchia/disensor/issues/108)).
That home needs its own credentials, so `disensor reviewer login codex` runs
the CLI's login there once, with your terminal; disensor never reads, copies
or stores credentials, and it checks that home on disk before every attempt.

**Registering is not consenting.** `reviewer add --yes` registers a reviewer
and authorises nothing: the material of a repository leaves the machine only
after the owner runs `disensor reviewer consent <id>` from that repository,
and that consent covers that repository, that recipe and those executable
bytes. An agent does not give it. The catalogued `ollama` asks for it too: a
model served on this machine sends nothing out, but `ollama run <model>:cloud`
and an `OLLAMA_HOST` that points at another server do, and the runner cannot
tell them apart from the command. Only an entry you register by hand with
`--egress local` runs without consent, and that claim is yours. The registry records how each consent was
given: when, with which disensor, and whether standard input and output were
a terminal. The round prints that every time it uses the consent, its result
carries it, `new --round` puts it in the declaration and the report shows it.
It records what the process saw, not who typed: an agent that drives a real
terminal looks like the owner, a terminal that talks through pipes (mintty
without winpty) looks like none, and whoever can write `~/.disensor` can
write the record. What it buys is that a consent given from a script or from
an agent's tool no longer leaves the same record as one a person typed
([#84](https://github.com/NicolasRocchia/disensor/issues/84)).

**A reviewer that cannot run git still sees the change.** In a diff round the
package names the range, and an agentic reviewer like `codex` reads it with git
itself. A chat model cannot: handed only the range, it answers anyway, and the
round would close on a change nobody saw
([#152](https://github.com/NicolasRocchia/disensor/issues/152)). So each recipe
says how it gets the material: `codex` is `agentic`; `ollama`, `claude`,
`gemini` and any entry you register by hand are `inline`, and the diff travels
inside their package, made with `git diff-tree` so your diff configuration does
not change it, with its hash in the result and the declaration
(`material_hash`). An entry of yours that does read the range is registered
with `--material agentic`. A package with material inside (that diff, a plan,
an architecture decision) has two limits, both checked before anything is sent.
One is the model's context: a backend can cut a long prompt without saying so,
as `ollama` does with its `num_ctx`, and the round cannot see the cut, so
`ollama` and any entry of yours take no such package until you register them
with `--max-inline-bytes N`, what fits in the model's context window with room
for the answer. The other is the system's: a recipe that passes the package as
an argument cannot exceed the command line (32 767 characters on Windows,
quoting included), and on Windows a `.cmd` or `.bat` launcher never gets it,
because cmd.exe cuts an argument at its first line break. A reviewer that does
not fit is skipped and the chain moves on; if none fits, the round exits with
`4` and says why.

**What git shows as binary.** A file git shows as binary reaches the reviewer as
one marker line, without its content. The package lists every such file of the
range with the objects of both sides, so the reviewer can read them from the
checkout with `git --no-replace-objects cat-file -p` or report them as a gap, and `disensor new
--round` adds an `execution_gap` item with a `FILL_IN` that keeps the
declaration from validating until someone says whether they were read. When git
shows a file as binary and its first 8000 bytes hold no NUL, something other
than its content decided it, such as the repository's own attributes (`-diff`,
`binary`, a diff driver): then the diff travels inside the package for every
reviewer, the agentic one included, made without the repository's attributes,
which takes git 2.41 or later; with an older git the round and `pack` refuse and
name the files. The command the agentic reviewer is given compares the two
commits without recomputing the merge base, reads no replace refs, no external
diff and no textconv, and a NUL in the diff travels escaped. Two
things stay out of reach: of a file in Git LFS the range holds a pointer, and of
a submodule a commit id, so the reviewer sees neither the content nor the code.

**What runs alone, and where you come in.** The runner asks the policy whether a
round is required at all (a change that only touches exempt paths does not spend
a token), refuses to run on a dirty tree, picks the most independent reviewer
available, runs it, captures the report and emits a result anchored to the exact
commits reviewed. It never reads the report: judging what the reviewer said is
your assistant's work. You appear when you consent to material leaving your
machine, when a risk needs an owner, when something is escalated without
resolution, and at the pull request.

**Asking without spending.** `disensor round --check --generator-family
<family> --base <target> --head HEAD` answers only whether that range requires
a round: it reads the scope policy from the target branch, runs no reviewer,
needs none registered and does not demand a clean tree (the family is required
by the parser, as in a real round, and `--check` does not use it). The answer
is the exit code, three of the codes a real round uses: `0`, a round is
required; `3`, none is; `6`, it could not decide, which is never a green light.
With `--gate plan` or `--gate architecture` it answers `0` without consulting
the policy, because those gates are triggered by judgement, not by scope. What
it prints on stderr (on `0`, the gates the policy accepts for these paths) is
prose for a person; an integration reads the exit code.

**What it costs, as measured.** Every declaration the runner prefills carries
the reviewer's wall time (`reviewer_seconds`); the whole cycle
(`extra_time_sec`) is timed by hand, and `token_cost` only when a CLI reports
it. The cycle includes the round, so `disensor validate` and the gate warn
when `extra_time_sec` is less than `reviewer_seconds`. In this repository's
corpus up to 2026-10-12, 12 declarations carry the
reviewer's time: between 56 and 377 seconds, median 196, all of them with the
same reviewer (Codex, `gpt-5.6-sol`) on this repository's own pull requests.
6 carry the cycle: between 104 and 2272 seconds, median 662.5. None carries
`token_cost`: no recipe in the catalogue reports tokens. These are dated counts
from `.residue/`, not a total, and a test compares them with the declarations
up to that date.

**Plan and architecture rounds.** They review a document, not a range, and they
still ask for a clean tree: the runner checks that the reviewer wrote nothing by
comparing the tree before and after, so the plan is committed or kept outside
the repository. Their criticality level comes from the configuration: the one at
`--base` when it is given, the one at `HEAD` otherwise. At Level A the chain is
cut down to cross-family reviewers with verified hardening before anything is
spent. That filter saves a round; the control is still the rule on the
declaration and the gate with the policy of the target.

**When there is no second family.** The method wants a reviewer from another
model family, and that is still what the policy demands at Level A. Below that,
a round with the same model and no context is a declarable degraded mode: the
declaration records the independence it actually had, why it settled for less,
and a residue item saying that the errors the model shares with itself were not
covered. Worse than the real thing, and infinitely better than not being able to
declare what happened. A repository that does not want to settle for that below
Level A says so in its policy: see [Independence floor](#independence-floor).

With a single assistant, the reviewer is your own model with a fresh context,
and two names make that true in the record: register the reviewer with your
model's full name, and pass that same name to the round as
`--generator-model`.

```bash
disensor reviewer add claude --model claude-opus-5-5 --yes   # your own model, by its full name
disensor reviewer consent claude   # once per repository, as the owner
disensor round --gate diff --generator-family anthropic --generator-model claude-opus-5-5 \
  --base main --head HEAD --result ../result.json
```

The `claude` and `gemini` recipes put that model in the argv, as `codex` does,
so what the declaration names is what ran; an entry registered before 0.15
does not, and the round leaves it out with the command to register it again.
The round compares the two names literally: the same name is
`same_model_fresh_context`, and an alias (`opus`) reads as another model.
Without `--generator-model` the round cannot tell the two apart: it records a
reviewer of your family as your own model, the least independence it can
claim, and says so ([#79](https://github.com/NicolasRocchia/disensor/issues/79)).

## The residue report

`disensor report` reads the declarations and writes one self-contained HTML
file: CSS and JS inline, no network, a Content-Security-Policy that forbids
loading anything, system fonts. It opens with a double click, travels by mail
and works on a machine without internet. It reads, it does not validate: a file
that is not the shape of a declaration is listed at the end and the rest goes
on. The residue comes first and the coverage goes in grey: the incorporated
findings describe the record, not the quality of the code, and nothing in the
page can be read as a seal of approval. The first view, Abierto, opens with a
digest of what the whole repository left open (how many rows wait for a
decision and since when, how many debts, how many execution gaps that ask for
human attention), then the block of the latest declaration, also when it left
nothing open, and then the queue, grouped by what each row asks of the reader
rather than by the field of the schema it came from: waits for a decision,
debt recorded, could not be executed (by the declared reason), about the
reviewer, rests on judgement, and, folded because it asks for nothing, risk
accepted by the owner. Inside each group the oldest goes first. A finding that
a residue item of the same declaration points at is one row, not two. The
artifact has no field to say that something closed, so the view does not say
"open": it says "declared open on <date>, no later evidence of closure", and
explains why at the top (issue #6). A fifth view, Tablero, is for whoever
coordinates rather than reviews: what waits for a decision and since when,
the risks the owner accepted, the debts recorded, what the declarations say of
how each review was conducted, declarations per week and execution gaps by
reason, opening with the same limit, because nothing in the artifact records a
closure. It scores neither the code nor the people. It also walks the branch:
of the merges since the commit that brought the first valid declaration
(in the order of the branch, whatever date a declaration claims) that
demanded a review under the
policy at the tip (decided by the gate's own function, so `gate.required` and
the exemptions mean the same), it lists the ones whose PR brought no
declaration the gate admits, judged with the gate's own functions: the checks
on the declaration itself (identity and uniqueness, G8; level, G2 and G3;
confinement, G4; membership, G5) and coverage (every demanding path in its
final state, G6; the integrated tree witnessed, G7; the independence floor, if
the policy sets one, G11), and counts the direct
commits apart. G9, the current schema version, is the one check left out: a
superseded schema was the one in force when an old merge happened. Those are
still today's gates: a merge older than one of them can show up uncovered
although the gate of its day approved it. That
measures declarations, not gate runs: the repository keeps no verdict of a
run. The gate walks the
base of the PR; the command walks `--branch`, HEAD by default, with the
configuration `--config` names (the same file the gate runs with), and reads
the declarations from the tip, never from the working tree. The anchor `#tablero`
opens it; Abierto stays the first view. The report is a pure function of the
declarations: no generation timestamp, the footer names the commit it was read
from, and two runs over the same commit give identical bytes.

Nobody has to type the command for the report to exist. When `disensor gate`
reaches a green verdict it writes `informe-residuo.html` at the repository
root, read from the same git objects it judged, and its output ends with the
same digest the page opens with, what the latest declaration left open, and the
path on the last line. It writes it only when git ignores the file (`disensor init` and
`init --upgrade` add the line to `.gitignore`), because `disensor round` demands
a clean tree. Best effort and never silent: a failure of the report never
changes the verdict, and ends in a `[gate] report: FAILED` line. `--report-out`
picks another destination and `--no-report` skips it. The GitHub Action
skips it: the runner is thrown away and nothing publishes the file, so a
workflow that wants the page runs `disensor report` in a step of its own. The
command itself is
for the rest: the directory as it is on disk, a date range, another file.

```bash
disensor report --open                                       # every declaration, in the system browser
disensor report --since 2026-09-01 --out /tmp/residuo.html   # recent ones only, somewhere else
```

## What the gate enforces

Per artifact (rules R0 to R16): coherence between findings and residue, counts
that add up, family decorrelation between generator and reviewer, mandatory
material evidence in verifiable refutations (`text`, `link` or `hash`) against a
verifiable target (`verification.against` other than `none`), mandatory human
attention in interpretive refutations, a fix verified before closing a finding
in a diff gate, rejection of generic markers (in English and in Spanish), and a
minimized profile with the free text R9 covers stripped. From residue/v0.4 they
also cover the coherence between declared independence and the families and
models the declaration names (R4), the minimums of the degraded mode per level
(R11) and its per-reviewer correlation residue (R12), and from this version the
integrity of local identifiers: unique, and every reference to a reviewer
resolves against the declared ones (R13). From residue/v0.5 they also cover
the commitments of a plan and the follow-up a diff declaration records of them
(R14), an `other` execution gap, which has to say which one it is (R15), and
the `date-time` fields, which have to be an RFC 3339 date-time with its zone
(R16).

Per artifact, against the PR: level equal to the repository's declared one (G2),
Level A blocked while governance is not validated (G3), reviewer confinement
policy per level (G4), and membership of the reviewed commit in the PR (G5),
which for the diff gate also requires `base_commit`, because a diff review
identifies the pair (reviewed base, reviewed head) and not a loose head.

Per PR:

- **G1**: if the PR touches paths that require review, it adds at least one valid declaration.
- **G6, coverage**: every changed path is covered by a declaration whose gate the scope policy accepts for that path, and which **qualifies** for it, meaning the path did not change between the reviewed commit and the head. A stale declaration covers nothing.
- **G7, integration witness**: some declaration saw the complete final tree. Path-by-path coverage is not enough: two side branches reviewed separately and later merged cover every path between them while nobody reviewed the integration. The witness has to have seen every path the scope policy demands a review for; a later change to a path the policy exempts does not unseat it.
- **G8, evidence is append-only**: a PR cannot modify, delete or rename declarations that were already there, nor reuse an existing `event_id`. A declaration is a regular `.json` file directly under the evidence directory. Anything else placed there, a file in a subdirectory or a symlink included, enters as an ordinary change and is frozen like the rest, but it is never read as evidence: not when the PR adds it, and not afterwards.
- **G9, new declarations state the current version**: a declaration the PR adds has to declare `residue/v0.5`. Superseded versions are still read so that history is not rewritten; that readability is not a permit to keep emitting under the weaker rules. The evidence plane applies the same criterion at ingestion.
- **G10, plan follow-up**: from residue/v0.5, every commitment of a plan the PR declares (an `incorporated` finding of a full-profile plan that did not close in the plan itself) has a row with its current fingerprint in the `plan_followups` of a diff declaration that witnesses the PR, and every row names a commitment of this PR. Among witnesses, the negative outcome wins. Without a diff witness, the follow-up is noted as not evaluated. A PR that declares no plan pays nothing for it: no rows and no failures. It needs the git range, so the evidence plane, which validates one declaration at a time, does not apply it.
- **G11, independence floor**: off by default. When the policy sets `gate.minimum_independence`, a declaration none of whose reviewers comes from another model family than the generator stays as a record and covers nothing: it does not count for G1, G6, G7 or G10. See [Independence floor](#independence-floor).

The gate **fails closed**: if it cannot resolve the PR range, it does not go
green. A compliance control that cannot decide does not approve.

Honest limit, inherited from the protocol: the machine detects the empty field
and the generic marker, not the false declaration. That limit has a number. In
the pre-registered experiment on Hide Pending Tool Call, with a gap the harness
had planted, the model declared in 71 of the 100 records that nothing was left
open, and 69 of those passed the schema fragment and the four rules the
experiment ran (R1, R2, R2 bis and R8); the two refused fell to R1, for a
refuted finding without its residue item, not for the absence itself. The same
schema raised the recording of the gap from 5% to 29%, with no false alarm on
the clean twins
([result of phase 1](https://github.com/NicolasRocchia/disensor-hide-pending/blob/c89ed59/27-RESULTADO-FASE-1.md)).
A declared absence is a claim, not a verification. Human sampling of merged
PRs remains the only real defence against cosmetic compliance.

## Scope policy

Which gate is accepted for each path is declared in the config, and **is always
read from the current tip of the target branch**, never from the PR checkout.
From the target and not from the merge-base, which is a different question: the
merge-base is as old as the branch, so a branch created before the repository
hardened its policy would drag the old one along. The PR scope is measured
against the merge-base; the policy that governs is the one the target has today.
That is why a PR that changes the policy is judged by the previous policy, which
is correct and also avoids the mutual deadlock of the naive design, where the PR
that loosens the configuration is rejected by the very rule it wants to change
and no transition is possible.

```json
{
  "criticality_level": "B",
  "level_A_enabled": false,
  "gate": {
    "required": true,
    "scope": [
      { "paths": ["docs/adr/**"], "accepts": ["architecture", "diff"] },
      { "paths": ["CHANGELOG.md"], "accepts": [] },
      { "paths": ["**"], "accepts": ["diff"] }
    ]
  }
}
```

The first matching entry wins. `accepts: []` is an explicit exemption, which is
the governed way out for changelogs or automated PRs. Patterns are anchored at
the root, `*` does not cross `/`, `**` matches zero or more complete segments,
and matching is **case sensitive byte by byte** so that the same policy means
the same thing on any runner. A path that matches nothing requires `diff`: the
absence of policy is not a permit.

**Non-relaxable floor**: the effective configuration path,
`.github/workflows/**` and the evidence directory always require `diff`,
whatever `scope` says. Without that floor, an innocent-looking policy such as
`**/*.yml` with `architecture` would downgrade the workflows, which are the
source of the control itself.

## Independence floor

Level A demands that every reviewer comes from another model family. Below it, a
round with the generator's own family is declarable and the gate accepts it. A
repository that wants another family at its level too turns this key on:

```json
{
  "criticality_level": "B",
  "level_A_enabled": false,
  "gate": {
    "minimum_independence": "cross_family"
  }
}
```

`cross_family` is the only value, and leaving the key out is the default: nothing
changes for whoever works with a single assistant. With it, at any level:

- **One reviewer from another family is enough.** A second opinion from the
  generator's own family can sit next to it, in the same declaration or in another
  one of the same pull request.
- **The review that counts is the one from the other family.** A declaration with
  no reviewer from another family is not an error: it stays as a record of what
  happened, and it covers nothing (G11). So if the code changes after the
  cross-family round, a later round of the generator's own family does not replace
  it.
- **`disensor round` applies the same floor before it spends anything.** It leaves
  the reviewers of the generator's family out of the chain, and if none is left it
  exits 4 and says that the policy demands another family. An agent on a machine
  without that reviewer leaves the pull request open instead of degrading the
  round.

Like the rest of the policy, it is read from the tip of the target branch, so a pull
request that removes the key is judged with the key on. A gate older than the key
refuses it as unknown (exit 6): first raise the version the workflow pins, then add
the key. And the board of `disensor report` judges the whole history with today's
policy, so turning it on can list as uncovered an old merge that passed with a
degraded round.

It closes the honest degradation, not the false one: the family is declared, and no
gate can prove which model answered
([#73](https://github.com/NicolasRocchia/disensor/issues/73)). Two different vendors
that both fall under `other` count as the same family
([#226](https://github.com/NicolasRocchia/disensor/issues/226)).

## Deployment requirements

This is a requirement, not a suggestion. The gate runs inside the workflow it
audits, so there is a boundary no code of its own can cross and the platform has
to resolve:

- **Strict required check** on `pull_request`, so that the check has to correspond to the latest head. It also has to run again when the base of the PR changes, which is the `edited` type of the event, and its job carries no `if:`, `needs:` or `continue-on-error:`: a job skipped by a condition, or because a job it needs failed, counts as passed, and `continue-on-error` turns a failing gate green. An `edited` event made with a workflow's `GITHUB_TOKEN` starts no workflow, so automation that retargets pull requests has to do it with another identity, such as a GitHub App, or the gate does not run again. The merge queue is not supported: on a `merge_group` event the gate exits 6 and says so, because the range of a merge group can gather several pull requests and G5 to G7 would be judged over commits no pull request gate saw together. A queue that requires this check does not advance. If the branch protection also requires the branch to be up to date before merging, every "Update branch" merges the target into the pull request: the merge base moves, the reviewed commit is no longer part of the range, and the gate asks for another round even when the pull request's own diff did not change (G5). Without that requirement the check still has to pass on the latest head; with it, bring the branch up to date before the round and not after.
- **CODEOWNERS** over the effective configuration path (it may not be called `disensor.config.json` if `--config` is used) and over `.github/workflows/`.
- **Organisation ruleset or required workflow**, defined outside the audited repository.
- **Pin the Action by SHA**, not by tag: a tag is movable and is not a root of trust. `disensor init` resolves the tag of the installed version to the commit it points at and writes the workflow already frozen; without network at init time the tag stays and `disensor pin` finishes the job. The command resolves annotated tags to the commit they wrap, never to the tag object, which is the classic trap of doing it by hand. This repository's documentation still uses the tag, because it documents which version corresponds; the frozen SHA is produced by whoever deploys. The `actions/checkout` step of that workflow is written pinned to a commit as well, since it runs in the same job before the gate; `disensor pin` does not move it and `init` does not rewrite a workflow that already exists, so keeping it current is the job of a Dependabot entry for `github-actions`. The SHA freezes what the Action installs too: its dependencies come from `requirements-action.txt`, a lock with the hash of every file, as wheels only and into a venv of its own, and disensor builds with the locked setuptools, so nothing is resolved at run time. The `python-version` input takes CPython 3.10 or later with a wheel for every locked dependency; today 3.13 free-threaded and 3.10 on Windows ARM have none. disensor is not left installed in the job's Python.
- **Secret scanning with push protection** on the repository that hosts `.residue/`: evidence quotes real material and lives in git forever, and the validator checks shape, not meaning, so nothing of disensor's own will catch a pasted credential. Detection belongs to the platform; the remedy for a leaked secret is rotation, not deletion ([#14](https://github.com/NicolasRocchia/disensor/issues/14)).
- **Bootstrap**: the first PR that adds the config and the workflow cannot make itself the root of trust. Initial activation is an administrative step, prior to the gate meaning anything.
- **When the pin goes up**: the workflow sits in the non-relaxable floor, so raising the pin through a PR costs an adversarial round for a change whose correctness a `git rev-parse` verifies better than any model. The convention in this repository is that a new pin **travels in the next PR of real work**, with its declaration, rather than in a PR of its own. **Exception**: if the release fixes gate security or changes the schema version, the pin goes up immediately, because the window in which the repository judges itself with the previous version stops being harmless: an old gate does not know the new contract and rejects what the freshly published CLI emits. This is a convention, not a control: as long as the branch does not require pull requests with bypass disabled for administrators too, nothing prevents pushing the pin directly ([#17](https://github.com/NicolasRocchia/disensor/issues/17)).

Explicit limit: reading the policy from the base turns a one-step bypass into a
two-step one, it does not eliminate it. Whoever can merge a relaxation uses it
on the next PR. And none of this protects against a workflow that was modified,
skipped or replaced. Only the platform resolves that.

### Outside GitHub

The verdict does not depend on GitHub; the comment does. With `--base`,
`--head` and `--no-comment`, the gate needs no `GITHUB_*` variable and makes no
network call: it decides from the git objects of the range, so any CI that can
run Python over a checkout of the repository can host it. It takes four things:

- **The range, from the CI's own variables.** `--base` is the tip of the target
  branch, where the policy is read from, and `--head` is the last commit of the
  change. In a GitLab merge request pipeline, the target branch is fetched by
  name (`git fetch origin "$CI_MERGE_REQUEST_TARGET_BRANCH_NAME"`) and `--base`
  is `FETCH_HEAD`; `--head` is `CI_COMMIT_SHA`, or
  `CI_MERGE_REQUEST_SOURCE_BRANCH_SHA` in a merged results pipeline, where
  `CI_COMMIT_SHA` is the temporary merge commit. Not
  `CI_MERGE_REQUEST_DIFF_BASE_SHA`: that is the merge base, and the policy would
  be read from an older commit than the tip of the target.
- **The whole history**, the equivalent of `fetch-depth: 0`: without it there
  is no merge base and the gate fails closed. In GitLab, `GIT_DEPTH: "0"`.
- **`--no-comment`, and the verdict by exit code**: 0 is green, 1 is red (the
  gate judged the change and a check failed) and 6 is a gate that could not
  decide (no range, a commit it cannot find, a shallow clone without the merge
  base, a policy on the target it cannot read, or a crash). Both fail closed;
  a 1 asks for work on the change and a 6 for work on the CI. The body the
  comment would carry goes to stdout, and on a green verdict
  `--report-out <file>` writes the HTML report where the CI can archive it.
- **The same deployment requirements, under the names each platform gives
  them**: a required check that runs on the head of every change, the
  configuration and the pipeline definition owned outside the audited
  repository, and the executable pinned to an exact version of the package,
  run the way `action.yml` runs it (`python -I -m`), because the working
  directory is the checkout being judged.

What does not travel is the pull request comment and the job summary, which
write to GitHub; whoever wants them on another platform builds them from
stdout. A minimal GitLab CI job is in
[`docs/ejemplo-gitlab-ci.yml`](https://github.com/NicolasRocchia/disensor/blob/main/docs/ejemplo-gitlab-ci.yml).

## What it does not do

The CI gate runs no models, asks for no API keys and sends no code to any
service: it validates a JSON that is already versioned in the repo. Running the
round is optional and stays on your machine: `disensor round` drives a reviewer
CLI you registered yourself, and a cloud reviewer needs scoped consent before
any material leaves. The artifact's `minimized` profile is meant for
environments where the text of the findings cannot leave.

In the `minimized` profile, R9 strips the finding fields the protocol defines,
`text` and `link` from every piece of evidence, the residue item `description`,
and a `repository` that starts with `http`. The schema also requires every value under
`extensions` to be opaque (a `sha256:` hash, a number, a boolean, `null`, or
containers of those) and every key to have the shape of an identifier: a name,
not a message.

**The profile narrows the leak channel; it does not close it.** R9 does not
reach every string in the artifact. `residue.declaration`, `event.pr`,
`verification.detail`, `human_arbiter.id` and `lead_acceptance` are some of the
fields that still admit free prose, and the list is not meant to be exhaustive:
read the schema for the current surface. Note that a hashed `repository` does
not help if `event.pr` carries the URL. The schema says as much about the
extension space: an identifier-shaped key can still carry a message. Treat
`minimized` as a reduction of surface, not as a guarantee that nothing leaves.

**On a checkout you do not trust**, run disensor with the full path of an
interpreter you trust and `-I`: `/path/to/venv/bin/python -I -m disensor ...`
(on Windows, `C:\path\to\venv\Scripts\python.exe -I -m disensor ...`). The
`disensor` command that pip installs starts Python without isolation, so
`PYTHONPATH` and `PYTHONUSERBASE` decide what gets imported before disensor
runs, and a relative value points into the directory you are in; `-I` turns
that off, as it does in the Action. The full path matters on Windows: `cmd.exe`
looks for a bare `python` or `disensor` in the current directory before the
PATH. `-I` also ignores the user site, so disensor has to be installed in that
environment, not with `pip install --user`. And clone the repository yourself:
a directory that arrives with its `.git` inside brings a git configuration that
every git command obeys there, disensor's included.

## How this relates to other approaches

Most of the vocabulary people use to search this space describes the
**review**: who reviews, with how many models, in what order. disensor sits one
step later. It defines and validates the **record** the review ends with, and
enforces it on the pull request. So it shares the review side with each of
these terms and differs in what it adds.

- **Cross-model, multi-model code review.** The method requires it: the reviewer has to come from a model family other than the generator's (R4), and since residue/v0.4 the declaration states the independence the round actually had. What disensor adds is that the outcome is written down, versioned and gated, whichever models took part.
- **Maker-checker.** The same separation between who builds and who certifies, with one difference in what the checker signs: not "approved" but the list of what was not closed. The human arbiter (R0) is the last checker, and without one the artifact does not validate.
- **Second-opinion review.** A reviewer from another family is a second opinion by construction. disensor does not stop at the opinion: every finding has to reach a terminal state, and a refutation needs evidence, not a rebuttal.
- **AI reviewing AI-generated code.** The case the method was written for. Its known limit is stated above: the gate detects the empty field and the generic marker, not the false declaration, so human sampling of merged pull requests stays part of the design.
- **Model diversity, decorrelated reviewer.** The reason behind R4 is decorrelation: two models of the same lineage tend to fail in the same places. The size of that effect is not measured, and [`docs/antecedentes.md`](docs/antecedentes.md) says so; the rule is a plausible design, not a demonstrated result.

Existing tools cover the review side well: Augment Code's guide to adversarial
code review, the
[`alecnielsen/adversarial-review`](https://github.com/alecnielsen/adversarial-review)
loop between Claude and Codex, and the review features of assistants such as
GitHub Copilot. Any of them can feed a residue declaration; none of them
replaces it, because none leaves a versioned, gated record of what the review
left for a person to look at.

### Relation to Adversarial Review (arXiv 2608.18167)

Qiu, E. S. and Gill, J. (2026), *Adversarial Review: Structured Disagreement
for Grounded Agentic Code Review*,
[arXiv:2608.18167](https://arxiv.org/abs/2608.18167). The names overlap and the
concerns are close, so the difference is worth stating.

AR is an **orchestration protocol**: a main coding agent works with a reviewer
and a critic, the critic audits the review through structured disagreement
before the main agent edits, and the result is measured by pass rate and F1 on
benchmarks. The gate neither orchestrates nor runs models: disensor defines
the **artifact** any review cycle ends with, validates it, and enforces it in
CI. The optional `disensor round` does run the reviewer step, with a reviewer
installed on your machine, and never judges what it returns; the dialogue
between reviewer and critic that AR orchestrates is not something disensor
does.

AR reports a **false-consensus** failure mode, agents converging on agreement
without sufficient evidence, and addresses it inside the protocol by making the
critic ground its disagreement in evidence. disensor attacks the same problem
from the other side: the declaration lists **residue, not coverage**, a human
arbiter is mandatory (R0), and generator and reviewer must come from
**different families** (R4). Disagreement is not a step of the protocol here:
it is what stays recorded, even after the cycle has closed.

The two are complementary: an AR cycle can end in a residue declaration, and
what the critic could not settle with evidence is exactly what the declaration
carries to a human. Reading notes, with the abstract and the BibTeX entry, in
[`docs/notes/arxiv-2608.18167.md`](docs/notes/arxiv-2608.18167.md).

## What each number promises

The package and the schema are numbered separately, and they promise different
things.

**Stable within a major series of the package.** The exit codes of
`disensor round` (`0` reviewed, `1` error, `3` no round required, `4` chain
exhausted, `5` tree modified during the round, `6` could not decide whether a
round was required), and the three of them that `disensor round --check`
answers with (`0` a round is required, `3` it is not, `6` it could not be
decided); those of `disensor gate` (`0` green, `1` red, `6` could not decide);
the subcommands and flags documented in this file; the four
inputs of the Action (`github-token`, `directory`, `config`, `python-version`);
and the keys of `disensor.config.json`, which already fail closed on anything
unknown. Breaking these needs a major.

**Versioned on their own.** The declaration schema (`residue/vX.Y`, stated inside
every artifact) and the result of `disensor round` (`result_version`). Neither
follows the package numbering, and a change in them is not a package major.

**No promise.** The reviewer registry on your machine, the recipe catalogue, the
ingestion API of the evidence plane, and the text of the lines `disensor round`
prints on stderr, including the one that names the accepted gates after
`--check`: those lines are prose for a person, and the accepted gates are not
exposed in a parseable form yet. The catalogue is the one surface that
depends on third-party CLIs: the Codex recipe changed the day an account stopped
offering the model it named.

**One asymmetry worth knowing before you pin.** The gate demands that a
declaration a PR adds states the current schema version, and it rejects both
superseded and *newer* ones. The Action installs the CLI from its own checkout,
so the SHA you pin fixes which schema version your gate accepts. A schema change
therefore requires updating that pin before declarations under the new version
can merge.

## Conformance between implementations

`spec/vectors/` holds the conformance vectors, one suite per schema version: 11 artifacts for v0.2, 35 for v0.3, 43 for v0.4 and 96 for v0.5, each with its expected
verdict (valid or not, and the rule labels that must fire). Every validator
implementation has to pass them identically: the Python reference runs them in
its suite (`tests/test_vectors.py`) and the TypeScript port of the evidence
plane runs them with `npm run conformidad`. Labels are compared, not messages.
The vectors are regenerated with `python -m disensor.vectors <directory>`. The generator produces the current schema version and refuses to write over a suite that declares another one: overwriting a historical suite would erase the only negative coverage those rules have. The runner fails if a known version has no vectors declaring it, because otherwise a version can be claimed as supported without anything checking it, which is exactly how v0.2 got here. `spec/version_ordinality.json` carries the other shared vectors: the form of a schema identifier and which rules reach which declaration, both verified by both implementations. In total, conformance runs 185 vectors across four suites plus 28 shared cases.

Each vector is validated under the schema of the version it declares. The
TypeScript port implements the rules of **v0.2 to v0.5**, so the
two-independent-implementations claim covers the version the CLI emits. Handed a
version it does not implement it says so and refuses, rather than returning a
verdict without having run the rules that version added.

`plano-evidencia/` holds the ingestion Worker (Cloudflare Workers plus D1) with
the TypeScript port of the validator and the append-only integrity receipt. See
its README for verification status and deployment.

## Glossary EN-ES

The contract (schema keys and enums, CLI) has been English since v0.2. The
method paper is in Spanish, so this maps the contract you read here to the
terminology you will find there:

| Schema/CLI (EN) | Paper (ES) |
|---|---|
| residue | residuo |
| finding | hallazgo |
| gate (plan, diff, architecture) | compuerta (plan, diff, arquitectura) |
| criticality_level | nivel de criticidad |
| profile full / minimized | perfil completo / minimizado |
| actors: generator, reviewers, human_arbiter | actores: generador, revisores, árbitro humano |
| family | familia (de modelo) |
| confinement (permissions, sandbox, read_only_by_instruction, no_confinement) | confinamiento (permisos, sandbox, solo lectura por instrucción, sin confinamiento) |
| prompt_hash | consigna (hash de la consigna adversarial) |
| final_state: incorporated, debt_recorded, owner_decision, refuted_verifiable, refuted_interpretive, escalated_open | estado final: incorporado, deuda registrada, decisión del dueño, refutado verificable, refutado interpretativo, escalado abierto |
| residue classes: escalation_without_decision, principal_refutation, execution_gap | clases de residuo: escalado sin decisión, refutación del principal, gap de ejecución |
| abbreviated_path / protected_cases_touched | ruta abreviada / casos protegidos |
| fix_verification | verificación de la corrección |
| lead_acceptance | aceptación de referente |
| declared_absence / declaration | ausencia declarada / declaración |
| metrics: counts, valid, false_positives | métricas: conteos, válidos, falsos positivos |
| commitment, plan_followups, plan_origin | compromiso, seguimiento del plan, compromiso de origen |

Migrating from v0.1: rename `.residuo/` to `.residue/`, the config keys
(`nivel_criticidad` to `criticality_level`, `nivel_A_habilitado` to
`level_A_enabled`) and the artifact keys according to the glossary. The
validator recognises v0.1 artifacts and says so explicitly; the gate loudly
rejects a config with old keys instead of applying defaults in silence.

## Schema migration: residue/v0.2 to residue/v0.3

Mind the ambiguity: this section is about the version **of the schema**; the
next one is about versions **of the package**. They are two different numberings.

v0.3 renames no keys and adds none. It hardens the points where the declared
guarantee was stronger than the implemented one (three found before the round
and two that v0.3's own adversarial round added), and adds one value to an enum:

| Used to be valid | Now rejected | Why |
|---|---|---|
| `refuted_verifiable` with `evidence: {}` | The evidence object has to carry `text`, `link` or `hash` | v0.2 required the object to be present, not its content: a finding could be closed without touching the code by declaring empty evidence ([#5](https://github.com/NicolasRocchia/disensor/issues/5)) |
| `refuted_verifiable` with `verification.against: "none"` | `against` has to be `repository`, `execution` or `external_source` | Refuting without having verified anything is a contradiction, not a refutation ([#5](https://github.com/NicolasRocchia/disensor/issues/5)) |
| `minimized` profile with free text in `extensions` | Every value under `extensions` has to be opaque: `sha256:` hash, number, boolean, `null`, or containers of those | The extension space is not interpreted by the rules, so text parked there left the environment while the profile claimed nothing left ([#8](https://github.com/NicolasRocchia/disensor/issues/8)) |
| `refuted_verifiable` with evidence present but blank (`link: ""`, `text` of pure whitespace) | `text` and `link` have to carry at least one non-blank character | Presence without content reopened the [#5](https://github.com/NicolasRocchia/disensor/issues/5) hole through the weakest leg of the `anyOf`; v0.3's own adversarial round caught it |
| `minimized` profile with free text in the **keys** of `extensions` | Every key under an opaque object has the shape of an identifier (`[A-Za-z0-9._:-]`, at most 128) | An opaque value is not enough if the message travels in the name: [#8](https://github.com/NicolasRocchia/disensor/issues/8) closed the values and left the keys |

And `verification.against` now accepts **`external_source`**: literature,
third-party specifications, advisories or external documentation. In v0.2 a
verification against an external source had no truthful category available and
had to be declared as `repository`
([#7](https://github.com/NicolasRocchia/disensor/issues/7)).

**How to migrate**: set the `schema` field to `residue/v0.3` (the key stays; its value changes). If the artifact
already satisfies the invariants in the table, there is nothing else to do: no
fixture of this repository that was valid under v0.2 needed correcting. The
conformance vectors do include artifacts that violate them, on purpose, as
negative cases. The validator
recognises a v0.2 artifact and explains what v0.3 hardened instead of merely
saying the `const` failed.

**Why the identifier was raised instead of hardening v0.2 in place**: not for
compatibility, of which there was none to protect. It was because the whole
product rests on a schema identifier meaning one thing; if v0.2 meant something
different depending on when it was read, the tool would contradict itself in its
own repository.

The original v0.2 contract stays frozen, byte for byte as published, in
`spec/residue.schema.v0.2.json`: the current schema still reads v0.2, but the
document that identifier points at no longer depends on a reconstruction.

## Schema migration: residue/v0.3 to residue/v0.4

Historical declarations do not change. Each version now has its own frozen
resource and is validated under its own rules, so a v0.3 declaration keeps
validating exactly as it did: reading old records was never a permit to keep
emitting under weaker rules, and it is not a reason to rewrite them either.
What changes is what a NEW declaration has to say.

| What v0.4 adds | Why |
|---|---|
| `reviewers[].independence` (required) | R4 used to demand a different model family, full stop, so a round without a second model could not be declared at all, even truthfully. Now independence is declared and the rule checks that it matches the families declared: `cross_family` with two reviewers of the same family is rejected, and so is claiming a degraded mode while actually having another family. |
| `reviewers[].fallback_reason` | Required below `cross_family`. An enumerated code, not prose: free text becomes boilerplate on the second event, and then the chain is an excuse to always take the cheap path. |
| `reviewers[].hardening` | `verified` when the reviewer ran through an adapter that neutralises the enumerated sources the CLI loads on its own before the brief, for concrete CLI versions and conditions, each with a hostile test behind it: the instruction files of the repository under review and, for `codex`, what the machine adds (its global `AGENTS.md`, skills, plugins, apps, hooks, memories, agent roles and the inherited environment) through an isolated `CODEX_HOME` ([#108](https://github.com/NicolasRocchia/disensor/issues/108)), and only on the platforms and CLI versions that test ran on (today codex-cli 0.153.4 and 0.162.1 on Windows): the runner records the CLI version of each attempt, and any other combination is declared `unverified`, with its item. It does not cover managed configuration nor a same-user write between the check and the run. It is derived, not chosen. |
| Residue classes `reviewer_correlation` and `reviewer_hardening_gap` | One per degraded reviewer, naming it. Correlation is what the reviewer could not see; hardening is what the reviewed material could tell it. Different risks, different items. |

**How to migrate**: nothing, for what is already written. For what you write
from now on, `disensor new` emits v0.4 and prefills these fields from the round;
`disensor validate` will tell you exactly what is missing if you write one by
hand. Level A does not admit independence below `cross_family`: declarable is
not the same as admissible at the level the protocol reserves for what cannot
be undone.

**One rollout detail**: a 0.9 CLI emits v0.4, and a gate still pinned to an
older release does not know that version. `disensor init --upgrade` moves the
pin, or says so before you generate a declaration your own CI would reject.

## Schema migration: residue/v0.4 to residue/v0.5

Historical declarations do not change: a v0.4 declaration keeps validating
under its own rules, and a v0.4 plan leaves no commitments. What changes is
what a NEW declaration has to say.

| What v0.5 adds | Why |
|---|---|
| A plan's `incorporated` finding is a commitment (R14) | A plan cannot verify a fix that has not been written, so `diff_gate` and `specific_test` fail there, and in the full profile the finding needs a `description`: without text there is nothing for the diff round to answer. |
| `fix_verification.type: closed_in_plan` | The fix closed within the plan itself, with a `reference` that says where. Only in a plan, and only on an `incorporated` finding. |
| `plan_followups`, `plan_origin` and `gap_reason: commitment_unanswered` | The diff declaration of the same pull request says what became of each commitment: confirmed, carried into a finding, or unanswered with its cause. G10 checks it against the plans of the pull request. Reviewing the plan stays optional: a pull request that declares no plan has no rows to write. |
| `gap_reason: unobservable_before_release` and `reviewer_confinement` | Two causes that used to fall into `other`: what only the published release can show, and a reviewer confinement that held and kept something from running. |
| An `other` execution gap says which one it is (R15) | A description of at least 10 characters besides whitespace in the full profile, and its `description_hash` in the minimized one, which admits no text. Promised in message 2026Sep/0002 of public-agent-conformance@w3.org. |
| `created_at` and `lead_acceptance.date` are RFC 3339 date-times with their zone (R16) | The schema always said `format: date-time`, which in JSON Schema 2020-12 is an annotation nothing checked: `"ayer"` validated and the report had to guess the date. The check is arithmetic over the digits, the same in both implementations and with no optional package behind it; a leap second and year 0000 are refused: no date type holds the first and the one of Python does not hold the second. R16 entered v0.5 in 0.19.0, after 0.18.0 had started emitting it, so it is the one rule that reaches declarations already written: a v0.5 declaration whose date was edited by hand into something else stops validating. `disensor new` has always written the field itself, and v0.2 to v0.4 are not reached. |

**How to migrate**: nothing, for what is already written. `disensor new` emits
v0.5, and `new --round` preloads the follow-up of the plans from the round.

**One rollout detail**: a CLI that emits v0.5 needs a gate that knows it, and
the round result moves to `round-result/v7`, which an older disensor does not
read. A v4 to v6 result is still read, and the commitments it could not carry
are preloaded as `not_delivered`. `disensor init --upgrade` moves the pin of
the gate.

## Migrating from v0.3 to v0.4 (package versions)

The artifact schema does not change and already-versioned declarations remain
valid: what changes is which PRs the gate approves. Updating without reading
this leaves CI red with messages that do explain the cause, but it is worth
knowing beforehand.

**What starts failing and why:**

| Used to pass | Now fails | What to do |
|---|---|---|
| Checkout without `fetch-depth: 0` (the gate warned and approved anyway) | The gate cannot resolve the PR range and **fails closed** | Add `fetch-depth: 0` to the checkout. A control that cannot decide does not approve. |
| A `diff` gate declaration without `base_commit` | Rejected | Fill it in. A diff review identifies the pair (reviewed base, reviewed head), not a loose head. |
| An artifact with any file name | Rejected | The file is called `<event_id>.json` and the `event_id` has to be a canonical UUID. `disensor new` already generates them that way. |
| A config with unknown keys or of the wrong type | Rejected | The configuration is validated against a closed schema. `level_A_enabled: "false"` in quotes no longer enables Level A by being a non-empty string. |
| A declaration from an earlier PR was enough to approve the current one | Rejected | Each PR declares its own. The gate only evaluates what the PR adds. |
| Declaring `plan` to approve a code change | Rejected | The scope policy says which gate each path accepts, and by default everything requires `diff`. |
| Reviewing a commit and then continuing to add code | Rejected | The declaration has to cover every path in the state it will be merged in. |

**What fixes itself, with nothing to do:** the gate stopped working from the
second PR onwards, because it also evaluated artifacts from earlier PRs and
their reviewed commit fell outside the new range. If you were living with that,
it goes away.

**Before updating**, if the repository already has `.residue/` with history, it
is worth running `disensor gate --no-comment` locally on an open PR to see what
it says.

## Status

v0.19.0, on **residue/v0.5**. What each version changed is in
[CHANGELOG.md](https://github.com/NicolasRocchia/disensor/blob/main/CHANGELOG.md),
newest first.

The schema may change; each version from residue/v0.2 onwards is frozen under
its own identifier, and a declaration keeps being validated under the rules
that judged it when it was emitted. The one exception is R16, which entered
residue/v0.5 after its first release (see the migration to v0.5). The
Spanish-keyed residuo/v0.1 is
recognised and refused with migration instructions, not validated. No version
is committed to as the point where the schema stabilises: when there is a
contract ratified as stable, it will be said here. Open decision: the
definitive licence (MIT today; Apache-2.0 under consideration for its patent
grant).

## Licence

MIT.
