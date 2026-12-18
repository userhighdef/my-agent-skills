---
name: implement-clickup-task
description: Implement a ClickUp task, then optionally commit and open a PR. It builds a whole card after reading it in full and grilling the user, fixes a bug card, or builds one subtask that plan-clickup-task created. Use when the user gives a ClickUp task ID or an app.clickup.com URL and wants code, e.g. "implement MLZ-4158", "pick up MLZ-1234", "fix this bug card", "/implement-clickup-task MLZ-4342". To plan or split a card first, use plan-clickup-task.
---

## T3 compatibility

- Resolve tool names against the active session. Read an installed skill's `SKILL.md` when the provider has no skill-invocation tool; `AskUserQuestion` means the available user-input tool or a chat question.
- Use the configured local `clickup` MCP server first. If its tools are absent, report that the local server needs enabling or reloading in this session.
- For session titles, use T3's `t3_thread_update` with `action: "rename"` and `title` when available; otherwise use the Claude desktop title tool described below, or skip if neither exists.
- In T3, use `preview_status` and `preview_open` before browser cases, then the available `preview_*` tools for interaction, screenshots and recordings. Use Playwright only when T3 preview is unavailable; capture the evidence each case needs with the tools actually exposed and mark missing required evidence as blocked. Background Bash operations mean the active provider's process/session tools.
- Skill names below use the installed unprefixed names. The separate bug-review pass in `review-with-clickup` uses Claude's built-in review when available; otherwise inspect the same fixed diff for correctness bugs and report those separately from the Standards and Spec passes.

# Implement a ClickUp task

Project facts live in `/Users/zack/my-logiz-lab/CONTEXT.md`: workspace paths and specs,
repositories and base branch, branch/commit/PR convention, ClickUp workspace, and local
test setup. Read it when a step below points to it.

A ClickUp ticket is rarely complete on its own. The real requirements are spread across
subtasks, comment threads, and attached files, and the rest only becomes clear after
reading the code. This skill gathers all of that first, settles the open questions with
the user, and only then writes code.

The order matters. Every step exists to remove a reason to guess later.

## Language

