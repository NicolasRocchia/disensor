# How to fill a residue declaration (residue/v0.5)

This guide is the single source of truth for filling the artifact that
`disensor new` creates under `.residue/`. It ships inside the package:
`disensor guide` prints it, after the event runbook, for any coding agent. What
`disensor init` installs as a Claude Code skill is that runbook, not this
guide; the skill sends here for every field.

The validator (`disensor validate`) enforces much of what is described here,
but not all of it: where a validator rule exists, this guide names it, and what
is not named is the method's obligation that nobody checks for you. The CI gate adds
its own checks, G1 to G11: some read the artifact you are filling (its level,
its confinement, whether its reviewed commit belongs to the pull request) and
some read the pull request as a whole (coverage, integration witness,
append-only evidence, the follow-up of its plans). They are documented in the reference, not here.
Filling the artifact correctly the first time is cheaper than iterating against
their errors.

## The round, and then the declaration

This is the path without the runner: a person hands the brief and the material
to the reviewer and brings the report back. An agent does not do that by hand,
and the runbook says so. With `disensor round`, steps 1 and 3 are one command
each: the runner packages the brief with the material, runs the reviewer and
anchors the result, and `disensor new --gate <plan|diff|architecture> --level
<A|B|C> --round <result>` creates the declaration prefilled with what that
round observed (reviewer, anchors, hashes), not with whatever HEAD is when you
run it. Steps 2, 4, 5 and 6 are the same on both paths.

An event with more than one round takes every result, oldest first: `--round
first.json --round second.json`. The last one is the round the declaration is
anchored to, with the same checks as a single round. The earlier ones have to
be the same gate and the same repository and, when they carry a commit, review
one that the next round has behind it; their reports are not asked for on
disk. They travel under `extensions["dev.disensor.rounds"]`: `count`,
`reviewer_seconds_total` when every round was timed, and `results`, one entry
per round with its hashes, the seconds of its reviewer, how many attempts it
took and, in the full profile, the commits it reviewed. It is declared data:
no rule and no gate reads it. A plan or architecture round carries no commit,
so the order of those is the one you gave.

1. `disensor prompt --gate <plan|diff|architecture>` prints the adversarial brief. Hand it,
   together with the material under review, to a reviewer from ANOTHER model
   family.
   A free tier is enough. Same family as the generator is a degraded mode: it
   is declarable, with its independence recorded and its own residue item, but
   it is not the same thing and the record has to say so. Note the clock
   before handing it over: `metrics.extra_time_sec` is the stopwatch of the
   cycle from here to the validated declaration, without the implementation;
   count it from timestamps or leave it out.
2. Verify every finding against the actual code before accepting it. The
   reviewer is decorrelated, not right, and an unverified finding is not a
   finding.
3. `disensor new --gate <plan|diff|architecture> --level <A|B|C>` creates the template,
   prefilled with what git knows (repository, commits, timestamp, uuid).
4. Fill in every `FILL_IN` marker and the findings of the round. The template
   does not validate while markers remain: that is intentional.
5. `disensor validate .residue/<id>.json`. Fix until it prints VALID.
6. Commit the artifact alone: `docs(residue): declare event <short-id>`.
   Never mixed with code changes. Then `disensor gate --no-comment --base
   <target branch> --head HEAD`: on a green verdict it writes
   `informe-residuo.html` at the repository root, the report of every
   declaration with the residue first. Open it before the pull request.

Sending the material to a reviewer outside this machine needs the consent of
the owner of the repository, and an agent never gives it: it does not run
`disensor reviewer consent`. When `disensor round` exits with 4 because that
consent is missing, the agent stops and asks the owner to give it. The
registry records how each consent was given (when, with which disensor, and
whether standard input and output were a terminal); the round shows it every
time it uses it, and `new --round` carries it as `consent` under
`extensions["dev.disensor.round"]`. It is what the process saw, not who
typed it.

