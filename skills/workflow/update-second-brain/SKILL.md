---
name: update-second-brain
description: >-
  Capture the current agent session's work into the Obsidian "second brain"
  vault and publish it: append to today's daily note, revise the project docs
  the session moved, tick the follow-ups this session finished, propose and
  promote engineering practice notes, then commit and push. Runs from inside the working repo; the vault lives
  elsewhere. Use when the user says update second brain, update my second
  brain, capture this session, log this to second brain, second brain this,
  publish second brain, commit the vault, push practices, backfill
  project docs, or send my projects to Hindbrain.
---

# Update second brain

Turns "what I just did in this session" into vault updates, then publishes them.
This is the **only** write path into the vault: capture → **publish the capture**
→ propose → promote → commit → push. The capture is today's daily note plus any
project doc the session moved. The capture ships before the proposal on
purpose — a daily note held back for approval is one another session can lose.
You are usually invoked from a *different* repo (the one worked on); the vault is
never the current working directory.

`obsidian-knowledge-base` is the read side — consult it when you need vault
practices *during* work. It does not write.

## Paths

- Vault: `$SBW_VAULT` if set, else `~/vaults/second-brain`
- Practices: `practices/{frontend,backend,app,cross-cutting}/`
- Daily notes: vault root, `YYYY-MM-DD.md` (local date)
- Projects: `projects/<project>/` — one **directory** per long-running
  initiative, revised in place:
  - `_project.md` — the stable overview: what it is, who, constraints,
    direction, open questions about the project itself
  - `features/<feature>.md` — one file per slice of work: current state,
    dated decisions, open questions, and an outcome when it closes
  - `context/<topic>.md` — product-scoped and optional: audience, voice, brand.
    Written by `extract-product-context`, re-checked by
    `check-context-freshness.py` (Step 4a-ii)
- Templates: `_templates/{practice-note,daily-note,project,feature}.md`
- Which project a repo belongs to: `scripts/project-for.py --repo <path>`
  (read-only; matches on the `repos:` frontmatter, never on the directory name)
- Serialising a vault commit against other sessions:
  `scripts/with-vault-lock.sh -- <command>` (exit 75 means another session
  holds it)
- Maps: `00-maps/{review-queue,promotion-candidates}.md`

A vault with no `projects/` directory has not adopted them; `make upgrade` never
writes a vault, so it arrives by running `init-vault.sh --adopt`. Skip every
project step below in a vault that does not have one, and say so once — do not
create the directory to have somewhere to write.

**Before drafting anything into `projects/`, check the templates are there.**
If `projects/` exists and either `_templates/project.md` or
`_templates/feature.md` is absent, say so and stop:

```
This vault has projects/ but not its templates. One command adds them:
  ./scripts/init-vault.sh --path <vault> --id <id> --adopt
```

That state is reachable by doing nothing unusual — create `projects/` by hand,
write a doc into it — and nothing downstream complains, because both the index
and `project-for` key off `repos:` frontmatter rather than layout. Reading "use
the shape that vault has" as *flat* in that state entrenches an un-adopted
layout when the real answer was one command. `build-vault-index.py` warns about
it too, but a wrap-up should not need the warning to have been read.

**A flat `projects/<name>.md` is still valid and still indexed.** Some vaults
have them from before a project was a directory. Read and revise them in place
as they are; do not move one into a directory as a side effect of a wrap-up —
that is a restructuring, and it belongs in its own approved change (the reference
has the one-time move). A vault with a `_templates/project-note.md` and no
`_templates/project.md` predates the split: follow the shape that vault has.

**The vault is the source of truth for its own rules.** Before writing anything,
read the meta-practice notes under `practices/cross-cutting/` and follow them
verbatim — they override anything below if they ever conflict:

- `propose-then-approve-vault-writes.md`
- `keep-one-header-per-section-in-daily-notes.md`
- `promote-practices-through-maturity-stages.md`
- `record-declined-vault-candidates.md`

## Step 0 — Regenerate the index

```bash
~/second-brain-workflow/scripts/build-vault-index.py
```

Do this first, so every later step reads a current `practices/INDEX.md` and the
regenerated index is part of the same commit. Warnings name notes with malformed
frontmatter or a missing `**Rule:**` — fix those as you go if the session touched
them. The same run regenerates `projects/INDEX.md`, and only if the vault holds
at least one project doc: a vault with none must regenerate to exactly the bytes
it had before, or its next `--check` goes red for a change nobody made.

## Step 1 — Gather this session's context

Strongest evidence first:

1. **This conversation.** If the work happened in this session, the transcript is
   the primary source — what was built, what broke, what pattern emerged.
2. **Git, in the working repo (not the vault).** `git -C <working-repo> log
   --oneline` and `git -C <working-repo> diff` for changes since the session
   started, to catch work you weren't told about in prose.
3. If context is thin (invoked in a fresh session), ask for a one-line summary
   rather than guessing.

Identify the working repo's slug (e.g. `acme-backend`, `globex-web`)
— it is the provenance key for every practice observation.

**Then ask this machine whether that repo is onboarded at all.** Read-only, one
command, and it answers from all three places the answer hides — the repo
registry, a `.sbw-version` or provenance marker in the repo, and the never-ask
list:

```bash
~/second-brain-workflow/scripts/onboarding-state.py --repo "$PWD"
```

Exit 1 means not onboarded. **Note it and carry on** — the question belongs in
Step 5b, after the capture has shipped. Every other exit is silence: 0 is
onboarded, deliberately declined, or a target this never had (the engine
checkout, a vault), and 3 is a path it cannot read.

## Step 2 — Load vault conventions

If you are Claude Code and have a memory file for the vault
(`~/.claude/projects/*/memory/second_brain_vault.md`), read it for current
structure, counts and standing exceptions. Otherwise read the templates directly.
Either way, skim `_templates/practice-note.md` and two recent practice notes so
new writes match house style exactly.

## Step 3 — Write today's daily note (never a whole-file write)

