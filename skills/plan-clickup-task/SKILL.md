---
name: plan-clickup-task
description: "Plan a ClickUp card before any code: settle the design with the user, write a spec, and split the work into ClickUp subtasks with blocking edges for implement-clickup-task to build. Use when the user says \"plan MLZ-4158\", \"break MLZ-1234 into subtasks\", \"/plan-clickup-task\", or gives a ClickUp card and wants it planned or split rather than built."
---

## T3 compatibility

- Resolve tool names against the active session. Read an installed skill's `SKILL.md` when the provider has no skill-invocation tool; `AskUserQuestion` means the available user-input tool or a chat question.
- Use the configured local `clickup` MCP server first. If its tools are absent, report that the local server needs enabling or reloading in this session.
- For session titles, use T3's `t3_thread_update` with `action: "rename"` and `title` when available; otherwise use the Claude desktop title tool described below, or skip if neither exists.
- In T3, use `preview_status` and `preview_open` before browser cases, then the available `preview_*` tools for interaction, screenshots and recordings. Use Playwright only when T3 preview is unavailable; capture the evidence each case needs with the tools actually exposed and mark missing required evidence as blocked. Background Bash operations mean the active provider's process/session tools.
- Skill names below use the installed unprefixed names. The separate bug-review pass in `review-with-clickup` uses Claude's built-in review when available; otherwise inspect the same fixed diff for correctness bugs and report those separately from the Standards and Spec passes.

# Plan a ClickUp card