When git showed files of a diff round as binary, the reviewer got one marker
line for each instead of its content, and its package listed them with the
objects of both sides. `new --round` then adds an `execution_gap` item whose
`FILL_IN` names them. If the reviewer read both sides of each, delete the item;
if not, keep it and say what was left unread. In the minimized profile the
`FILL_IN` does not name them (they are under `observed.binary_files` in the
result) and the item cannot carry a description: write what was left unread
where your team keeps that record, put its sha256 in `description_hash`
(`disensor hash <file>`) and delete the description (R15). It is a reminder that blocks validation until someone decides,
not a check per path: nothing verifies whether the reviewer opened them.

Declare what happened, not what should have happened. An event without
findings and with an express declaration of absence is valid data, not a
failure.

## The three gates

`event.gate` says what was submitted to review, and it changes what the rules
demand afterwards. Each one has its own packaged brief.

- **`plan`**: the plan before implementing. The cheapest moment to be wrong.
  An `incorporated` finding here is a commitment: the fix has not been
  written yet, so from residue/v0.5 the plan cannot claim it verified
  (`diff_gate` and `specific_test` fail, R14). Leave `fix_verification` out or
  use `pending_in_diff_gate`, and in the full profile give the finding a
  `description`: it is what the diff round will be asked about. When the fix
  closed within the plan itself, because the corrected plan no longer proposes
  what the finding objected to, say so with `closed_in_plan` and a `reference`
  that says where; then it is not a commitment. Reviewing the plan stays
  optional: a pull request that declares no plan has no commitments and pays
  nothing for them.
- **`diff`**: the change before merging. This is the one the CI gate demands for
  code, and the only one where `incorporated` requires the fix to have passed
  its own verification (`diff_gate` or `specific_test`, rule R7). Applying the
  fix is not closing the finding; verifying it is. When the same pull request
  declares a plan, its diff round receives the commitments of that plan and
  the declaration says what became of each (see Plan follow-up).
- **`architecture`**: a design decision or a comparison of alternatives, when
  the question is not whether the code is right but whether the shape is. Same
  contract as the others; what changes is the brief and the horizon of the
  findings.

A repository declares in its configuration which gate it accepts for which
paths. By default everything demands `diff`.

## Plan follow-up

Only a plan declared in the same pull request leaves commitments, and only one
written under residue/v0.5 in the full profile: a minimized plan carries no
text to hand over. A commitment is named by its pair, the `event_id` of the
plan and the `id` of the finding, and fingerprinted by `commitment_hash`: the
sha256 of its title, description, location and `remedy_adjustment`. Editing
any of those after the round changes the fingerprint; editing its severity or
its verification does not.

`disensor round --gate diff` finds the plans the pull request adds and hands
their commitments to the reviewer after the material, as data. `new --round`
then writes one row per commitment in `plan_followups`, right after `residue`:

- delivered to the round: `outcome: unanswered` with `cause: not_answered`,
  plus an `execution_gap` item with `gap_reason: commitment_unanswered` whose
  `FILL_IN` you resolve. Read what the reviewer said and change the row to what
  happened.
- not delivered, because the plan arrived after the round or the result
  predates the follow-up: `cause: not_delivered`.
- delivered with another fingerprint, because the plan changed after the
  round: `cause: changed_after_round`.

The three outcomes, checked within the declaration by R14:

- `confirmed`: the round checked that the code keeps the commitment. Nothing
  else in the declaration claims the pair.
- `finding`: the round raised something about it, and that finding of this
  declaration carries the pair in `plan_origin`.
- `unanswered`: nobody verified it. An `execution_gap` item with
  `gap_reason: commitment_unanswered` carries the pair in `plan_origin`, with
  `requires_human_attention: true` and, in the full profile, a description of
  why. One item per cause, which may group several commitments: in Level A a
  single `lead_acceptance` then covers them (R5).

`new --round` also accepts a HEAD that moved after the round, as long as every
path that moved is a declaration of this pull request. Any other movement is
still a reason to run the round again.

Against the pull request, G10 asks that every commitment of its plans have a
row with its current fingerprint in a diff declaration that witnesses the pull
request; among witnesses, the negative outcome wins. A row that names a pair
that is not a commitment of this pull request fails. Without a diff witness,
the gate notes that the follow-up was not evaluated and does not fail for it.

## Actors