The daily note is the documented **exception** to propose-then-approve — write it
without asking. It is also the one file in the vault that two sessions write at
the same time, so **never read it, compose a new whole file, and write that
back.** That is a lost update: the second write drops the first session's block,
the commit records the clobbered state, and `git status` then reports a clean
tree — so the only thing that says a day's work disappeared is a transcript
somebody still has open. It happened twice on 2026-08-24, the second time
between two wrap-ups two minutes apart.

Write through the appender instead, which is compare-and-swap: it takes the hash
of what you read, and refuses the write if the note moved in between.

```bash
STAMP="$(~/second-brain-workflow/scripts/append-daily-block.py --stamp --quiet)"
# read the note if it exists, then compose your block into a file
~/second-brain-workflow/scripts/append-daily-block.py --expect "${STAMP}" --block /tmp/block.md
```

The block file is **sections only** — no `# ` title, no prose above the first
`## ` header. Each section's bullets are appended under that header if it exists
and inserted in canonical order if it doesn't, so one day's note keeps one
`## Follow-ups` however many sessions write to it.

**Exit 3 means another session got there first.** Re-read the note, re-run
`--stamp`, and re-run the same command with the same block file — the merge is
section-aware, so your bullets land under the right headers whatever arrived
first, and only prose that the other session's content actually changes needs
rewriting. Do not route around it by writing the file yourself.

**The date comes off the clock, and the appender reads it** — that is why the
command above passes no `--date`. Never take the date from the session's start,
from a system prompt, from the newest file in the vault, or from a note you
opened earlier in this same session. Those are all the same assumption wearing
different clothes, and the assumption is that a session ends on the day it began.
On 2026-08-18 a session that had run since the 16th filed a day and a half of
work under `2026-08-17.md`; the user caught it, no check did, and the fix meant
splitting a note after the fact against commit timestamps.

A long session crosses midnight, and when it does **the work splits across two
notes** — each day's note holds that day's work. Omitting `--date` handles that
on its own; what it cannot do is cross-link. When you cross over, put a line at
the top of each note pointing at the other, so the thread is still readable in
order.

Sections: `## Built`, `## Follow-ups`, `## Practices followed`, `## Drift / gaps`,
`## Vault candidates`, `## Vault writes (approved)`, `## Vault writes (declined)`.
Omit empty sections — leave them out of the block and they are never created.

- **One header per section per day**, and *per day* is load-bearing: a second
  day's work is a second note, never a second `## Built` in the first. Within a
  day, append bullets under the existing header. A labelled `## Built (label)`
  block is allowed only for a genuinely distinct work stream.
- **A `## Built` block says which repo, and the appender refuses one that does
  not.** Either label the header — `## Built (acme-backend: search filters)`,
  which is also what a multi-stream day needs — or carry a `#repo/` tag on an
  item. Attribution is free here and expensive later: the session knows the
  answer now, and a week on the read side is left guessing from the note's
  other sections, or from nothing. Work that genuinely belongs to no repo (a
  machine-level decision, a cross-repo policy) passes
  `--allow-unattributed-built`, and the block should say why.
- `## Follow-ups` records what is left open — `- [ ]` pending, `- [x]` done. See
  the repo tag below; this is the only section another skill reads back.

  **The bar is a commitment, and the test is one question: can you write what
  "done" looks like?** If you cannot, it is not a follow-up. "Revoke key
  `b1411f11`" has a done state. "Decide whether the footer wants its own shape"
  does not — nobody will ever tick it, and it will sit there looking like work.

  Everything that fails that test goes in `## Drift / gaps`, which exists for
  exactly this: things noticed, not things owed. An observation filed there is
  still read — `recent-work` and a later session both see it — and it is not
  counted against you every time you ask what is open.

  **This is the half of the backlog no tool can fix.** On 2026-09-22, 112 of 140
  open items named neither a ref nor a date, so nothing could close them
  automatically; a large share were observations that had been filed as
  commitments. A report can only surface what the write side recorded, and an
  item that can never be ticked is noise in every run from the day it is
  written.
- `## Practices followed` links existing notes as `[[wikilink]]` with a short
  note on how each was applied. **One citation per bullet, at the front of the
  line**: `- [[slug]] — how it applied`. A link in the *reason* is read as prose,
  not as a second practice, and a bullet that opens with no link is reported as
  a broken citation. Cite a rule or a project doc only if a practice note of
  that name exists — it is a dead link in the editor either way.
- `## Drift / gaps` records where reality diverged from a practice, or gaps with
  no note yet — raw material for new candidates.
- `## Vault candidates` lists proposals; `(approved)` / `(declined)` record the
  outcome after Step 6.

### Tag every follow-up with its repo

End each new `- [ ]` item with `#repo/<name>`, where `<name>` is **the name the
vault already uses for that repo** — check `repos:` in a project doc, or a
`#repo/` tag already written.

Usually that is the last path segment of `git remote get-url origin`, and the
checkout directory carries the same name, so the question does not arise. When
they differ, **the vault's spelling wins**: a checkout named `babytrack` whose
origin is `babytrack-app` is `#repo/babytrack` if that is what the vault files it
under. The name is a place a reader looks, not an identifier, and four items once
went under `#repo/babytrack-app` in a vault that had never used it. `check-follow-ups`
resolves it the same way and says which basis it matched on.

```markdown
## Follow-ups
- [ ] Revoke the stale CRM key once the merge lands #repo/acme-ingestion
- [ ] Ask Stripe support to set `default_account_tax_ids`
```

**Why here and not on the read side.** You are running inside the repo, so you
know the answer for free; `check-follow-ups` reads these notes a day or a week
later with nothing but prose to go on, and one day's items routinely span
several repos. Inferring it there works maybe four times in five, which for a
task list is the worst place to be — so record it once, at the moment it is
certain.

### An item that names a day gets `#due/`

Some follow-ups are not "do this", they are **"look at this on a particular
day"** — *check tomorrow that tonight's scheduled run went through*, *re-measure
p95 over a full day*, *confirm the backfill once it drains*. Tag those with
`#due/YYYY-MM-DD`, resolved to a real date:

```markdown
- [ ] Check last night's `cron_media_hash` completed #due/2026-09-23 #repo/acme-ingestion
- [ ] Re-measure p95 over a full day #due/2026-09-25 #repo/acme-backend
```