Talk to the user in Thai. This covers every question, every `AskUserQuestion` (the
question, the header, and each option's label and description), every status update, and
the final summary. It still applies while a skill this one invokes, such as
`grilling`, is running. If the user asks for another language, switch.

Do not translate code, file paths, commands, tool and API names, error messages, task IDs
or branch names. Keep common tech words such as PR, commit, branch, diff and migration in
English, the way Thai developers say them.

Text that lives in the repo stays in English: commit messages, branch names, the PR title
and body, the repo's `CONTEXT.md` and ADR files.

## Pick the mode first

Before Step 0, read the input task with `clickup_get_task_details` and
`clickup_get_task_comments`. If it has a `parent`, read the parent's comments too. Use
subtask mode in two cases only:

- the input has a `plan-clickup-task · manifest` comment, so it is a planned parent card
- the input has a `parent`, and its custom ID is listed in the parent's newest manifest

Subtasks added to a planned card later, such as QA bug subtasks, are not in the manifest,
so they use the steps below.

In subtask mode, follow [SUBTASK-MODE.md](SUBTASK-MODE.md) instead of Steps 0–7 below.
Otherwise continue with Step 0.

A subtask the team planned by hand (a `**แผนละเอียด` link and a `**ขึ้นกับ:**` line, no
manifest) uses the steps below. In Step 1, read the newest plan `.md` attached to it as the
design. In Step 4, grill only what that plan leaves open.

## Step 0 — Ask what happens at the end

Ask this before doing any work, so the user is not interrupted later while reviewing a
design. Use a single `AskUserQuestion` with three options:

- Commit and open a PR
- Commit only
- Neither — stop after implementing

Remember the answer. It decides whether steps 6 and 7 run.

## Step 1 — Read the ClickUp task in full

The input can be a custom task ID (`MLZ-4158`), a raw ClickUp ID, or a task URL. For
`custom_task_ids`, `team_id` and the raw ID, follow "IDs" in
`/Users/zack/.agents/skills/plan-clickup-task/CLICKUP.md`.

Keep the task `url` from the response. The PR description opens with it, and rebuilding a
ClickUp link by hand later is guesswork.

Then read everything, following "Reading a card" in the same file: the main task, each
subtask on its own, comments and their replies, attachments, custom fields, and links.

Attachments are worth the effort. Screenshots of a bug, a spreadsheet of test cases, or
a Postman collection often define the acceptance criteria more precisely than the
description does.

### A spec written earlier

If `specs/<key>/spec.md` exists in the workspace (`CONTEXT.md` → Workspace layout),
`spec-clickup-task` or `plan-clickup-task` wrote it, and it is the design. `<key>` is the
card's `custom_id`, or its raw `id` when `custom_id` is null, whatever form the input took.
Read the spec in full.

- Card comments newer than the spec win over it (CLICKUP.md → "Newer comments win"). A
  comment is newer when it is later than the newest `Drift handled` line in Further Notes,
  or than the header date if there is none.
- Step 4 grills only what the spec and those comments leave open. Write what it settles
  back into the spec, raise its version (`plan-clickup-task/TEMPLATES.md` → "Versions"),
  and add `Drift handled: last-comment=<id>` to Further Notes.
- Step 5 invokes `tdd` and tests only at the seams under the spec's
  Testing Decisions. The user confirmed them when the spec was written.
- Step 6 applies any grill patch named under "Grill files" in Further Notes right after
  creating the branch (`plan-clickup-task/TEMPLATES.md` → "Grill files"), then stages the
  files listed there.

### Rename the session

As soon as you know the task ID and name, rename the session so it is findable later.
Call `mcp__ccd_session_mgmt__set_session_title` with `session_id: "self"` and a title of
the custom task ID, a space, then a short version of the task name:

```
MLZ-4158 Fix tambon zone mismatch
```

Keep it to about six words. A generic title like "ClickUp task implementation" tells you
nothing once several of these sessions are open at once, which is the whole problem this
solves. The app replaces titles it generated itself without asking, so this is not
interrupting.

Skip it if the tool is not available — it exists only in the Claude Code desktop app.

## Step 2 — Pick the repo

Use the repositories, paths, base branch, and card prefixes in
`CONTEXT.md` → Repositories. Pick the repo from the card's prefixes and from a code search
in both repos. A card may need both repos; then Steps 6 and 7 run once in each. Say which
repos you picked and why, and let the user confirm before you continue. Guessing wrong
here wastes the whole rest of the run.

Verify with `git -C <repo> rev-parse --is-inside-work-tree` and stop with a clear message
if it fails. Failing here is much cheaper than failing at commit time.

## Step 3 — Read the code

Find the code the task touches: the entry point, the path a request or job takes through
it, and anything existing that already does part of the job. Look for prior art — a
similar feature elsewhere in the repo usually sets the pattern the new code should follow.

Read enough that your questions in the next step are about decisions, not facts. Anything
you could have looked up yourself is not a good question to spend the user's time on.

## Step 4 — Grill

Invoke two skills in order:

1. `grilling`
2. `domain-modeling`

That pair is exactly what `grill-with-docs` does. Call them directly
rather than calling `grill-with-docs`, because that skill sets
`disable-model-invocation: true` — only the user can invoke it by typing it, a skill
cannot. This is not a workaround for something broken; it is the supported path.

`grilling` runs the interview in rounds and will not let you start coding until the
design tree has no open branches and the user has confirmed you agree. `domain-modeling`
writes what you settled into the repo's `CONTEXT.md` and `docs/adr/`, so the reasoning survives
after this session ends.

Do not start implementing before the user confirms shared understanding. That
confirmation is the point of this step.

## Step 5 — Implement

If the card is a bug (a `[DEV]` prefix, or the Steps to Reproduce / Actual / Expected
template), invoke `diagnosing-bugs` before changing code. It builds a
loop that goes red on this bug, fixes the bug, and leaves a regression test.

Build what was agreed. Follow the repo's existing patterns and its `CLAUDE.md` or
`AGENTS.md` if present. Run whatever tests or type checks the repo already has, and
report real output rather than assuming it passed.

## Step 6 — Commit

Skip this if the user chose "neither" in step 0.

Follow `CONTEXT.md` → Branch, commit and PR convention ("Branch" and "Commit"). Stage
the repo's `CONTEXT.md` (domain glossary) and ADR files from step 4 too.

## Step 7 — Open the PR

Only if the user chose "commit and open a PR". Push the branch, then follow
`CONTEXT.md` → Branch, commit and PR convention ("Pull request"). Use the task `url` you
kept in Step 1 for the card link.
