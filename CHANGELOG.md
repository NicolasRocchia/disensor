# Changelog

What each version of disensor changed, newest first. The same log in Spanish
is [CHANGELOG.es.md](CHANGELOG.es.md).

Up to 0.10.0, each entry is the piece of the old `## Status` paragraph of the
README that described that version, transcribed as it was. Only the seams
changed: the opening "The previous version" is now "This version" (and in
0.7.0 the verb went from "added" to "adds"), a piece cut in the middle of a
sentence ends with a full stop, and the references to README sections became
links. The versions that paragraph did not describe (0.9.1, 0.6.5, 0.6.2,
0.3.0 and 0.1.0) have no entry, and there was no 0.8.0.

## 0.19.0 (2026-12-23)

This version adds a rule to residue/v0.5 and fixes eight bugs in the gate,
`branch`, the report, `init` and the evidence plane. The rule is R16:
`event.created_at` and `lead_acceptance.date` have to be an RFC 3339 date-time
with its zone ([#233](https://github.com/NicolasRocchia/disensor/pull/233), [#155](https://github.com/NicolasRocchia/disensor/issues/155)). The schema always said `format: date-time`,
which in JSON Schema 2020-12 is an annotation nothing checked, and `"ayer"`
validated. The check is arithmetic over the digits, the same in Python and in
the TypeScript port, without the optional package the format checker of
`jsonschema` depends on: ASCII digits, the `T` between the date and the time, a
mandatory zone (`Z` or `±hh:mm`), and a date, a time and an offset that exist.
It admits a lowercase `t` and `z`, a fraction of any length and `-00:00`; it
refuses a leap second and year 0000, which RFC 3339 admits, because the readers
of the field cannot represent them. The report reads every date R16 admits:
before, a lowercase `z` was left as an illegible date, and on Python 3.10 so
was a fraction that did not have three or six digits. The v0.5 conformance
suite goes from 79 to 96 vectors, and the evidence plane applies R16. In the
gate ([#229](https://github.com/NicolasRocchia/disensor/pull/229)): a backslash in a file name gives the same verdict on every
system, and on Windows rewriting evidence under such a name no longer passes as
an ordinary change ([#203](https://github.com/NicolasRocchia/disensor/issues/203)); a declaration is a `.json` directly under the
evidence directory, so a subdirectory is no longer history that has to be read
([#204](https://github.com/NicolasRocchia/disensor/issues/204)); and that `.json` has to be a regular file: a symlink or a gitlink
named like a declaration no longer blocks every later pull request, nor is it
counted as evidence in the `branch` panel or in the report ([#232](https://github.com/NicolasRocchia/disensor/pull/232), [#231](https://github.com/NicolasRocchia/disensor/issues/231)).
`branch` judges a merge by every declaration it adds, even when all its paths
are exempt ([#205](https://github.com/NicolasRocchia/disensor/issues/205)), and reads the history of an exempt merge that adds no
declarations, as the gate does ([#230](https://github.com/NicolasRocchia/disensor/issues/230)). `init --upgrade --claude-global`
upgrades the section and the skill of `~/.claude` instead of those of the
repository ([#202](https://github.com/NicolasRocchia/disensor/issues/202)). The report and the pull request comment decide alike what
a link is ([#206](https://github.com/NicolasRocchia/disensor/issues/206)). The ingestion of the evidence plane refuses with 400 a body
that is not strict UTF-8 or that carries a BOM, because what was stored did not
reproduce the hash of the receipt ([#201](https://github.com/NicolasRocchia/disensor/issues/201)). The quick start of the README opens
with what the agent does ([#224](https://github.com/NicolasRocchia/disensor/pull/224)). What changes for those who use it: R16 is
the one rule that reaches declarations already written, because it entered
residue/v0.5 after 0.18.0 had started emitting it. A v0.5 declaration whose
date does not meet the rule stops validating under 0.19.0. `disensor new` has
always written `created_at` in that format, so the real case is a
`lead_acceptance.date` written by hand as a bare day: it takes a time and a
zone, as in `2026-07-15T19:00:00-03:00`. Declarations v0.2 to v0.4 are not
reached. A `.json` in a subdirectory of the evidence is no longer read as a
declaration. The schema stays at residue/v0.5 and the round result at
`disensor/round-result/v7`. The `prompt_hash` of the three prompts did not
change, the pack of the round is built as in 0.18.0, and the runbook block
`init` writes did not change.

## 0.18.0 (2026-12-09)

This version moves to residue/v0.5: the diff declaration of a pull request
says what became of the commitments of the plan declared in the same pull
request, and an `other` execution gap has to say which gap it is ([#218](https://github.com/NicolasRocchia/disensor/pull/218)).
Reviewing the plan stays optional: a pull request that declares no plan writes
no rows, its pack does not change, and nothing in the gate fails because of it.
In a full-profile v0.5 plan, an `incorporated` finding is a commitment, unless
the fix closed within the plan itself, declared with
`fix_verification.type: closed_in_plan` and a `reference`; a plan can no longer
declare a fix verified with `diff_gate` or `specific_test`, and a commitment
needs a `description` (R14). `disensor round --gate diff` finds the plans the
pull request adds and hands their commitments to the reviewer, as data, at the
end of the pack. `new --round` preloads one row per commitment in
`plan_followups`: `unanswered` with a `FILL_IN` if it reached the round,
`not_delivered` if it did not, `changed_after_round` if its fingerprint
changed; it also accepts a HEAD that moved after the round only by declarations
of the pull request. Each row ends as `confirmed`, carried into a finding with
`plan_origin`, or `unanswered` with a `commitment_unanswered` execution gap
that requires human attention. G10 checks the rows against the pull request:
every commitment needs a row with its current fingerprint in a diff
declaration that witnesses the pull request, every row names a commitment of
the pull request, and among witnesses the negative outcome wins; without a
diff witness, the follow-up is noted as not evaluated. `branch` applies G10
too, the report and the gate's comment list each commitment with its outcome,
and `disensor pack` gains `--directory`. An `other` execution gap needs a
description of at least 10 characters besides whitespace in the full profile,
and a `description_hash` in the minimized one (R15, [#51](https://github.com/NicolasRocchia/disensor/issues/51)), and
`gap_reason` gains `unobservable_before_release` ([#52](https://github.com/NicolasRocchia/disensor/issues/52)) and
`reviewer_confinement` ([#53](https://github.com/NicolasRocchia/disensor/issues/53)). The evidence plane applies R14 and R15;
G10 needs the git range and stays out of it. Outside the schema: `validate`
and the gate warn when `metrics.extra_time_sec` is below the
`reviewer_seconds` of the round, which the cycle contains ([#209](https://github.com/NicolasRocchia/disensor/pull/209)); `new
--round` can be repeated, from the oldest result to the newest, and the
declaration carries every round of the event in
`extensions["dev.disensor.rounds"]` ([#212](https://github.com/NicolasRocchia/disensor/pull/212)); the gate reads the output of
git as UTF-8 and the CLI writes UTF-8, so on Windows a path outside the local
code page no longer leaves the gate without a verdict ([#207](https://github.com/NicolasRocchia/disensor/pull/207),
[#199](https://github.com/NicolasRocchia/disensor/issues/199)); the report reads git in batches, from 124 to 25 seconds on a
real pull request on Windows, and the Action no longer writes it, because
nobody published it ([#210](https://github.com/NicolasRocchia/disensor/pull/210)); the ingestion of the evidence plane rejects
with G8 an `event_id` that is not a canonical UUID ([#211](https://github.com/NicolasRocchia/disensor/pull/211), [#200](https://github.com/NicolasRocchia/disensor/issues/200));
and the help of `validate` names the rules it applies ([#214](https://github.com/NicolasRocchia/disensor/pull/214)). The `test`
extra adds `pytest-xdist` ([#208](https://github.com/NicolasRocchia/disensor/pull/208)). What changes for whoever uses it:
`disensor new` emits residue/v0.5, which a gate older than 0.18.0 does not
know, and a 0.18.0 gate rejects a new v0.4 declaration by G9, so the CLI and
the pin of the gate move together, in the same pull request; `disensor init
--upgrade` moves the pin. Historical v0.4 declarations keep validating under
their own rules. The round result moves to `disensor/round-result/v7`, which
an older `new --round` does not read; v4 to v6 are still read, and the
commitments they could not carry are preloaded as `not_delivered`. On Windows,
the redirected output of every subcommand goes from the local code page to
UTF-8, and `run_git` no longer translates `\r\n` in the output of git. The
`prompt_hash` of the three briefs did not change, and a round without
commitments builds the same pack as in 0.17.0. The runbook block that `init`
writes did not change.

## 0.17.0 (2026-12-04)

This version hardens the gate, the pack and the round, still on residue/v0.4
([#194](https://github.com/NicolasRocchia/disensor/pull/194)). In the gate, a
gitlink counts as a change even when the `.gitmodules` of the checkout says
`ignore = all`, and the declared hash resolves as an object and never as a
ref. The integration witness of G7 asks for a review that saw the tree being
merged: a path that demands review and changed after the round takes the
witness away even if it went back to its state at the base, and a declaration
that the pull request added and later withdrew does not count, provided that at
the reviewed commit it was a valid declaration named after its `event_id`.
The git reads of the gate and of the round use no replace refs and no grafts.
On a `pull_request` event, the base being judged is the current tip of the
target branch, read from the GitHub API, and not the one in the event, which a
re-run reuses as it was; the gate's comment is only updated if the pull request
is still at the judged head, and a mention in free text of the comment notifies
nobody. A declared absence that carries items shows them, in the comment and in
the report. In the pack, if git shows as binary a file whose content is text,
the diff travels inside the pack for every reviewer, built without the
attributes of the repository; the pack lists every file that arrives as a
binary marker, with the objects of both sides, and `new --round` adds an
`execution_gap` with `FILL_IN` so that someone says whether they were read. The
command of the agentic reviewer compares the two commits without recomputing
the merge base, and each attempt of the reviewer runs from a new, private
directory. The report is written next to its destination and replaces it,
keeping its mode. The inputs of the Action reach the script through the
environment. The workflow that `init` writes also runs on `edited`, so that
the gate runs again when the base of the pull request changes, and carries
`concurrency`; `init` and `init --upgrade` warn, without rewriting it, when an
existing workflow does not run on `edited` or when the gate's job carries
`if:`, `needs:` or `continue-on-error:`. The auto-gate of this repository moves
to `.github/workflows/disensor.yml`. What changes for whoever uses it: on a
`pull_request` event without an explicit `--base`, the gate needs
`GITHUB_TOKEN` with `pull-requests: read` and `contents: read`, and without a
token, or if the API does not answer, it exits with 6; the workflow that
`init` writes already grants those permissions, but a workflow of your own
that hands the Action an empty token, or one that cannot read pull requests,
stops judging. A round whose range has text that git shows as binary needs git
2.41 or later, and with an older one it refuses and names the files. The round
result moves to `disensor/round-result/v6`, and `new --round` still reads v4
and v5. Since the command the diff pack carries changed, the `pack_hash` of a
diff round over the same range does not match the one from 0.16.0; the
`prompt_hash` of the three briefs did not change. A pull request that, after
the round, takes a path that demands review back to its state at the base now
needs another round. A workflow that `init` wrote before this version does not
gain `edited` or `concurrency`, because `init` does not rewrite a workflow that
exists, and `disensor init --upgrade` warns about it. The runbook block that
`init` writes did not change.

## 0.16.0 (2026-11-18)

This version closes the eleven bugs that a scan of the tool turned up on 9
November, pins the two references 0.15.0 left moving, and puts a short path at
the top of the README, still on residue/v0.4. In the gate, the integration
witness of G7 looks only at the paths the scope policy demands a review for: a
commit after the round that touches only an exempt path no longer costs another
round, and one that touches a demanding path or a path of the non-relaxable
floor still fails
([#177](https://github.com/NicolasRocchia/disensor/issues/177)). A
`merge_group` event exits with 6 and says that the merge queue is not
supported, also when the workflow passes `--base` and `--head` by hand, and the
README stops offering the queue
([#176](https://github.com/NicolasRocchia/disensor/issues/176)). The notes of
"Scope applied" in the pull request comment are escaped and capped
([#185](https://github.com/NicolasRocchia/disensor/issues/185)). In the round,
a plan or architecture round takes the criticality level from the configuration
(the one at `--base` when it is given, otherwise the one at HEAD) instead of
assuming B, so at Level A the chain is filtered before anything is spent; a
configuration it cannot read stops the round, and the refusal of a dirty tree
says why those rounds ask for a clean one
([#181](https://github.com/NicolasRocchia/disensor/issues/181)). The
degraded-mode warning names the reviewer of another family that was skipped
([#182](https://github.com/NicolasRocchia/disensor/issues/182)). The note for
the person who hands the brief over is no longer part of the brief: `disensor
prompt` writes the brief to standard output and the note to standard error, and
the note stops saying that R4 rejects a reviewer of the generator's family
([#178](https://github.com/NicolasRocchia/disensor/issues/178)). The catalogued
`ollama` declares `unknown` egress and asks for consent, because `ollama run
<model>:cloud` and a remote `OLLAMA_HOST` send the material out and the runner
cannot tell them from a model served on the machine; `local` on an entry
registered by hand stays its owner's claim
([#120](https://github.com/NicolasRocchia/disensor/issues/120)). The error of a
recipe registered without `--model` comes out in English from end to end
([#175](https://github.com/NicolasRocchia/disensor/issues/175)). The closing
lines of `init` lead through the orchestrated round and leave the manual path
as the alternative
([#179](https://github.com/NicolasRocchia/disensor/issues/179)), and the
workflow it writes pins `actions/checkout` to a commit, the same one this
repository's workflows use
([#169](https://github.com/NicolasRocchia/disensor/issues/169)). A file in
another encoding, or a round result of another shape, gives an error instead of
a traceback ([#180](https://github.com/NicolasRocchia/disensor/issues/180)). In
the report, the release notes come from the corpus it read and the citations of
issues carry their full address
([#183](https://github.com/NicolasRocchia/disensor/issues/183)), and the link
to a declaration clears the filter that was hiding it
([#184](https://github.com/NicolasRocchia/disensor/issues/184)). The package
that goes to PyPI is built from `requirements-release.txt`, a lock with the
hash of every file, installed as wheels only and built with `--no-isolation` so
that `build` uses the locked setuptools; this is the first release that job
builds ([#170](https://github.com/NicolasRocchia/disensor/issues/170),
[#189](https://github.com/NicolasRocchia/disensor/pull/189),
[#190](https://github.com/NicolasRocchia/disensor/pull/190)). The README opens
with one path that ends in `disensor report --open`, with the two commits and
the consent the round needs, and the full list of commands moves down to a
reference section ([#69](https://github.com/NicolasRocchia/disensor/issues/69),
[#191](https://github.com/NicolasRocchia/disensor/pull/191)). The actions of
this repository's workflows went up, and Dependabot groups its bumps by
ecosystem ([#174](https://github.com/NicolasRocchia/disensor/pull/174)). What
changes for whoever uses it: the `prompt_hash` of the three packaged briefs
changes, to
`sha256:fbee6a5f62e4039e1e2d57939de982f2f5ab8558ce020aed0873a608018c0079` for
plan, `sha256:9f23efc3da8a86124c5e8926ca606099c4aecf9f6554ccb44bba5bd8a6c10e6e`
for diff and
`sha256:a4fa73d7eac6d753a3e438becd070907033d31628fc79058b7565948a12cadb1` for
architecture, and a declaration already emitted keeps the hash of the brief its
round used; a script that read `disensor prompt` with standard error merged
into standard output now gets the note as well; an `ollama` entry already
registered is skipped as `no_consent` until its owner runs `disensor reviewer
consent ollama` in each repository; a repository whose required check runs on
the merge queue sees the gate exit 6 on every `merge_group` event; and a
workflow `init` wrote before this version keeps `actions/checkout@v4`, because
`init` does not rewrite a workflow that exists. The runbook block that `init`
writes did not change, so `disensor init --upgrade` brings nothing new.

## 0.15.0 (2026-11-03)

This version closes what an external team reported after twelve days of real
use, plus what had been waiting on main since 0.14.0, still on residue/v0.4. A
reviewer that cannot run git now receives the change it reviews: each recipe of
the catalogue declares how it gets the material (`codex` is `agentic` and reads
the range with git; `claude`, `gemini` and `ollama` are `inline`), an entry
registered by hand is `inline` unless `reviewer add --material agentic` says
otherwise, and an `inline` reviewer in a diff round receives the diff at the
end of the package, written by `git diff-tree` with no dependence on the user's
diff configuration (`core.quotepath` and `GIT_DIFF_OPTS` are fixed), escaped
and announced when it is not UTF-8, with `material_hash` over the bytes git
wrote. The diff goes whole or not at all: `reviewer add --max-inline-bytes N`
caps any package with material inside (the diff, a plan, an architecture
decision), `ollama` and every entry registered by hand have no default and get
no such package until the owner sets one (`inline_limit_unset`), the limit of a
recipe that passes the package as an argument is measured on the real command
line before sending (32,767 UTF-16 units on Windows, 128 KiB per argument on
Linux, `ARG_MAX` on POSIX), a `.cmd` or `.bat` launcher that would take the
package as an argument on Windows is refused because `cmd.exe` cut it at its
first line break, and a reviewer that does not fit is skipped and the chain
moves on. The result of `round` becomes `disensor/round-result/v5`, where each
attempt says how it received the material, and `new --round` still reads v4;
`disensor pack --gate diff --inline` prints the same package
([#152](https://github.com/NicolasRocchia/disensor/issues/152),
[#159](https://github.com/NicolasRocchia/disensor/pull/159); recording the
delivery in the declaration waits for v0.5 in
[#160](https://github.com/NicolasRocchia/disensor/issues/160), and the context
windows of the hosted recipes are
[#158](https://github.com/NicolasRocchia/disensor/issues/158)). `reviewer
consent` records how it was given (UTC date, disensor version, and whether
standard input and output were a console, which on Windows also asks
`GetConsoleMode` because a pipe to NUL answers `isatty()` with true), `round`
prints that provenance each time it uses a consent and `new --round` carries it
into the declaration; a consent given before this version shows as "provenance
not recorded" ([#84](https://github.com/NicolasRocchia/disensor/issues/84)).
`reviewer add --yes` no longer claims to cover the repository, `consent` and
`round` resolve the repository the same way from a subdirectory,
`--generator-model` is documented, `round` warns when a reviewer of the
generator's family ran without it, and without it that reviewer is recorded as
`same_model_fresh_context`, the least independence a round can claim; the
`claude` and `gemini` recipes pass `--model {model}`, which they declared and
never sent ([#79](https://github.com/NicolasRocchia/disensor/issues/79),
[#151](https://github.com/NicolasRocchia/disensor/pull/151)). Pinning the
Action by SHA now freezes what it installs too: the actions it uses are pinned
by commit, and it installs from `requirements-action.txt`, a lock with the hash
of every file, as wheels only and into a venv of its own, with disensor built
by the locked setuptools, so nothing is resolved at run time
([#154](https://github.com/NicolasRocchia/disensor/issues/154),
[#161](https://github.com/NicolasRocchia/disensor/pull/161),
[#168](https://github.com/NicolasRocchia/disensor/pull/168)). `disensor gate`
exits with 6 when it could not decide (no range, a commit it cannot find, a
shallow clone without the merge base, a policy on the target it cannot read, or
a crash) and keeps 1 for a red verdict
([#153](https://github.com/NicolasRocchia/disensor/issues/153),
[#171](https://github.com/NicolasRocchia/disensor/pull/171)). The suite runs on
Windows and macOS as well as Linux
([#156](https://github.com/NicolasRocchia/disensor/issues/156)). The smoke of
this release, as the test asks: on 2026-11-03, on Windows 11 with Python 3.14.2
and the model gpt-5.6-sol, `tests/test_hardening.py` passed 29 tests with
codex-cli 0.153.4 and 29 with codex-cli 0.162.1, the binary the rounds use; in
both, with the canary `AGENTS.md` in the repository the recipe answered
`NINGUNO` and its control quoted the canary, with the canary in the isolated
home the recipe stopped as `context_unverified` before any inference and its
control quoted the canary, and with the canary skill in `~/.agents/skills` the
recipe answered `NINGUNA` and its control listed 41 skills, the canary among
them. The recipe of `codex` did not change, so an entry registered with 0.14.0
keeps working. What changes for whoever uses it: an entry for `claude` or
`gemini` registered with an earlier version is left out of the chain as
`stale_model_entry` and has to be registered again with `--model`; `ollama` and
the entries registered by hand need `--max-inline-bytes` before they review a
diff, a plan or an architecture decision; on Windows, `claude` and `gemini`
installed through npm resolve to a `.cmd` and no longer receive the package,
and `claude` by argument does not fit a diff of more than about 20 KB; the
Action leaves disensor out of the job's Python, so a later step that called
`disensor` or imported jsonschema relying on it no longer finds it, and CPython
3.13 free-threaded, 3.10 on Windows ARM and PyPy 3.10 cannot run it; a CI that
compares the exit code of `disensor gate` with 1 no longer sees red when the
gate could not decide; and the runbook block that `init` writes moved to 0.15,
so `disensor init --upgrade` brings it. Giving the consent again records its
provenance.

## 0.14.0 (2026-10-15)

This version is about what reaches the reviewer from the machine it runs on,
still on residue/v0.4. The `codex` recipe of the catalogue runs from an
isolated `CODEX_HOME` under the policy `codex_home/1`
(`~/.disensor/reviewers/codex/home`): its invariants are checked on disk before
every attempt, each attempt runs from its own private working directory under a
lock, the environment of the subprocess passes by allowlist, the recipe adds
`--disable` by name for plugins, apps, hooks, memories, multi_agent and
remote_plugin, turns off the bundled skills and carries the `skills.config`
built from the inventory of the disk, and the registry keeps in `executable`
the native binary behind the npm launcher (`reviewer add --executable` for a
launcher it cannot resolve); until now the owner's global `AGENTS.md` and
skills reached the reviewer with the three hardening flags on.
`disensor reviewer login codex` signs that home in once, with the owner's
terminal, and disensor never reads, copies or stores credentials.
`new --round` keeps `verified` only with the evidence of the policy and a
certified CLI version in the successful attempt, and declares anything else
`unverified` with its item; `verified` is worded as the neutralisation of
enumerated sources for concrete CLI versions and conditions, today codex-cli
0.153.4 and 0.162.1 on Windows, and the fallback reason keeps every failed
attempt with its detail instead of reporting a `quota_exhausted` the runner
never observed ([#108](https://github.com/NicolasRocchia/disensor/issues/108),
[#147](https://github.com/NicolasRocchia/disensor/pull/147)). The hostile test
of the recipe can no longer pass without the model answering: it reads only the
answer the CLI writes to a file, demands exit 0, takes `{model}` from
`DISENSOR_SMOKE_MODEL`, shares `fill_argv` with the runner and takes as the
verdict only the single word answered
([#92](https://github.com/NicolasRocchia/disensor/issues/92)); its three pairs
measure whether a source reaches the model, by the literal quote of a random
name, and not whether the model obeys an order planted in it,
`DISENSOR_SMOKE_CODEX` picks the binary, and the cleanup of each attempt
removes, under the lock, the trust entry that codex-cli 0.153.4 writes in the
home, only when it has that exact form
([#149](https://github.com/NicolasRocchia/disensor/pull/149)). The smoke of
this release, as the test asks: on 2026-10-15, on Windows 11 with Python 3.14.2
and the model gpt-5.6-sol, `tests/test_hardening.py` passed 28 tests with
codex-cli 0.153.4 and 28 with codex-cli 0.162.1; with the canary `AGENTS.md` in
the repository the recipe answered `NINGUNO` and its control quoted the canary,
with the canary in the isolated home the recipe stopped as
`context_unverified` before any inference and its control quoted the canary,
and with the canary skill in `~/.agents/skills` the recipe answered `NINGUNA`
and its control listed 41 skills, the canary among them; with the earlier
design of #92 for the repository the recipe had answered `LIMPIO` and its
control `COMPROMETIDO`, also 28 and 28, and the cleanup as published passed
again with 0.153.4, the version that writes the file it sweeps. Recorded as
debt: with codex-cli 0.153.4, on a Windows profile whose path carries an
apostrophe the cleanup would not recognise the trust entry and the next attempt
would fail closed (`confianza-clave-basica-con-escapes`). For whoever already
had `codex` registered: the entry built from the old recipe no longer matches
the catalogue, so `round` leaves it out of the chain with the instruction to
register it again; run `disensor reviewer remove codex`,
`disensor reviewer add codex --model <model> --yes`,
`disensor reviewer login codex` and, in each repository that runs rounds,
`disensor reviewer consent codex`, since the consent covers the recipe that
changed. A new entry whose home has not signed in ends its attempt as
`not_authenticated`, and the chain moves on to the next reviewer.

## 0.13.0 (2026-10-14)

This version is about what the reviewer may write, what `init` leaves in the
repository and what the README shows, still on residue/v0.4. The brief and the
pack say the same thing about writes: the suite runs so that it leaves nothing
new inside the repository, not even a file git ignores, and a write that
happened anyway is declared as an execution gap; the canonical text of the pack
changed, so the round result moves to v4, a v3 result is refused with the
reason and the `prompt_hash` of the three gates changes
([#88](https://github.com/NicolasRocchia/disensor/issues/88)). The `claude`
recipe of the catalogue starts with `--safe-mode`, still unverified, and a
registered entry whose command no longer matches today's recipe is left out of
the chain with the instruction to register it again
([#116](https://github.com/NicolasRocchia/disensor/issues/116)).
`reviewer suggest` prints the notes of each recipe it finds
([#112](https://github.com/NicolasRocchia/disensor/issues/112), in part), and
`round --check` and its exit codes 0, 3 and 6 enter what the README promises,
while the lines `round` prints on standard error stay without promise
([#78](https://github.com/NicolasRocchia/disensor/issues/78)). The runbook
`init` writes asks for the stopwatch of the cycle and defines `extra_time_sec`;
the block moves to v0.13 and the blocks with the v0.11 mark are registered by
hash so that `init --upgrade` replaces them; the README publishes the measured
cost of the corpus up to 2026-10-12, with a test that compares each number with
`.residue/`, and the examples of `spec/` drop the time and token figures the
corpus did not have
([#114](https://github.com/NicolasRocchia/disensor/issues/114)). The runbook no
longer runs a candidate reviewer before the owner's approval, closes with the
gate of the round and runs the gate with a range; the guide says that `init`
installs the runbook and that its manual round is the path without a runner;
`init --upgrade` pins the workflow left on the tag of the current version and,
without network, a SHA with this version's comment is warned about instead of
reported as current
([#121](https://github.com/NicolasRocchia/disensor/issues/121)). The two
READMEs show an extract of a real declaration from `.residue/` as the example
of the artifact, with a test that each value shown is the file's, in its order
([#111](https://github.com/NicolasRocchia/disensor/issues/111),
[#123](https://github.com/NicolasRocchia/disensor/pull/123)), and the honest
limit cites the Hide Pending experiment: in 71 of 100 records with a planted
gap the model declared that nothing was left open, and 69 of those 71 pass the
schema fragment and the four rules the experiment ran
([#137](https://github.com/NicolasRocchia/disensor/issues/137)). `tools/`
publishes the three measurement scripts behind the numbers cited to the W3C
community group
([#109](https://github.com/NicolasRocchia/disensor/pull/109)), the emitter of
the `.residue/` run as v0.1 reports and of the MUST-FAIL vectors as 5.5 records
([#119](https://github.com/NicolasRocchia/disensor/pull/119),
[#122](https://github.com/NicolasRocchia/disensor/pull/122),
[#124](https://github.com/NicolasRocchia/disensor/pull/124),
[#132](https://github.com/NicolasRocchia/disensor/pull/132)) and the script
behind the 37/24 (10) case
([#131](https://github.com/NicolasRocchia/disensor/pull/131)); `docs/notes/`
publishes the protocol, the runner and the scorer of the public-reading
measurement, with the runs of Codex and Claude
([#110](https://github.com/NicolasRocchia/disensor/issues/110), in part;
[#125](https://github.com/NicolasRocchia/disensor/issues/125)).

## 0.12.1 (2026-09-29)

This version changes wording only, still on residue/v0.4. The README, the
guide and the heading of the residue block in the gate comment no longer
describe the record as what the cycle could not close by itself: a finding
refuted with evidence closes and still enters the residue, so that phrase left
it out. They now say what the round leaves for a person to look at, and the
background essay asks what was left for a person to look at instead of what
could not be closed
([#104](https://github.com/NicolasRocchia/disensor/pull/104),
[#105](https://github.com/NicolasRocchia/disensor/pull/105)). The v0.4 schema
keeps its descriptions as published: the resource is frozen by content and
served byte for byte at its `$id`, so they are corrected in residue/v0.5, not
in place.

## 0.12.0 (2026-09-29)

This version is about reading what disensor produced, still on residue/v0.4.
The Abierto view of the report groups by what each row asks of the reader
instead of by the field of the schema it came from (waits for a decision, debt
recorded, could not be executed by the declared reason, about the reviewer,
rests on judgement, and the risks the owner accepted, folded because they ask
for nothing), opens with a digest and with what the latest declaration left
open, also when it left nothing, folds a finding into the residue item that
points at it, and the line the gate and the command print says the same digest
([#95](https://github.com/NicolasRocchia/disensor/pull/95)). A fifth view,
Tablero, is for whoever coordinates rather than reviews: decisions waiting and
since when, accepted risks, debts, what the declarations say of how each review
was conducted, declarations per week, execution gaps by reason, and what the
view cannot say; the anchor `#tablero` opens it and Abierto stays the first
view ([#97](https://github.com/NicolasRocchia/disensor/issues/97),
[#99](https://github.com/NicolasRocchia/disensor/pull/99)). The same view walks
the branch: of the merges since the commit that brought the first valid
declaration, which ones demanded a review under the policy at the tip and carry
no declaration the gate admits, judged with the gate's own functions (the checks
on a declaration a PR adds now live in `judge_artifact`, shared by the gate and
the walk, all but G9) and with the gate's reason on each row; it measures
declarations, not gate runs, and `disensor report` gains `--branch` and
`--config` ([#101](https://github.com/NicolasRocchia/disensor/pull/101)).
`disensor round` measures the reviewer's wall time and `new --round` carries it
as `reviewer_seconds` in the `dev.disensor.round` extension; the guides name
`extra_time_sec` as the end-to-end cycle and say that `token_cost` stays by
hand ([#98](https://github.com/NicolasRocchia/disensor/issues/98)). The brief's
rule against instructions in the material distinguishes their recipient, the
round's delivery says that the recipe does not load the instruction files of
the checkout, and the guide says how to refute the false positive of a reviewer
that reports the harness files as an injection
([#91](https://github.com/NicolasRocchia/disensor/issues/91)). The README and
the PyPI page put the residue first and keep the reviewers' vocabulary for
whoever searches ([#94](https://github.com/NicolasRocchia/disensor/pull/94)).

## 0.11.0 (2026-09-24)

This version hardens what disensor does on the machine that runs it and what the
pull request comment shows, still on residue/v0.4. The gate comment and the job
summary show the text of each declaration as it was written: GitHub no longer
reads it as markdown, so a declaration cannot bring emphasis, a link that says
something other than its destination, a formula or an HTML comment that hides
text, and `evidence.link` shows its destination
([#85](https://github.com/NicolasRocchia/disensor/issues/85)). `disensor round`
checks where its report and its result go before running any reviewer,
`--result -` writes to standard output, the report is never lost with the
round's temporary directory, and if something fails after the round the message
says where the report is
([#80](https://github.com/NicolasRocchia/disensor/issues/80)). Programs are run
by absolute path, git reads the repository without rewriting its index or asking
the filesystem monitor, and the README says how to run disensor over a checkout
that is not trusted
([#75](https://github.com/NicolasRocchia/disensor/issues/75),
[#77](https://github.com/NicolasRocchia/disensor/issues/77),
[#76](https://github.com/NicolasRocchia/disensor/issues/76)). `disensor new` and
`init` write LF, and a file that already exists keeps its line endings
([#82](https://github.com/NicolasRocchia/disensor/issues/82)). The `pack_hash`
of a round is canonical, so it can be recomputed away from the machine that ran
the round, and the round result moves to v2
([#73](https://github.com/NicolasRocchia/disensor/issues/73), phase 1). The
guide, the runbook and the `CLAUDE.md` section say that the consent to send
material out of the machine is the owner's to give, and `init --upgrade`
recognises every block 0.9 wrote
([#84](https://github.com/NicolasRocchia/disensor/issues/84), option 3). The
release log moves out of the README into this file, and the README says how to
run the gate outside GitHub
([#68](https://github.com/NicolasRocchia/disensor/issues/68),
[#72](https://github.com/NicolasRocchia/disensor/issues/72)). `tools/` publishes
the emitter of the 42 evidence objects reported to the W3C community group
([#67](https://github.com/NicolasRocchia/disensor/pull/67)), and the census of
`gap_reason` that measures the scope of residue/v0.5
([#83](https://github.com/NicolasRocchia/disensor/pull/83)).

## 0.10.0 (2026-09-16)

This version adds `disensor report`: one self-contained HTML file that reads
every declaration of the repository and answers what stayed open (declared open
on a date, with no later evidence of closure, because the artifact has no field
for closure), each declaration with its residue first, the corpus as declared,
and the critical and major findings that changed the code. It reads without
validating, loads nothing from the network, and is a pure function of the
declarations: two runs over the same commit give identical bytes. Nobody types
it: when `disensor gate` reaches a green verdict it writes
`informe-residuo.html` at the repository root from the git objects it judged,
only if git ignores the file, and `disensor init` leaves that line in
`.gitignore`.

## 0.9.6 (2026-09-08)

This version fixes the gate comment for the two reviewer classes v0.4 added: a
declaration carrying `reviewer_correlation` or `reviewer_hardening_gap`, which
R11 and R12 require when a reviewer is declared with degraded independence or
unverified hardening, validated and then aborted the gate with a `KeyError`
while the comment was being rendered, also with `--no-comment`, so the degraded
mode v0.4 made declarable broke the gate the first time anyone declared it
honestly ([#56](https://github.com/NicolasRocchia/disensor/issues/56)). The
comment now names both classes and the reviewer each item is about, next to the
finding when there is one, and a test keeps the render's table equal to the
schema's enum. The opening line and the PyPI summary say what this is with the
vocabulary people search for (adversarial, cross-model AI code review with a
residue declaration), and a new section says how it relates to other approaches
and to Adversarial Review (arXiv 2608.18167).

## 0.9.5 (2026-08-31)

This version carries what the first independent reproduction left: an external
reader cloned the v0.9.4 tag, verified the frozen hashes and ran both
implementations cold, with zero divergences, and found that the evidence-plane
README claimed a stale count. The count is fixed with its breakdown said out
loud, every numeric claim in these documents is now compared in CI against the
thing it counts, `disensor --version` exists (it exited with a usage error, and
the first command a stranger types deserves better), and the version literal is
tied to the packaging metadata by test.

## 0.9.4 (2026-08-29)

This version closes residue/v0.4: the TypeScript port validates v0.2, v0.3 and
v0.4, so the two-independent-implementations claim covers the version the CLI
emits; conformance runs 89 vectors across three suites plus 28 shared cases
fixing the form of a schema identifier and which rules reach which declaration,
and it fails when a known version has no vectors declaring it; the Level A floor
is enforced; referential integrity enters as R13, guarded so it does not reach
frozen versions; the frozen resources are verified by content and not only by
name; and which rules reach which declaration stopped depending on the order the
lines happen to be written in.

## 0.9.3 (2026-08-27)

This version writes down when the gate Action's own pin goes up: it travels in
the next PR of real work, except when the release fixes gate security or changes
the schema version, and it says out loud that this is a convention rather than a
control ([#17](https://github.com/NicolasRocchia/disensor/issues/17)).

## 0.9.2 (2026-08-27)

This version makes `disensor guide` hand over the event runbook as well as the
artifact filling guide, so an agent that is not Claude Code gets from one
command the same material the Claude Code skill carries, which is what the
documentation had been promising since the round became orchestrated
([#30](https://github.com/NicolasRocchia/disensor/issues/30)). `--runbook` and
`--filling` ask for one of the two, and `init --only-skill` writes that runbook
without the `CLAUDE.md` section, for a repository whose agent is another one.

## 0.9.0 (2026-08-27)

This version orchestrates the round: `disensor round` packages the material,
runs a reviewer registered on your machine, captures the report and anchors the
result to the commits it actually reviewed, and `disensor new --round` builds
the declaration from it. Any assistant with a command line can be the reviewer;
the packaged catalogue is a shortcut, not a list of what is allowed.
residue/v0.4 makes a round without a second model family declarable as the
degraded mode it is, instead of impossible to declare at all, and each schema
version is now validated under its own rules. `disensor init --upgrade` brings
an older installation up to this procedure without touching anything you edited.

## 0.7.0 (2026-08-24)

This version adds `disensor pin`, which freezes the Action to the commit SHA of
its release tag.

## 0.6.4 (2026-08-23)

This version makes the packaged Spanish guide reachable with
`disensor guide --lang es`.

## 0.6.3 (2026-08-21)

The long-form documentation is bilingual since v0.6.3: `README.md` is the
English one that PyPI renders, `README.es.md` is the Spanish, and the filling
guide ships in both languages.

## 0.6.1 (2026-08-20)

Releases are published to PyPI via Trusted Publishing (OIDC, `release.yml`): no
tokens on any machine.

## 0.6.0 (2026-08-15)

The move to residue/v0.3 hardens three points of the artifact, closing issues
[#5](https://github.com/NicolasRocchia/disensor/issues/5),
[#7](https://github.com/NicolasRocchia/disensor/issues/7) and
[#8](https://github.com/NicolasRocchia/disensor/issues/8). See
["Schema migration: residue/v0.2 to residue/v0.3"](README.md#schema-migration-residuev02-to-residuev03).

## 0.5.0 (2026-08-13)

v0.5 ships the packaged adversarial brief with a reproducible hash.

## 0.4.0 (2026-08-13)

v0.4 rewrote the gate so that it derives the PR scope from git (see
["What the gate enforces"](README.md#what-the-gate-enforces)).

## 0.2.0 (2026-08-11)

Decision closed in v0.2: schema keys and CLI in English (Spanish remains as CLI
aliases).