**Write the date, not the word.** You know what "tomorrow" is; a reader in a
week does not, and `check-follow-ups` cannot act on it.

**Why it needs its own tag.** Every other view ages an item from the day it was
*written*. For this kind that is backwards — an item due on the 18th is not
"four days old" on the 22nd, it is **four days late** — and the two read
identically in every report without it. On 2026-09-22 seven open items named a
date that had already passed and nothing had ever said so.

And lateness compounds here in a way it does not elsewhere: a late *merge the
PR* is still doable, a late *check last night's cron run* may be permanently
unanswerable once the telemetry ages out — the vault's own
[[verify-telemetry-retention-before-trusting-absence]]. That is why
`check-follow-ups` prints **Overdue** and **Due today** above everything else,
whatever repo the item belongs to.

Only tag what genuinely has a day. Most follow-ups do not, and a deadline
invented to fill the field is worse than none.

### Closing a follow-up takes an outcome, not just a tick

**A bare `- [x]` is an incomplete write.** When you would tick a box, propose the
outcome with it — one of `done`, `dropped`, `superseded`, `handed-off` — as a
`#outcome/<value>` tag, plus `#owner/<name>` when it was handed off:

```markdown
- [x] Merge the barcode PR #outcome/done #repo/acme-app
- [x] Rewrite the importer in Rust #outcome/dropped — the CSV path was fast enough
- [x] Pin the old auth flow's migration #outcome/superseded — the OAuth rewrite replaces it
- [x] Rotate the CRM key #outcome/handed-off #owner/ops-team #repo/acme-backend
```

"Done" and "abandoned" look identical once ticked, and they lead to opposite
actions when the question comes back a month later. One is finished work you can
cite. The other is an open risk sitting in somebody else's backlog with nobody
watching it, and the tick is what stopped anyone looking.

- **Do not guess the outcome.** If the session does not say which of the four it
  was, ask in one line, or leave the item `- [ ]`. A wrong `#outcome/done` is
  strictly worse than an untagged tick, because it closes the item *and* asserts
  something false about it.
- `handed-off` without an owner is half an answer. Record who owns it now — a
  team, a person, a queue. If you do not know, that is a `- [ ]` item asking.
- **Never retrofit outcomes onto existing ticks.** Same rule as the `#repo/` tag:
  tag what you are writing, not what is already written. An old bare `- [x]`
  closes exactly as it always did.
- The read side reads this: `check-follow-ups` lets `done` and `superseded` leave
  the open list, and keeps `dropped` and `handed-off` visible as unresolved risk
  or a named owner — not as finished work.

**Tick through the appender, never by hand.** Editing the note yourself to flip
a checkbox is the read-modify-write this skill is forbidden from doing anywhere
else, and it is no safer for being one character:

```bash
STAMP="$(~/second-brain-workflow/scripts/append-daily-block.py --stamp --quiet)"
~/second-brain-workflow/scripts/append-daily-block.py --expect "${STAMP}" \
  --close 'done :: Merge the barcode PR' \
  --close 'handed-off/ops-team :: Rotate the CRM key' \
  --close 'dropped :: Rewrite the importer :: the CSV path was fast enough'
```

`OUTCOME[/OWNER] :: MATCH [:: WHY]`, repeatable, and every item closes against
one stamp. It takes `--block` in the same call, so today's block and yesterday's
tick are one write. The match is a substring of the item as joined across its
wrapped lines; matching nothing or several is refused (exit 6) with the
candidates printed, rather than guessed at. Closing an item in an **older**
note is the same command with `--date` and that note's own stamp.

Rules:

- **The repo the item is about, not the repo you were invoked from.** A session
  in the backend that leaves an ingestion-service task tags the ingestion
  service.
- **Omit the tag when there is genuinely no repo** — an email to send, a
  dashboard to check, a decision to make, a key to revoke in a console. Do not
  invent one, and do not reach for the current repo as a default: a wrong tag
  files the item somewhere the user will not look, which is worse than no tag.
  Untagged is a supported state and reports as "No repo identified".
- **One tag per item.** An item spanning two repos wants splitting into two
  items, or the tag left off.
- Tag only items you are **adding**. Never retrofit tags onto existing items
  while writing today's note — that is a rewrite of a past note's content
  disguised as a formatting fix.

**What that rule does not forbid.** Moving work into the note for the day it
actually happened is a factual correction, not a retrofit — the entry is wrong
about *when*, and leaving it wrong to honour a rule about formatting would be
the letter beating the point. Do it against evidence (commit timestamps), not
memory; cross-reference both notes; and say in the commit message that it was a
correction and what fixed the boundary.

That is the one case where lines legitimately leave a daily note, and the commit
guard refuses it by default. Do it in a commit of its own, with **both** doors
open, or the local run allows what CI then refuses:

```bash
~/second-brain-workflow/scripts/guard-vault-commit.sh --expect-id <id> --allow-daily-rewrite
git -C <vault> commit -m "docs: move the kit block to 2026-08-22, where it happened

Daily-rewrite: block was filed a day late; boundary fixed against commit timestamps"
```

## Step 4 — Revise the project docs this session moved

Skip this entirely if the vault has no `projects/` directory.

A project is a **directory**, and the two halves are revised on different
triggers. Getting this wrong is what the split exists to stop: when one file held
both, every wrap-up appended the session's latest work to it, and the overview a
fresh session actually reads got buried and then overwritten.

| | `_project.md` | `features/<feature>.md` |
|---|---|---|
| Holds | what the initiative *is* — TL;DR, cast, constraints, direction, questions about the project | one slice of work — its state, dated decisions, its own questions, its outcome |
| Never ends? | `status: standing` — for recurring duty that has no end state and never takes an `outcome:` | same |
| Revised when | the **project** changed | the **work** moved |
| How often | a handful of times over months | most sessions that touch the slice |

**So: if the session moved a feature, revise that feature's file. Revise
`_project.md` only when the project itself changed.**

### 4a. The feature the session moved

**Ask the vault which project this repo belongs to. Do not infer it from the
directory name.**