This is the planning half of Matt Pocock's main flow (`grill-with-docs → to-spec →
to-tickets`), adapted to ClickUp. The building half is `implement-clickup-task` in subtask
mode, with one fresh context for each subtask. `to-spec` and `to-tickets` can only be
invoked by the user, so their rules are written into the steps below.

Run Steps 1–10 in one context. The grill, the spec and the breakdown all build on the
same reasoning, and a summary loses it. There are two allowed breaks:

- the `/wayfinder` route in Step 3
- a `/compact` once an approved file exists. If the context nears ~150k tokens, stop at
  the end of a step. After Step 7, `spec.md` lets the next context resume at Step 8. After
  Step 8, `breakdown.md` lets it resume at Step 9 (Gate 3 still needs its yes). Before Step
  7 there is no file to resume from, so tell the user and ask how to go on.

ClickUp calls and their gotchas: [CLICKUP.md](CLICKUP.md). Spec, breakdown, subtask and
comment formats: [TEMPLATES.md](TEMPLATES.md). Project facts (workspace paths, repositories
and base branch, branch/commit/PR convention, ClickUp workspace) are in
`/Users/zack/my-logiz-lab/CONTEXT.md`; read it when a step below points there.

## Language

Talk to the user in Thai. This covers every question, every `AskUserQuestion` (the
question, the header, and each option's label and description), every status update, and
the hand-off. It still applies while a skill this one invokes, such as
`grilling`, is running. If the user asks for another language, switch.

The spec, the subtasks and the comments on ClickUp are in Thai too, like the team's own
planned cards (MLZ-3918). Commits, branch names, PRs, the repo's `CONTEXT.md` and ADRs
stay in English.

Do not translate code, file paths, commands, tool and API names, error messages, task IDs
or AC IDs. Keep common tech words such as PR, commit, branch, spec and subtask in English.

## Gates

Three gates, and at each one you wait for the user's explicit yes:

- **Gate 1**: shared understanding, at the end of the grill
- **Gate 2**: the test seams
- **Gate 3**: the breakdown, together with the exact list of ClickUp writes

Every create or update on ClickUp needs the user's yes right before it (CLICKUP.md →
"Writing"). Two writes may come before Gate 3, each with its own yes: the investigation
summary (Step 3) and a PM-question comment (Step 5). Every other write waits for Gate 3.

## Step 1 — Read the card in full

The input is a custom task ID (`MLZ-4158`), a raw ID, or a task URL. Read it with the
"Reading a card" rules in [CLICKUP.md](CLICKUP.md).

As soon as the first `clickup_get_task_details` returns:

- Rename the session: `mcp__ccd_session_mgmt__set_session_title` with `session_id:
  "self"` and the title `Plan <customTaskId> <the task name in about six words>`. Skip
  this if the tool is not available.
- Stop and ask if the task has a `parent`. It is a subtask, so offer
  `implement-clickup-task` instead.
- Stop and ask if `status.type` is `done` or `closed`.

A large card can fill the context before the grill starts. MLZ-3671 has 47 subtasks. If
the card has more than about ten open subtasks or several large attachments:

1. Ask the attachment question from CLICKUP.md → "Attachments" yourself, here.
2. Dispatch a subagent with the approved attachment list. It reads everything and writes
   `specs/<ID>/card-digest.md` in the workspace (`CONTEXT.md` → Workspace layout),
   following CLICKUP.md → "Secrets on the card".
3. Work from that digest.

Done when every open subtask, every comment thread, every approved attachment and every
readable link has been read, and anything skipped is named in chat.

## Step 2 — Find prior work and pick the repos

Run `git -C <repo> fetch origin` in both repos first. Then look for earlier work on this
card:

- Files: use `find`, not `git ls-files`, so gitignored docs are included. Search for
  `*<ID>*` and each subtask ID in both repos and in the workspace root from `CONTEXT.md`
  → Workspace layout, including `specs/`, `reviews/` and `test-evidence/`.
- Git: `git -C <repo> branch -a --list '*<ID>*'`, and for each open subtask
  `git -C <repo> rev-list --all --count -i -E --grep='<subtask ID>([^0-9]|$)'`. Use
  `rev-list`: the RTK hook rewrites `git log` and can hide matching commits.
- The card: a `plan-clickup-task · manifest` comment, `.md` attachments on the card or its
  subtasks, and subtask descriptions with `**แผนละเอียด` or `**ขึ้นกับ:**` lines. These are
  plans the team wrote by hand.

If nothing turns up, go on. Otherwise show what you found and ask how to go on:

- **A manifest or local files from an earlier run**: resume from the files. With `spec.md`
  but no `breakdown.md`, from an earlier run or from `spec-clickup-task`, first finish this
  step's repo pick. Then read the code the spec names, using Step 4's rules; if its "Grill
  files" names a patch, apply it to the tree you read (TEMPLATES.md → "Grill files"). List
  the card comments newer than the spec: later than the newest `Drift handled` line in its
  Further Notes, or than its header date. If one changes the scope or answers a "รอ PM
  ตัดสิน" question, grill only that part, update `spec.md` and raise its version
  (TEMPLATES.md → "Versions"). Then go to Step 8.
  With `breakdown.md` but no manifest, go to Step 9
  and create only the rows that have no raw ID yet. With a manifest and `รอ PM` rows whose
  question is now answered, publish only those rows in Step 9, then post a new manifest.
- **A plan written by hand, and no manifest**: either adopt it (write `spec.md` from the newest plan
  attachments, map the existing subtasks and their edges in Step 8, and grill only the
  gaps), or plan only the new scope.

Then pick the repos using `CONTEXT.md` → Repositories (paths, remotes, base branch, and
card prefixes). A card often needs both. Say which repos you picked and why, and wait for
the user to confirm.

Let `<base>` be the base branch in `CONTEXT.md` → Repositories. The subtasks will branch
from `origin/<base>`, so read the code as it is there:

- If the checkout is a clean `<base>` at `origin/<base>`, read it directly.
- Otherwise add one detached worktree per repo,
  `git -C <repo> worktree add --detach <scratchpad>/<base>-<repo> origin/<base>`, read
  there, and remove it in Step 10 with `git -C <repo> worktree remove <path>`.

Either way, search with the Grep tool and read with the Read tool's `offset` and `limit`,
so only the lines you need enter the context. A whole-file `git show origin/<base>:<path>`
cost 560k characters across three Explore subagents on MLZ-4400.

## Step 3 — Route the card

| Card | How to tell | Where it goes |
|---|---|---|
| Investigation | `**ประเภท:** Investigation` in the description | Invoke `research`, write the comparison to `specs/<ID>/`, show it, and stop for the PM's decision. Post a summary on the card only if the user says yes. |
| Bug | `[DEV]` prefix, or the Steps to Reproduce / Actual / Expected template | Stop here and hand off to `implement-clickup-task`, which handles bugs. |
| Too big or foggy for one session | The grill clearly cannot settle it in one context | Tell the user to run `/wayfinder` themselves (only the user can invoke it). Come back here at Step 6 with its decisions. |
| Feature | Everything else | Continue. |

## Step 4 — Read the code

Read the repo's `CONTEXT.md` (its domain glossary), the ADRs in `docs/adr/` that touch this
area, and `CLAUDE.md` if the repo has one. Then find the entry points, the path a request or job takes, prior art for
the feature, the existing tests (these show the seams and the testing prior art), and any
prefactor that would make the change easy.

Each subagent turn re-reads its whole context, so a long subagent run is the most costly
thing this skill does. On MLZ-4400, five subagents used 90% of the session's tokens.
Search in the main loop first. Dispatch an Explore subagent only for a repo whose area is
too wide for that, and only one per repo. Give it:

- the code-reading rule from Step 2 (where to read, Grep, Read with `offset`/`limit`)
- the specific questions you need answered, not a whole area to map
- thoroughness "medium"
- the answer format: at most ~400 words of findings with `file:line`, and no file contents

Done when every question you plan to ask in Step 5 is a decision, not a fact you could
have looked up.

## Step 5 — Grill

Invoke `grilling`, then `domain-modeling`. That pair is
what `grill-with-docs` does; call them directly because only the user can invoke
`grill-with-docs`.

Three additions to the grill:

- **Owner.** Tag each frontier question as one the dev decides or one only the PM can
  answer. For a PM question, draft a comment that @mentions the PM and post it only if the
  user says yes. Record the question in the spec under "รอ PM ตัดสิน". The slices that
  depend on it get `รอ PM` in Step 8.
- **Prototype or research.** Some questions need something runnable to settle them, and
  some wait on outside documentation, such as a carrier's API. Ask first, as one grill
  question: name the question the subagent would answer, and say that one run costs about
  1–2M tokens (MLZ-4400: prototype 1.2M, research 1.8M). The user may answer it
  themselves, skip it, or say go. On a go:
  - Prototype: dispatch a subagent that invokes `prototype` with three
    overrides: it commits nothing, it folds nothing into the real code, and it writes
    nothing to ClickUp. It returns its verdict and where the prototype lives. The verdict
    goes into the spec's Further Notes. Commit the prototype to a `prototype/<name>` branch
    only if the user asks.
  - Research: run `research` in the background and keep grilling the
    questions that do not depend on it.

  Give either subagent the code-reading rule from Step 2.

**Gate 1** is the grill's own end: the frontier is empty and the user confirms shared
understanding. PM questions may still be open.

## Step 6 — Agree the test seams

A seam is the public interface the tests run against. Prefer seams that already exist, at
the highest point possible, and as few as possible; one is ideal. When the shape of a
module is the open question, invoke `codebase-design` for its vocabulary.

**Gate 2**: the user confirms the seams. `tdd` writes tests only at confirmed seams, so
even a small card passes this gate.

Then check the size. The card is **one slice** when it fits in what is left of this
context and has no blocking edge inside it. In that case, skip Steps 7–10 and build it
here, following `implement-clickup-task`:

1. Ask its Step 0 question (commit and PR, commit only, or neither).
2. Get onto the branch before writing code. In each repo, run `git status` (name any
   unrelated change and ask), `git fetch origin`, then create `<ID>/<slug>` from
   `origin/<base>` (base branch from `CONTEXT.md` → Repositories), using its Step 6 branch
   name rule. If the grill wrote into a worktree, save its patch and apply it on the new
   branch (TEMPLATES.md → "Grill files").
3. Invoke `tdd` and test only at the seams confirmed at Gate 2.
4. Invoke `code-review` with the diff command
   `git -C <repo> diff origin/<base>` (working tree; nothing is committed yet) and, as the
   spec source, the card plus the decisions settled in the grill. Fix the hard findings.
5. Commit and open the PR as its Steps 6 and 7 say (the branch already exists), without stopping for a go before the
   commit: the user decided this for the whole plan-clickup-task flow on 2026-10-14,
   because the design is already agreed. Stop before a commit only if the user asked for
   that in this session. The card has no subtask, so its ClickUp status stays as it is.

## Step 7 — Write the spec

Write `specs/<ID>/spec.md` in the workspace (`CONTEXT.md` → Workspace layout) using the
Spec template in [TEMPLATES.md](TEMPLATES.md), with its version numbered as in "Versions"
there. Show it to the user and apply their edits until they approve.

## Step 8 — Break the work into slices

Each slice is a **tracer bullet**:

- It cuts a narrow but complete path through every layer it needs: schema, API, UI, tests.
- It can be demoed or verified on its own.
- It fits in one fresh context.
- A prefactor comes first, in its own slice: make the change easy, then make the easy
  change.

A slice may span both repos. Name the repos and the layer of each one. A wide refactor
(one mechanical change that breaks thousands of call sites) is the exception to vertical
slicing: sequence it as expand, then migrate in batches, then contract.

Give every slice its blocking edges: the slices that must be done before it can start. A
slice that depends on an open PM question gets `รอ PM` and is not published yet. Write its
number into that question's `slice ที่รอ` line in `spec.md`, and raise the spec's version
(TEMPLATES.md → "Versions").

If the card already has subtasks, map them onto the slices as `mapped` rows instead of
creating duplicates. Their text stays as the PM wrote it; each one gets a Pointer comment
(TEMPLATES.md) so subtask mode can find its repos and ACs.

Show the breakdown as a numbered list. For each slice, give its title, what it is blocked
by, what it delivers end to end, its repos, and its ACs. Ask:

- Is the granularity right, or too coarse or too fine?
- Is each blocking edge real?
- Should any slices be merged or split?

Iterate until the user is happy with it, then write `specs/<ID>/breakdown.md` from the
Breakdown template, including its `## Grill files` list: every file the grill changed in
each repo (the repo's `CONTEXT.md`, ADRs). If the grill wrote into a worktree, save its patch now and
name it on that repo's line (TEMPLATES.md → "Grill files"). If the grill ran in an earlier
session, take the list from "Grill files" in the spec's Further Notes.

**Gate 3**: show the exact list of writes and wait for one yes on both the breakdown and
the writes: the spec upload (or the attachment it reuses), N new subtasks, M dependency edges, K pointer comments, and one
manifest comment.

## Step 9 — Publish to ClickUp

Run this step only right after a yes at Gate 3 in this context. When a re-run or a
compacted session resumes here, show the list of writes that are still to do and wait for
a new yes first.

Follow "Writing" in [CLICKUP.md](CLICKUP.md), in this order:

1. Upload `spec.md` to the parent card, named as in TEMPLATES.md → "Versions". If that
   version is already attached, skip the upload and link the existing attachment.
2. Create the `publish` rows from the Subtask template. Write each raw ID and custom ID
   into `breakdown.md` as soon as it is known.
3. Check for dependency conflicts, then create the edges.
4. Post the Pointer comment on each `mapped` row.
5. Save the parent's `markdown_description` to `specs/<ID>/parent-desc.md` in the
   workspace with the Write tool (CLICKUP.md → "Secrets on the card" applies). Subtask
   mode diffs against it later.
6. Post the manifest comment last. It lists every row of `breakdown.md`, including the
   `mapped` and `รอ PM` rows.

The parent's description, status, assignees and tags stay as they are.

Done when every `publish` row in `breakdown.md` has a raw ID and a custom ID, each new
subtask's `dependencies[]` shows every planned blocker, and the manifest is posted.

If any write fails, follow "When a write fails" in [CLICKUP.md](CLICKUP.md): stop, show the
error, and let the user decide how to fix it.

## Step 10 — Hand off

Show:

- every subtask with its ID and link, with the frontier marked: the ones whose blockers
  all have a commit in git (`implement-clickup-task` SUBTASK-MODE.md → "Done in git")
- the rows still `รอ PM`
- the next commands: `/clear`, then `/implement-clickup-task <first frontier subtask ID>`
- the `## Grill files`, which the first subtask session commits

Remove any worktree you added in Step 2. If the grill wrote into it, save the patch first
(TEMPLATES.md → "Grill files").