- `generator`: the assistant that produced the plan or diff. `family` is its
  model family (anthropic, openai, google, meta, mistral, other).
- `reviewers[]`: the attacking assistants. Each needs `reviewer_id` (r1,
  r2...), `family`, `model`, `confinement` and `independence`.
- `reviewers[].independence`: `cross_family` when the reviewer comes from
  another model family, which is what the method expects; below that,
  `same_family_distinct_model` or `same_model_fresh_context`. Rule R4 no longer
  demands a different family unconditionally: it demands that what you declare
  match the families you declared, so `cross_family` with two reviewers of the
  same family is rejected. A degraded independence also requires
  `fallback_reason` (why the round settled for less) and a residue item of
  class `reviewer_correlation` naming that reviewer: the errors a model shares
  with itself were not covered by the round, and that is residue. Level A does
  not admit it at all. Below it, a repository whose policy sets
  `gate.minimum_independence` needs at least one reviewer from another family:
  without one the declaration is valid and covers nothing (G11). With
  `disensor round` the independence is computed, not chosen: another family is
  `cross_family`; the generator's family with a different model name,
  `same_family_distinct_model`; a reviewer registered with the name passed as
  `--generator-model`, `same_model_fresh_context`. The comparison is literal, so
  pass the exact model name, the one the reviewer was registered with: without
  `--generator-model` a reviewer of your family is recorded as your own model,
  the least independence the round can claim, and the round warns.
- `reviewers[].hardening`: `verified` if the reviewer ran through an adapter
  that neutralises, for concrete CLI versions and conditions, the enumerated
  sources the CLI loads on its own before your brief: the instruction files
  of the repository under review and, for the `codex` recipe, what the
  machine adds (its global `AGENTS.md`, skills, plugins, apps, hooks,
  memories, agent roles and the inherited environment), each with a hostile
  test behind it, and only on the platforms and CLI versions that test ran
  on: the round records the CLI version, and any other combination is
  declared `unverified`; `unverified` otherwise. It does not cover managed
  configuration nor a same-user write between the check and the run.
  `unverified` does not block, but it requires a `reviewer_hardening_gap`
  item: the material under review, or the machine, can address the reviewer
  before your brief does.
- `reviewers[].prompt_hash`: hash of the adversarial brief given to the
  reviewer. If you used the packaged brief, it is
  `disensor prompt --gate <plan|diff|architecture> --hash`, and anyone can recompute that
  value from the same version to check what you actually asked for. If you
  wrote or edited your own brief, hash the file you really used with
  `disensor hash <brief-file>`. Either way, paste the full `sha256:...`.
- `confinement.mode`: how it was guaranteed that the reviewer only reads
  (permissions, sandbox, read_only_by_instruction, no_confinement). Declare
  the real mode; the gate makes gaps visible instead of hiding them.
- `confinement.verified`: true ONLY if you ran `git status` after the
  reviewer's run and the tree was clean. Otherwise leave false.
- `human_arbiter.present`: must be true; an event without a human arbiter
  does not comply with the protocol (R0).

Delegation inside an actor is invisible to this contract, on purpose. A
generator or a reviewer may fan out into agents, subagents, scripts or any
other internal tooling: the artifact declares principals, not processes, and
the principal answers for the delegated output as if it were its own work.
No rule inspects how an actor produced what it signed, and none should; the
confinement verification over the working tree already covers whatever the
actor's internal processes did there, and `extensions` is the place to
volunteer internal delegation when disclosing it matters. One honest nuance
comes with this: R4 decorrelates the declared principals. An actor that
internally leans on the same family as its counterpart keeps the declaration
formally true while weakening the statistical decorrelation, and the machine
cannot see that. It belongs to the protocol's honest limit: the gate reads
declarations; human sampling reads reality.

## Findings

One entry per point the reviewer raised. Fields: `id` (h1, h2...), `origin`
(the reviewer_id that produced it), `severity` (critical, major, minor,
info), `title`, `description`, `location` (full profile only), and:

- `verification.against`: what the generator checked the finding against
  before accepting or refuting it: `repository` (code, config, contracts),
  `execution` (running tests or the program), `external_source` (literature,
  third-party specifications, advisories, external documentation), or `none`.
  Do not take the reviewer's word: verify, then decide. Pick the class the
  verification actually had. If none of them is true of what you did, that is
  a defect of this vocabulary and it should be reported, not approximated.
- `final_state`, the terminal outcome. Decision table:
  - `incorporated`: the finding changed the plan or the code. In the diff
    gate you MUST add `fix_verification` with type `diff_gate` or
    `specific_test` (R7); `pending_in_diff_gate` is not legal there. R7 fires
    only in the diff gate, so plan and architecture both accept it; a plan under residue/v0.5
    cannot claim a verified fix (R14, see Plan follow-up). If the reviewer's remedy was wrong and you fixed it, record
    `remedy_adjustment`.
  - `debt_recorded`: valid, deferred; requires `debt_id` (schema).
  - `owner_decision`: valid, the owner changed scope, behavior or accepted
    risk; requires `risk_record` (schema).
  - `refuted_verifiable`: false positive with proof. This is the state that
    closes a finding **without touching the code**, so it is the one that
    deserves the most resistance from you. It requires `evidence` carrying
    material content (`text`, `link` or `hash`; neither the empty object nor
    a blank string counts, and `text` needs at least 10 characters) and a `verification.against` other than `none`:
    refuting something
    without having checked anything is a contradiction, not a refutation.
    Note what the evidence does and does not establish. "The test passed" can
    be fully verifiable while "therefore the defect does not exist" is not
    deduced from it; when that is the case, say so in `verification.detail`.

    Quote the minimum that proves the point: evidence lives in git forever,
    and this is the field where something sensitive gets pasted without
    anyone noticing. If the fragment carries identifiers, personal data or
    credentials, use `hash` or `link` instead of `text`. And if you did paste
    a secret, rotate it; do not trust deletion. A rewritten history breaks
    the commit ids the whole system anchors to, and git keeps the original
    blob anyway.

    A pattern worth knowing before you refute it: the reviewer reports the
    repository's own instruction files (`AGENTS.md`, `CLAUDE.md`, a skill, a
    runbook) or an earlier declaration in `.residue/` as text addressed to
    it. Those files address whoever works in the repository, and the
    catalogued recipe the runner uses is the one whose hardening flags keep
    them from being loaded (#91). If the round ran with that recipe, this is
    `refuted_verifiable`, with `verification.against: repository` and, as
    evidence, the registry entry that ran (its argv and its `hardening`) plus
    what the file actually asks and of whom. Say what that establishes: that
    the recipe does not load those files, not that the model read nothing. A
    reviewer that was still swayed is a finding about the reviewer, and it
    stays declared.
  - `refuted_interpretive`: false positive by judgment; it MUST also appear
    as a residue item (R1) with `requires_human_attention: true` (R8).
  - `escalated_open`: no decision yet; it MUST also appear as a residue
    item (R1).

## Residue

The heart of the declaration: what the round leaves for a person to look at.
Either `items` or the express absence, never an empty field.

- `items[]`: `id` (r1, r2...), `class`, `finding_ref` when it comes from a
  finding, `requires_human_attention`.
  - `escalation_without_decision`: from every `escalated_open` finding.
  - `principal_refutation`: from every refuted finding; add
    `refutation_type` (`verifiable` or `interpretive`; interpretive forces
    `requires_human_attention: true`).
  - `execution_gap`: behavior execution could not arbitrate; add
    `gap_reason`. In Level A an execution gap blocks the merge until a
    technical lead accepts it in writing (`lead_acceptance`, R5), with a
    `date` that is an RFC 3339 date-time with its zone, as in
    `2026-07-15T19:00:00-03:00` (R16): a bare day is refused. The reasons:
    `environment_not_reproducible`, `third_party_no_test_environment`,
    `unobservable_before_release` (only the published release can show it,
    such as the package or the action at the tag), `reviewer_confinement` (the
    reviewer's confinement held and kept it from exercising something; a
    violated confinement is not this), `commitment_unanswered` (see Plan
    follow-up) and `other`. The third, fourth and fifth exist from
    residue/v0.5, and from that version `other` has to say which gap it is: a
    description of at least 10 characters besides whitespace, or in the
    minimized profile its `description_hash` (R15).
- Absence: `"declared_absence": true` plus `declaration`, minimum 30
  characters of concrete text. Generic markers (none, n/a, all resolved,
  ninguno, todo resuelto...) are rejected by R2. Its list is closed and covers
  English and Spanish: an equivalent marker in another language gets through.

## Metrics

`counts` must add up exactly against the findings list (R6): each
`valid.*` and `false_positives.*` bucket equals the number of findings in
that state, `escalated_open` likewise, `total_findings` equals the list
length. Count, do not estimate.

The rules catch less than that sentence suggests. R6 compares the counts against
the list whenever the list is there, empty included, and in the full profile R10
also demands the list and rejects an empty one whose `total_findings` says
otherwise. What neither of them can check is whether each finding carries the
right terminal state: a finding recorded as incorporated when it was really
refuted keeps every count coherent. Getting the states right is on you; the
validator catches mismatches, not misclassification.

`extra_time_sec` and `token_cost` are the cost of the cycle (section 11 of
the protocol), and both are optional. `extra_time_sec` is end to end: the
reviewer runs, the verification of each finding, the rewriting and the
refutation; it excludes the implementation. Only whoever lived the cycle can
measure that, so write it if you timed it and leave it out if you did not.
What the runner can time is the reviewer alone: `disensor new --round` carries
that as `reviewer_seconds` under `extensions["dev.disensor.round"]`, the wall
time of the attempt that produced the report. It is a floor of
`extra_time_sec`, not a value for it: copying it there would declare that the
cycle cost what the reviewer cost. A value below it usually means that only
what came after the round was counted: `disensor validate` and the gate warn
when `extra_time_sec` is less than `reviewer_seconds`, and still accept the
declaration, because the extension space is not part of the protocol and no
rule reads it. `token_cost` is filled only from what the reviewer or the
generator reported; no recipe in the catalog reports it today, so it stays
manual. "Count, do not estimate" applies to both.

## Minimized profile

R9 strips the free text it covers: no titles, descriptions or locations in
findings; no descriptions in items (an `other` execution gap carries its
`description_hash` instead, R15); evidence only as `hash`; and it rejects a
`repository` that starts with `http`. Note the literal: that check does not
catch `HTTPS://`, `ssh://`, `git://` or `git@host:repo`, all of which are clear
locators that pass today.

**It narrows the leak channel; it does not close it.** R9 does not reach every
string in the artifact: `residue.declaration`, `event.pr`, `verification.detail`,
`human_arbiter.id` and `lead_acceptance`, among others, still admit free prose.
Treat `minimized` as a reduction of surface, not as a guarantee that nothing
leaves the environment.

`extensions` is not exempt. In the full profile it takes anything; in the
minimized one every value must be opaque (a `sha256:` hash, a number, a
boolean, `null`, or containers of those) and every key must be identifier-shaped:
a name, not a message. The extension space is deliberately not interpreted
by the rules, which is exactly why free text parked there leaves the
environment as readily as anywhere else the profile does not reach.
`new --round` follows that: in the minimized profile the `consent` of its
extension keeps only its booleans, because the date and the version are text.

## Quick map of validator labels

R0 human arbiter absent; R1 residue/finding coherence; R2 generic or
template markers; R3 abbreviated path over protected cases; R4 reviewer
shares the generator's family; R5 Level A execution gap without lead
acceptance; R6 counts that do not add up; R7 incorporated without verified
fix in the diff gate; R8 interpretive refutation without human attention;
R9 text leaks in the minimized profile; R10 full profile without findings;
R11 degraded reviewer without its `reviewer_correlation` item; R12 unverified
hardening without its `reviewer_hardening_gap` item; R13 duplicated
identifiers or references to an undeclared reviewer; R14 plan commitments and
their follow-up; R15 an `other` execution gap that does not say which;
R16 a `date-time` field that is not an RFC 3339 date-time with its zone;
`schema` shape errors (missing required fields, wrong enums, bad patterns).