```bash
~/second-brain-workflow/scripts/project-for.py --repo "$PWD"
```

Read-only, and it prints the overview plus every feature with its current
state — so it answers "which project" and "which feature file" in one call.
A repo with no project doc prints a clean "nothing here" and exits 0; that is
the ordinary answer, and it means skip to Step 5.

Guessing from the directory name is wrong often enough to matter, because **a
project is named for the initiative and a repo is named for itself** — and one
initiative routinely spans several repos, so most of them cannot match its name.
A marketing site, a backend and a mobile client can all belong to one project
whose name matches none of their directories. The `repos:` frontmatter is what
decides it, and `project-for` is the thing that reads it.

Then find the file under `projects/<project>/features/` that covers the slice
worked on. If the work is a slice that has no file yet and clears the bar — its
state spans several daily notes, and no single note answers "where is this now"
— draft one from `_templates/feature.md`, write it, and say you did. Work that
fits in one daily note stays in that note.

Then, in the feature file:

1. **Correct `## State` in place.** Do not leave a superseded plan standing next
   to its replacement with no indication which one is current. This is the
   sentence a fresh session reads first, so it has to be true today.
2. **Add a dated `## Decisions` entry** for what was decided, and what it changed
   *from*. The "from" is the half that is impossible to reconstruct later.
3. **Mark every claim you add** `[verified]` (you read it in the repo, the PR,
   the migration, the log) or `[second-hand]` (someone said it, a doc asserted
   it, you remember it). Unmarked reads as verified, and that is the one way this
   document lies to the next session.
4. **Close open questions and contested points with an outcome**, in exactly the
   form the daily note uses — `#outcome/done`, `#outcome/dropped`,
   `#outcome/superseded`, `#outcome/handed-off` plus `#owner/<name>`. When a
   question closes, it closes *here* as well as in that day's note. The day's
   note is where it happened; this is where the next session looks.
5. **Work that recurs and never ends takes `status: standing`.** Routine
   dependency upkeep, a quarterly audit, an on-call rotation: it comes round
   again, it is never "done", and it can be neither dropped nor handed off.
   `standing` says so, takes no `outcome:`, and is never asked for one. Without
   it such a duty reads `active` forever and `last-reviewed` becomes the only
   field carrying information — while being exactly the "state spans several
   notes, no single note answers where this is now" case that earns a document.
6. **When the feature itself closes**, set `status: closed`, set the `outcome:`
   frontmatter field to `done | dropped | superseded | handed-off`, and write
   `## Outcome` — what actually happened, in a sentence. A closed feature with no
   outcome is the same gap a bare `- [x]` leaves on a follow-up: it says the work
   left the list and nothing about how.
7. **Bump `last-reviewed`** to today.

### 4a-ii. `context/`, when the session moved what it describes

`context/` is product-scoped — audience, voice, brand — so it does not move when
a feature does. **It moves when the repo's own statement of itself moves**: a
`PRODUCT.md`, a README, a locale set, a theme, a store listing.

This step exists because for its first weeks the skill had no step for `context/`
at all, and the cost showed up on 2026-09-01: a `context/` written that morning
carried four claims that were wrong rather than stale, found only because another
session happened to re-source them while retiring a repo. Nothing in the wrap-up
would have caught it.

So: **if this session changed a tier-1..4 source, re-check the context.**

```bash
~/second-brain-workflow/scripts/check-context-freshness.py --project <slug>
```

It compares each context file's `last-reviewed` against the last *commit* touching
that repo's tier sources — git dates, not mtimes, because a clone or a branch
switch rewrites an mtime and changes nothing about the product. A repo it cannot
reach is reported `undetermined`, never fresh.

`STALE` is not "wrong", it is "unverified against a repo that has moved". Re-run
`extract-product-context` for that repo, diff what it finds against what the file
says, correct what actually changed, and bump `last-reviewed:`. **Bumping the date
without re-reading the repo is the one move that makes this worse than no check**,
because it converts an honest "unverified" into a false "verified".

Frontmatter, which is easy to omit because the drafting skill does not show it:

```yaml
---
kind: context
last-reviewed: 2026-09-01
repos: ["acme-frontend", "acme-backend"]
tags: [audience, positioning]
---
```

### 4b. `_project.md`, only if the project itself changed

Materially changed means at least one of:

- the direction changed, was reversed, or was overtaken
- a constraint appeared, moved, or went away (a deadline, a platform, a contract)
- the cast changed: someone joined, left, or moved position
- the audience or scope of the initiative changed
- a project-level question was answered, dropped, superseded, or handed off
- a project-level claim marked `[second-hand]` got verified, or turned out false

Then correct the relevant section in place, close any project-level question with
its outcome, and bump `last-reviewed`. **A session that shipped a feature has not
changed the project** — leave `_project.md` alone and say so in the report. It is
not a changelog, and the correct number of edits to it in most wrap-ups is zero.

### 4c. Both halves

**Write freely; propose deletions.** Adding and correcting need no approval —
this is a record, and a wrong line is cheap and self-correcting, like a daily
note's. Removing is different: an agent revising a document can silently drop a
fact rather than merely add a wrong one, and there is nothing left to read
afterwards. So when a revision would *remove* a claim, a decision entry, or a
cast row, name the lines and why in the proposal message of Step 6, and leave
them in place until they are approved.

A new project is a directory plus one file: `projects/<project>/_project.md`
drafted from `_templates/project.md`, with `features/` filled in as slices
earn files. Do not create one for a piece of work that fits in a daily note; the
bar is that its state spans notes and no single note answers "where is this now".

**Nothing here promotes.** Neither file is a candidate for `practices/`, and no
amount of re-application makes one. If something in them does turn out to be a
reusable rule, that is a separate practice note, proposed the normal way in
Step 6 with its own provenance.

## Step 5 — Publish the capture, before you ask about anything else

Commit and push the daily note and any revised project docs **now**, in one
commit, before proposing a single practice note. They are written; they are not
yours to hold.

A wrap-up that writes the note and then waits for approval can lose it outright:
a later session committing the vault from a clean tree carries it off, or a
concurrent one overwrites it. Both have happened here: one block lost the first
way, and another the second, two days apart. Committing here
also gives the guard a committed baseline to diff the next write against, which
is what makes the lost-update check in Step 8 able to see anything at all.

**Run the whole sequence under the vault lock.** Staging, guarding, committing
and pushing are one critical section: two sessions share a vault's working tree
*and its index*, so a `git add <dir>` here stages whatever another session has
in flight, and a commit without a pathspec takes it.

```bash
~/second-brain-workflow/scripts/with-vault-lock.sh -- bash -c '
  git -C "$VAULT" add "$NOTE" projects
  ~/second-brain-workflow/scripts/guard-vault-commit.sh --expect-id "$VAULT_ID"
  git -C "$VAULT" commit -m "docs: capture the wrap-up in the daily note" -- "$NOTE" projects
  git -C "$VAULT" push
'
```

Exit **75** means another session holds the lock — wait and retry, do not work
around it. The lock lives in `<vault>/.git/`, so it is never committed, and a
crashed session's lock is broken automatically once its process is gone.

Drop `projects` from both lines when the vault has none, or when nothing there
changed — an unchanged path in a pathspec is harmless, a path that does not
exist is an error.

**The pathspec after `--` is what scopes the commit, not the `git add` above it.**
A commit with no pathspec takes the whole index — including whatever a
concurrent wrap-up staged a minute ago, which in this vault is a real second
session, not a hypothetical one. `git show --stat` is the only thing that would
have told you afterwards.

Practice notes are a second commit, after approval. Two commits per wrap-up is
the intended shape, not a defect: the capture is a fact and does not need
approval, and the promotion is a proposal and does.

## Step 5b — If the repo is not onboarded, ask once

Only when Step 1 came back `not-onboarded`. Skip this step entirely otherwise,
and say nothing about it — `onboarded`, `declined` and `skip` are all settled
answers, and re-raising a settled answer at the end of every session is how a
prompt becomes something people learn to dismiss without reading.

**Why here, after the capture has been pushed.** A question is a place a session
can stop. Put this before Step 5 and a wrap-up that goes unanswered leaves the
daily note uncommitted — the exact failure Step 5 exists to prevent, reintroduced
by a prompt about something else entirely.

**Why ask at all.** You are standing in the one place that knows: a repo with no
rendered output is a repo whose sessions load none of these rules, and nothing
else on the machine is in a position to notice. `make doctor` reports repos it
already knows about; a repo it has never heard of is invisible to it by
construction.

Ask in one short message, with four answers and no default:

1. **Shared** — `render.py <repo>`. The rendered files are committed like any
   other file in that repo.
2. **Quiet** — `render.py <repo> --local`. Same files, added to
   `.git/info/exclude`, so they work in your sessions and the remote never sees
   them. This is the right answer for a repo that is not yours: a client's, a
   team's that has not adopted these, an upstream you contribute to.
3. **Not now** — record nothing. The next wrap-up here asks again.
4. **Never for this repo** — records the decision on this machine, so nothing
   asks again:

   ```bash
   ~/second-brain-workflow/scripts/onboarding-state.py --repo "$PWD" \
     --decline --reason 'not mine to add conventions to'
   ```

   The reason is optional and is the half worth writing: six months later it is
   the difference between a decision and a repo somebody has to re-argue.
   `--undecline` puts it back in scope, and `--list` shows what is on the list.

**Do not pick one.** Shared and quiet differ in *who else ends up seeing these
files*, which is not a detail to guess at on someone's behalf — and a wrap-up
that rendered into a repo unasked would be writing to the working repo, which
nothing else in this skill does.

If the answer is shared or quiet, **follow the `onboard-repo` skill** rather than
running the render alone: it also writes the onboarding rule, infers the stack,
and wires project-scoped MCP. Its daily-note bullet goes in through the appender
like every other write here, and rides along in the Step 8 commit — the capture
of Step 5 has already gone out, and reopening it would mean amending a pushed
commit to record something that happened after it.

## Step 5c — Ask what this session closed

**The session is the only thing that knows.** An item is opened in one repo and
closed by work in that repo weeks later, and closing it requires somebody to be
standing there *and* to remember. Nobody is, and nobody does: on 2026-09-22 six
`[credential]` items and six `[blocked]` ones were all finished and all still
open, and they closed only because the user said so unprompted. The backlog does
not grow because work is unfinished. It grows because finished work is never
ticked.

So ask here, once, while the session still has the answer.

```bash
~/second-brain-workflow/scripts/check-followups.py --recent --brief --repo <this repo>
```

**Ask about what this session plausibly touched, not the whole list.** Reading
twenty items back is how this becomes something people scroll past. Pick the
ones this session's work bears on — the file it edited, the PR it merged, the
thing it verified — and ask about those in one short message.

**Read the `Looks already done` block out if it is there.** It is on by default
and it is the cheapest evidence available: an item whose PR merged, whose branch
landed, whose commit is on main. It is **a question, never an action** — the
evidence is about the *ref*, and the item routinely says more. On 2026-09-22
fourteen items carried that marker and only **five** were covered by it; the
rest were decisions, live verifications, and telling somebody. Say what the
evidence is and let the user decide.

Tick through the appender, with an outcome, exactly as Step 3 describes — and
in **the note the item lives in**, with `--date` and that note's own stamp:

```bash
STAMP="$(~/second-brain-workflow/scripts/append-daily-block.py --date 2026-09-15 --stamp --quiet)"
~/second-brain-workflow/scripts/append-daily-block.py --date 2026-09-15 --expect "${STAMP}" \
  --close 'done :: Revoke the dormant key :: verified — the key is gone from the console'
```

An item restated in a later note is **two open checkboxes in two notes**, and
closing one leaves the other. The report says so on the next run; do not treat a
thread as closed because one of its copies is.

**Rules, all of which already apply and are easy to drop here:**

- **Never guess the outcome.** If the session does not establish which of
  `done` / `dropped` / `superseded` / `handed-off` it was, ask in one line or
  leave it `- [ ]`. A wrong `#outcome/done` closes the item *and* asserts
  something false about it.
- **Only this repo's items.** A session in the backend has no standing to judge
  what happened in the ingestion service.
- **Say nothing when nothing matches.** A wrap-up that asks about unrelated
  items every time teaches the reader to skip the question, and then it is worth
  less than not asking.
- **Why after Step 5.** A question is a place a session can stop, and an
  unanswered one before the capture is published leaves the daily note
  uncommitted — the exact failure Step 5 exists to prevent.

## Step 5d — Log the session to Hindbrain, when it is connected

**Skip this step silently** unless a Hindbrain connector is available and its
tool list includes `log_session`. There is nothing to set up and nothing to ask
about when it is not. Never fall back to another tool.

Hindbrain keeps a ledger per project that every connected assistant reads. A
session log goes on it at once and never changes the project's brief, so this
needs no approval: it is the same record the daily note just got, in the place
the user's other tools look.

1. **Find the project.** Call `list_projects` and match this repo by its
   `repository_url`, or failing that by name. No match, or more than one: skip,
   and say in the report that this repo has no Hindbrain project. Never create
   one from here; that is Hindbrain mode's job, on request.
2. **Convert.** Run
   `~/second-brain-workflow/scripts/hindbrain-session-log.py --repo <this repo>`
   (add `--date` when the capture went into another day's note). Exit 3 means
   this session built nothing in the note for this repo: skip.
3. **Name what it finished.** Call `get_brief` for the project and compare its
   open next items with what this session did. Put the ids of the ones it
   finished in `closed_next_ids`, only when the session plainly did that item.
   This is a claim on the ledger; the brief still closes an item only through a
   confirmed update, so an unsure one is left out, not guessed.
4. **Send.** Call `log_session` with the project id, the printed
   `idempotency_key`, and the printed `session` plus `closed_next_ids` and
   `assistant` (the tool you are, such as "Claude Code"). When you know when the
   session started and ended, add `started_at` and `ended_at`; never estimate
   them. A repeat with an unchanged note returns the existing entry.
5. **When it is refused as a secret,** the error names the line, such as
   `done[2]`. Drop that line and send once more with the key suffixed `-r1`.
   Never paste the value into the report.

## Step 5e — Copy in what other tools did, when Hindbrain is connected

**Skip this step silently** unless the Hindbrain connector lists
`list_activity`. Work done in a cloud Claude, Codex or Grok session never
passes through this machine; those tools log it to Hindbrain, and this step is
how it reaches the vault.

1. **Fetch.** Call `list_activity` with `since` seven days ago (UTC, ISO 8601).
   While the result has `next_since`, call again with it, and keep every page.
   This connection's own logs are left out by the server.
2. **Convert.** Save the pages as a JSON list and run
   `~/second-brain-workflow/scripts/hindbrain-pull.py --activity <file>`. Add
   `--map <project_id>=<repo>` for a project whose id is not a vault slug; read
   the repo from `get_brief`'s `repository_url` when you need it. Entries
   already in a note are skipped by id, so the seven-day window is safe to repeat.
3. **Write** each printed day with the appender, against that day's note:
   `append-daily-block.py --date <date> --expect "$(… --date <date> --stamp --quiet)" --block <file>`.
   Nothing printed means nothing to copy: say nothing.
4. **Commit** those notes with the Step 5 capture's mechanics if Step 5 has
   already run (a second commit, `capture: pull <n> session(s) from Hindbrain`).

The lines are marked `[second-hand, <assistant> via Hindbrain]`: they are what
another tool reported, and this session did not see the work.

## Step 6 — Propose practice-note changes (approval required)

Derive candidates in three buckets. **Propose all of them in one message and wait
for approval before writing any practice note.** Any project-doc *deletion* held
back from Step 4 goes in the same message, listed separately — it is a different
kind of ask, and burying it under practice candidates is how it gets waved
through.

1. **New practice.** A reusable rule not yet in the vault. Draft from
   `_templates/practice-note.md`: `domain`, `applies-to` (`""` until enforced, or
   for a process rule), `maturity: idea`, `last-reviewed: <today>`,
   `repos: ["<repo-slug>"]`, `tags`. Body: `**Rule:**`, `**Why:**`, `**Example:**`
   (real snippet from the session), `**Observed in:**` (repo, file, date, commit),
   and `## Related` wikilinks. Kebab-case imperative filename under the right
   `practices/<domain>/`. Unresolved `[[links]]` to not-yet-written notes are fine
   — mark them as proposed.

2. **Update an existing note.** Record the re-application in the field that note
   is actually judged on — see the two bars below. A **scoped** note
   (`applies-to` set) gains an entry in `repos:` only when the repo is *new* to
   it. A **process** note (`applies-to: ""`) gains an entry in `applications:`
   every time it is deliberately re-applied, **including in a repo already
   listed** — that is the whole point of the second field. Extend
   `**Observed in:**` either way. If the session contradicts a note, record the
   counterexample and consider demotion.

3. **Promotion.** Apply the bar in `00-maps/promotion-candidates.md` — which
   bar depends on what the note claims:

   - `applies-to` set → counted in `repos:`. The note claims to hold outside the
     codebase that produced it, so make it prove that: `idea` → `trialing` at
     `length(repos) >= 2`, `trialing` → `enforced` at `>= 3`.
   - `applies-to: ""` → counted in `applications:`. A process rule about how you
     work can only ever be re-encountered where you work, so distinct repos are
     not the claim and never will be. Same numbers, over
     `length(applications)`.

   Two re-applications in one session are **one** entry. An entry is
   `"<repo> <YYYY-MM-DD>"`. A process note with no `applications:` list yet is
   uncounted, not zero — add the field when you first re-apply it, and do not
   back-fill occasions the note does not already evidence.

   Promote **one rung per invocation** — never skip `trialing`, which requires
   deliberate re-application. On reaching `enforced`, set a real `applies-to`
   glob unless it is a pure process rule. Bump `last-reviewed`.

   If the vault's `00-maps/promotion-candidates.md` declares no
   `length(applications)` bar, that vault has not adopted the second bar: keep
   every note on `repos:` and change nothing about how it is counted.

**Guardrails**

- Never fabricate a repo, file, commit or observation. If provenance is thin, say
  so and keep the note at `idea` with whatever is genuine.
- Respect the **enforced-by-preference exception**: some `enforced` notes are the
  user's personal defaults with empty or single `repos:`. Never flag them for
  demotion. In a vault using the applications bar this exception should be
  shrinking, not growing — most notes it covered were process rules with no way
  to clear a repo bar, and `applications:` is the honest route for those. Reach
  for it only when there is genuinely no re-application to record.
- Empty `repos: []` on an aspirational note whose `**Observed in:**` says "not
  yet" is correct, not a gap. Do not back-fill it with invented evidence.
- If a candidate is declined, record it under `## Vault writes (declined)` with a
  one-line reason.
- Neither a `_project.md` nor a feature file ever appears in these buckets as a
  promotion candidate. Neither has a maturity to raise and nothing in either is a
  reusable rule; the only project-side item that belongs in this message is a
  proposed deletion.

**Project-doc deletions**, if any, as their own list: the file — naming which
half, `_project.md` or a feature — the exact lines that would go, and why each
one stopped being true. A deletion approved here is
applied in Step 7 with the rest; one that is declined stays in the document, and
the disagreement is worth a line in `## Drift / gaps`.

## Step 7 — Apply approved writes

Write only what was approved. Do not partially write a practice note.

The outcome goes into the daily note's `## Vault writes (approved)` /
`(declined)` sections — through the appender again, with a fresh `--stamp`,
exactly as in Step 3. The note has been committed and possibly written to by
another session since; re-reading it is not optional here.

## Step 8 — Commit the practice notes

The capture went out in Step 5. This commit is the approved practice notes, the
regenerated indexes, the daily note's `## Vault writes` sections, and any
project-doc deletion approved in Step 6.

Run in parallel first: `git status`, `git diff`, `git log -5 --oneline` (for
message style).

If the vault has no `.git`: `git init`, add a `.gitignore` (keep `.obsidian` core
config; ignore `workspace.json`, cache, `.trash`, `.DS_Store`), and create a
**private** remote if none exists. If `.git` exists but has no `origin`, ask once
for the URL. Never change git config.

Stage vault content only — practices, daily notes, project docs, templates,
maps, tracked `.obsidian` config. Never stage secrets, `.env`, or trash.

Then run the guard, which is the mechanical backstop:

```bash
~/second-brain-workflow/scripts/guard-vault-commit.sh --expect-id <this machine's vault id>
```

It refuses the commit if the staged diff leaves the vault's allowed paths, if
`vault.json`'s id or remote doesn't match what this machine expects, if the diff
is implausibly large, if an `enforced` note is being deleted, if lines have
vanished from a daily note, or if a credential or conflict marker made it in.
**Do not work around it** — a failure means the write is aimed somewhere it
shouldn't go. Fix the cause and re-run.

`N line(s) vanished from <date>.md` means a whole-file write landed on top of
someone else's block. The fix is never `--no-verify` and never
`--allow-daily-rewrite`: reset the note to `HEAD`, and re-apply your block with
`append-daily-block.py` as in Step 3. `--allow-daily-rewrite` is for the one
deliberate case in Step 3's day-boundary correction, and it needs the matching
`Daily-rewrite:` trailer or CI refuses what you just allowed.

Conventional Commits, focused on **why** (which session or feature), not a file
list — and under the lock, as in Step 5:

```bash
~/second-brain-workflow/scripts/with-vault-lock.sh -- bash -c '
  git -C "$VAULT" add practices "$NOTE"
  ~/second-brain-workflow/scripts/guard-vault-commit.sh --expect-id "$VAULT_ID"
  git -C "$VAULT" commit -m "docs: publish practice notes from the wrap-up" -- practices "$NOTE"
  git -C "$VAULT" push
'
```

Same pathspec rule as Step 5: name what this commit carries, so a concurrent
session's staged work cannot ride along. **The lock and the pathspec are not
redundant** — the lock stops the race, and the pathspec bounds the damage if a
session that skipped the lock created one anyway.

If there is nothing to publish, say so and stop — no empty commits.

## Step 9 — Push

```bash
git push -u origin HEAD
```

Never `--force`, never a rewriting refspec. Never commit or push `second-brain-workflow`
or the product repo as part of this skill.

## Step 10 — Report

- Vault path, remote, and **both** commit SHAs + subjects — the Step 5 capture
  and the Step 8 practice notes
- Daily-note bullets added
- Project docs revised, split the way they are written: which **feature** files
  moved and what changed about each slice, and whether `_project.md` was touched
  at all. One line each — a doc touched without saying why reads as a formatting
  pass, and `_project.md` left alone is the normal, correct outcome worth stating
- Notes created / updated / promoted, and any remaining promotion candidates
- Anything left unstaged, and why
- **What Step 5c closed, and on what evidence** — which items were ticked, with
  which outcome, and whether each was verified or taken on the user's word. The
  two are different claims and a report that blurs them makes the record less
  trustworthy than one that closed nothing. If the ask found nothing to close,
  say that in a clause, not a paragraph
- The onboarding question, if Step 5b asked it: what was answered, and the
  render mode if it was onboarded. A decline is worth one line too — it is a
  decision that now lives on this machine, and the line is where a reader finds
  out it can be undone
- The Hindbrain session log, if Step 5d sent one: the project, which next
  items it reported finished, and any line it dropped. One clause when there is
  no connector or no matching project
- What Step 5e copied in from other tools: how many sessions, into which notes.
  Nothing when there was nothing new
- Whether a write was ever refused as stale, and what you re-read — a wrap-up
  that raced another session is worth one line, not silence

If the vault's structure or counts changed materially and you keep a memory file
for it, update that too.

## Backfill mode — only when asked for it by name

**Never part of a normal wrap-up.** This runs when the user says *backfill
project docs*, *write up the initiatives in my notes*, or asks for the same
thing in their own words. An upgrade does not trigger it, a wrap-up does not
trigger it, and a vault that just gained a `projects/` directory does not
trigger it. **An engine upgrade never triggers it**, including the one that made
a project a directory: nothing about a new layout is a reason to construct
documents nobody asked for. Silent construction of project docs is forbidden —
the whole value of these documents is that a reader can trust what is in them,
and a directory that filled itself overnight from six weeks of notes has no such
claim.

### 1. Find the candidates

```bash
~/second-brain-workflow/scripts/project-candidates.py
~/second-brain-workflow/scripts/project-candidates.py --notes 40 --min-span 21
```

Read-only. It reports which repos keep turning up across the recent daily notes,
how many notes and over how many days, and which already have a project doc. The
unit it can count is the repo; the initiative is usually narrower, and telling
those apart is the reader's job, not the script's. Say so when you present the
list.

### 2. Draft a folder per candidate — not one mega-doc

Read the notes that actually mention each candidate — the ones the script named,
not a sample. Then draft, for each candidate:

```
projects/<project>/
  _project.md                    sparse: only what the notes evidence
  features/<thread>.md           one file per recurring thread in the notes
```

**`_project.md` is deliberately sparse.** Fill `## TL;DR` (where the initiative
is *now*, two or three sentences), `## Cast` (only people the notes name in a
role — do not infer), `## Constraints` and `## Direction` where the notes state
them, `## Open questions` for project-level items still `- [ ]`, and
`## Artifacts and links`. Leave a section empty and say why rather than filling
it by inference. Six weeks of dailies rarely evidence a project's constraints;
they evidence its work.

**One feature file per recurring thread**, not one document holding everything.
A thread is a subject that keeps coming back across several notes — a migration,
a rewrite, an integration, a bug that would not die. That is where the notes'
substance actually goes: `## State` (where that thread stands now), `## Decisions`
(dated, each from a note you read), `## Contested points` and `## Open questions`
(including items still `- [ ]`), and `## Outcome` if the notes show the thread
finished. A thread that appears in one note is not a feature file; it stayed in
that note.

Drafting one document per candidate instead is what produced the shape this
replaces: a single file with a timeline of everything, which nobody can revise
in place because every sentence in it belongs to a different piece of work.

**Mark every claim** `[verified]` or `[second-hand]`. A backfill draft is almost
entirely `[second-hand]`: it is assembled from what a note said at the time, not
from anything re-checked today. **Every guessed line stays `[second-hand]`** —
including one you are fairly sure of. Marking it that way is the honest state,
and it is what makes the document safe to write at all.

**Incomplete and guessed drafts are expected and fine.** A draft that says "the
notes do not say who owns this" is more useful than one that quietly picks
somebody. Say what you could not establish, in the document, in the section where
it is missing. Do not fill a section by inference to make the shape look
finished.

### 3. Show each draft; write only what is approved

Show the drafts **one folder at a time**, in full — the `_project.md` and every
feature file for that candidate together, since the split between them is part of
what is being approved. Not a batch across candidates, and not a summary with a
"write them all?" at the end: the reader is approving documents they will later
trust as a record, and a list of titles is not something anyone can approve
meaningfully.

- Approved → write the whole folder, then it commits with the normal capture in
  Step 5.
- Declined → write nothing for that candidate, not even the directory, and record
  it under `## Vault writes (declined)` in today's note with the one-line reason.
- Edited → apply the edit and re-show before writing. "Split that feature in two"
  and "that is one thread, not three" are the usual edits, and they are the point
  of showing the folder rather than a file.

Approval can also be partial: the overview approved and one feature file
declined is a normal outcome. Write what was approved and nothing else.

**Nothing here promotes, and nothing here becomes a practice note.** If a pattern
shows up across three of the drafts, that is a note for `## Vault candidates`
and a normal Step 6 proposal, with its own provenance — not something the
backfill decides.

## Hindbrain mode — only when asked for it by name

**Never part of a normal wrap-up.** This runs when the user says *send my
projects to Hindbrain*, *import my vault into Hindbrain*, or the same in their
own words. It reads the vault and writes nothing to it.

Hindbrain keeps one confirmed brief per project that every connected assistant
reads. Its `propose_project` tool only *suggests* a project: nothing exists in
Hindbrain until the owner clicks Add on their Projects page, so sending all of
them is safe, and choosing which to keep is the owner's step, not yours.

1. **Check the connector.** A Hindbrain connector must be connected with
   "Let it suggest new projects" allowed; its tool list then includes
   `propose_project`. If it does not, stop and say how to fix it: reconnect
   Hindbrain and tick that option on the consent page. Do not fall back to
   anything else.
2. **Convert.** Run
   `~/second-brain-workflow/scripts/hindbrain-suggestions.py`, adding
   `--project <slug>` (repeatable) when the user named some. It prints one entry
   per live project: `idempotency_key`, `project` (the tool's argument) and
   `not_sent` counts.
3. **Show the list before sending.** Name each project with its rule and next
   item counts, and ask once whether to send all of them or which ones. One
   question for the batch, not one per project.
4. **Send.** For each approved entry call `propose_project` with exactly its
   `idempotency_key` and `project`. Do not rewrite the fields: the brief
   should say what the vault says. A repeat with an unchanged note returns the
   existing suggestion, so a retry is safe.
5. **When one is refused as a secret,** the error names the reason. Find the
   rule or next item that holds the value, drop it from that entry, and send
   the rest once more with the key suffixed `-r1`. Report what you dropped. Never
   paste the value into the report.
6. **Report:** sent, already pending, refused and why, and the `review_url`,
   which is where the owner adds them. Mention that each added project counts
   towards their plan's project limit and suggestions do not.

## Relationship to other skills

| Phrase | Skill |
|--------|-------|
| feature complete / wrap up | cleanup, then this skill |
| consult the vault mid-task | `obsidian-knowledge-base` (read only) |
| **update second brain** / publish / commit the vault | **this skill** |
| **backfill project docs** | **this skill**, backfill mode above — never on its own |
| what's still open / check my tasks | `check-follow-ups` (read only) |
| what have I done lately / catch me up | `recent-work` (read only) |
| onboard repo | `onboard-repo`; appends a daily-note line only |
| is this repo onboarded at all | `onboarding-state.py`, Step 1 and Step 5b above |
