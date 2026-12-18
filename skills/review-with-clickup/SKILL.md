---
name: review-with-clickup
description: Review a branch or PR against its ClickUp card. Takes a PR number, a PR URL, a ClickUp task ID, or a ClickUp URL. Reads the card in full (task, subtasks, comments, attachments), grills the user until the acceptance criteria are settled, then runs code-review (standards + spec), the built-in code-review (bugs) and a complexity review that shows a simpler way to write over-complex code, and reports whether the work meets the requirement. Use when the user says "review ABC-123", "/review-with-clickup 1813", "/review-with-clickup <github PR url>", "review this against the ClickUp card", "/review-with-clickup", or pastes an app.clickup.com task URL and asks for a review.
---

# Review against a ClickUp card

A normal code review checks whether the code is good. This one also checks whether the
code does what the ticket asked for. To do that, the requirement has to be clear first,
and a ClickUp card is rarely clear on its own. So this skill reads the card, settles the
requirement with the user, and only then looks at the diff.

The order matters. The acceptance criteria are fixed **before** anyone reads the diff, so
the review measures the code against the requirement and not the other way round.

## Language

Talk to the user in Thai. This covers every question, every `AskUserQuestion` (the
question, the header, and each option's label and description), every status update, and
the report in Step 8. It still applies while a skill this one invokes, such as
`grilling` or `code-review`, or the sub-agent in Step 7, is running. If
the user asks for another language, switch.

Do not translate code, file paths, commands, tool and API names, error messages, task IDs,
AC IDs or `file:line` evidence. Keep common tech words such as PR, commit, branch, diff and
acceptance criteria in English, the way Thai developers say them.

The spec file in Step 4 and the PR review in Step 9 use Thai too, so they match what the
user already saw in chat.

## Input

The user passes one of these. Nothing else is needed.

| Input | Example | Gives you |
|---|---|---|
| PR URL | `https://github.com/<owner>/<repo>/pull/1813` | repo + PR |
| PR number | `1813` | PR only — the repo is unknown |
| ClickUp task ID | `ABC-123` | task only |
| ClickUp URL | `https://app.clickup.com/t/86a1x2y3z` | task only |

For a PR number, find the candidate repos (see "Find the repo" in Step 2) and run
`gh pr view <number> --repo <owner>/<repo> --json number,title,url` in each. If only one
matches, use it. If more than one matches, show their titles and ask which one.

For a PR, find the task ID with
`gh pr view <number> --repo <owner>/<repo> --json headRefName,title,body,baseRefName,state`.
Look in this order: an `app.clickup.com/t/...` link anywhere in the body (it is often
written inline, like `Ref: ABC-123 [title](link)`), a custom task ID at the start of the
branch name (`ABC-123/...`), then one at the start of the title. If none of them has one,
ask the user for the ClickUp task. Say which task you found and where you found it.

## Step 0 — Ask where the result goes

Ask before doing any work, with a single `AskUserQuestion`:

- Show in chat only
- Show in chat and post a review on the PR, with inline comments

Remember the answer. It decides whether Step 9 runs.

## Step 1 — Read the ClickUp card in full

The real requirement is spread across subtasks, comment threads and attached files, not
only the description. Read all of it.

The task can be a custom task ID (`ABC-123`), a raw ClickUp ID, or a task URL. For a
custom task ID, pass `custom_task_ids: true` together with `team_id`. Get `team_id` at
runtime with `clickup_get_workspaces` rather than hardcoding it — it is the same value
`clickup_get_attachments` wants as `workspace_id`.

### Rename the session first

As soon as the first `clickup_get_task_details` call returns the custom task ID and name,
rename the session — before reading subtasks, comments or attachments. Call
`mcp__ccd_session_mgmt__set_session_title` with `session_id: "self"` and this title:

```
Review ABC-123 Disable carrier dropdown on invalid rows
```

`Review`, a space, the custom task ID, a space, then a short version of the task name —
about six words. The `Review` prefix keeps this session apart from any other session
working on the same card. Skip it if the tool is not available; it exists only in the
Claude Code desktop app.

### Read everything

Keep the raw task ID and the task `url` from the `clickup_get_task_details` response.
`clickup_get_attachments` has no `custom_task_ids` option, so its `entity_id` must be the
raw ID, and the report links to the card by its `url`.

| What | Tool |
|---|---|
| Main task | `clickup_get_task_details` with `include_markdown_description: true`, `include_subtasks: true` |
| Each subtask | `clickup_get_task_details` **and** `clickup_get_task_comments`, one call per subtask |
| Comments | `clickup_get_task_comments`, then `clickup_get_threaded_comments` for any comment with replies |
| Attachments | `clickup_get_attachments` with `entity_type: "task"`, then download and read each file |
| Custom fields | `clickup_get_task_custom_field_values` |
| Related work | `clickup_get_task_dependencies` |

Two traps:

- `include_subtasks: true` returns only a short summary of each subtask, without its
  description or comments. Fetch each subtask on its own.
- `clickup_get_task_comments` does not return replies, so a thread with five replies looks
  like one comment. Follow up with `clickup_get_threaded_comments` when a comment has them.

Attachments often define the acceptance criteria better than the description does — a
screenshot of the bug, a sheet of test cases, an API collection.

## Step 2 — Pick the repo and the fixed point

### Find the repo

If the input was a PR URL, the repo is in the URL. Otherwise:

1. If the current directory is a git repo, it is the only candidate.
2. If not, every git repo one level below the current directory is a candidate
   (`git -C <dir> rev-parse --is-inside-work-tree`).
3. With more than one candidate, pick the one that fits what the card describes, say why,
   and let the user confirm. Guessing wrong here wastes the whole run.

Get `<owner>/<repo>` with `git -C <repo> remote get-url origin`. The shell may go back to
its start directory after every call, so from here on use `git -C <repo>` for every git
command and `--repo <owner>/<repo>` for every `gh` command.

### Find the range

If there is no PR from the input yet, look for one with the custom task ID in its branch
name or title:

```
gh pr list --repo <owner>/<repo> --search "<customTaskId>" --state open --json number,headRefName,baseRefName,url
```

- If there is a PR, the fixed point is `origin/<baseRefName>` and the head is its branch.
- If there is none, the head is the current branch and the fixed point is the default
  branch: `origin/$(gh repo view <owner>/<repo> --json defaultBranchRef -q .defaultBranchRef.name)`.

Run `git -C <repo> fetch origin`. If the head branch is not checked out, run
`git -C <repo> status` first. If there are uncommitted files, name them and ask before
`git -C <repo> switch <branch>` — the user may be mid-work on something else.

If the PR is already merged, tell the user and ask whether to continue — the diff against
the base will be empty or misleading. Then check that
`git -C <repo> diff --stat <fixed-point>...HEAD` is not empty. Say which PR or branch and
which fixed point you picked, and let the user confirm. Reviewing the wrong range wastes
every step after it.

If the user chose "post a review on the PR" but there is no PR, tell them now that the result
will stay in chat.

## Step 3 — Read the code the card touches, not the diff

Read the code as it is on the fixed point, with `git -C <repo> show <fixed-point>:<path>`:
entry points, the path a request or job takes, and prior art. Do **not** read the diff or
the working tree yet — the working tree is the head branch, so reading it leaks the diff
into the grill. Give the same rule to any sub-agent you send to find facts in Step 4.

Read enough that your questions in the next step are about decisions, not facts.

## Step 4 — Grill the requirement

Invoke `grilling`. Do not invoke `grill-me` or `grill-with-docs` — both
set `disable-model-invocation: true`, so a skill cannot call them. `grilling` is what
`grill-me` runs.

Do not invoke `domain-modeling`. It writes `CONTEXT.md` and ADRs into the repo, and those
files would show up in the branch under review.

The design tree here is the requirement: what counts as done, edge cases, what is out of
scope, and anything where the card, the subtasks and the comments disagree. When the card
contradicts itself, the user decides which part wins.

When the user confirms shared understanding, write the result to a spec file in the
session's scratchpad directory (or a `mktemp -d` directory if there is none), named
`<customTaskId>-spec.md`:

```markdown
# <customTaskId> <task name>

<ClickUp task url>

## Acceptance criteria
- AC1: <one testable statement> (source: card description / subtask <ID> / comment by <name> / grilling)
- AC2: ...

## Out of scope
- ...

## Decisions from grilling
- <question> → <answer>
```

Show the file path and the acceptance criteria to the user. This file is the spec for the
next step.

The AC list and the spec file stay between you and the user. They are never posted, so
anything posted in Step 9 must make sense without them.

## Step 5 — Standards and spec review

Invoke `code-review`. In its args, pass:

- The exact diff command, `git -C <repo> diff <fixed-point>...HEAD`, so its sub-agents
  run it in the right repo.
- The spec file path from Step 4 as the spec source (its step 2, option 2).
- An extra line for the Spec sub-agent brief: "Also list every acceptance criterion by ID
  (AC1, AC2, ...), including the ones that are met, with `file:line` evidence for each."
  Its default brief only reports problems, so without this a met AC is indistinguishable
  from one it never checked.

That skill says to stop and ask for `/setup-matt-pocock-skills` when
`docs/agents/issue-tracker.md` is missing. Ignore that check here: the tracker doc only
tells it how to fetch an issue, and this skill already passes the spec directly.

## Step 6 — Bug review

Invoke the built-in `code-review` skill. Pass the PR number as the target if there is a
PR, otherwise the head branch. Never pass `--comment`: it posts to the PR right away,
before the user has seen the findings. Step 9 posts one review after the user approves.

Check that it reviewed the same commit range as Step 5. If it did not, say so in the
report instead of mixing results from two different diffs.

## Step 7 — Complexity review

Steps 5 and 6 ask whether the code is right. This step asks whether it is harder than it
needs to be, and shows how to write it instead. The checks adapt the "lean" part of
[ponytail](https://github.com/dietrichgebert/ponytail): the simplest version that fully
works wins.

Spawn one `general-purpose` sub-agent with the Agent tool, in the foreground. Do not use
`/simplify` or `code-review --fix` for this: both edit the working tree, and the working
tree is the branch under review.

Give the sub-agent the repo path, the diff command `git -C <repo> diff <fixed-point>...HEAD`,
the spec file path from Step 4, and this brief in full:

````text
Find code that this diff adds or changes and that is more complex than it needs to be.
For each one, show the simpler code to write instead. Only read: do not edit files,
switch branches or commit.

Scope. Report only lines the diff adds or changes. Read the code around them, their
callers and the rest of the repo to find what already exists, but do not report
complexity in code the diff does not touch. Bugs, security, performance under load, and
whole features the card did not ask for belong to other reviews: skip them.

First read the repo's own rules, if they exist: CLAUDE.md, AGENTS.md, CONTRIBUTING.md,
CODING_STANDARDS.md, CONTEXT.md. A documented convention wins: if the repo asks for a
layer or a pattern, using it is not a finding.

Look for:
- delete: dead code, a parameter or option no caller passes, a branch that cannot run.
- reuse: the repo already has this helper, component or pattern. Name its path.
- stdlib: the standard library, the platform or an installed dependency already does it;
  or the diff adds a new dependency for a few lines.
- yagni: an interface or factory with one implementation, a wrapper that only passes
  calls on, config nobody sets.
- merge: near-copies in the diff that must change together.
- split: one function doing several unrelated jobs. Split by job, never by line count,
  and never into helpers that exist only to make a function shorter.
- control flow: deep nesting that an early return flattens, a boolean flag that switches
  between two behaviours, state that can be derived from other values, type conversions
  or copies the code does not need, a one-liner the reader has to decode.

Pick the fix from the first option that fully works: does it need to exist at all, then
something already in this repo, then the standard library or platform, then an installed
dependency, then one clear line, then the minimum code that works.

Check before you report:
- Every finding needs evidence: the path:line of the helper that already exists, the grep
  that shows no caller passes the option, the only implementation of the interface.
  No evidence, no finding.
- The suggested code must behave the same, including edge cases, error handling and
  validation. If you are not sure, drop the finding.
- Never suggest removing validation of outside input, error handling that prevents data
  loss, security checks or accessibility.
- A `shortcut:` comment that names its limit is a decision, not a finding.
- Shorter is not simpler when the reader has to decode it.
- No taste, no "consider", no findings that are only about a name.
- Never suggest new layers, frameworks or config.
- Do not mention acceptance criteria or AC IDs.

Write the report in Thai. Keep code, paths and identifiers as they are. Number the
findings, at most 15, in two groups: "ควรแก้" (code that should not exist, near-copies,
a function that mixes jobs) and "แก้ก็ดี" (shorter or flatter forms). If you left smaller
ones out, say how many. Each finding:

<n>. **<short title>** (`<path>:L<start>-L<end>`)
   - ตอนนี้:
     ```<lang>
     <the exact lines start to end, copied from the file>
     ```
   - เขียนแบบนี้แทน:
     ```<lang>
     <the full replacement for those lines, with the file's indentation>
     ```
   - ทำไมง่ายกว่า: <one or two sentences, with the evidence>
   - ประหยัด: -<N> lines
   - แทนที่ตรงตัว: ใช่ | ไม่ใช่
     (ใช่ only when the replacement swaps exactly those lines and nothing else in the
     repo has to change: no new import, no edit in a caller, no deleted file)

End with "Lean: -<N> lines possible." If you find nothing, say so in one line, plus one
line on what you checked.
````

These findings are advice. They never change whether the work meets the card.

## Step 8 — Report

Show the result in chat in this order:

1. **Acceptance criteria** — one row per AC from the spec file: `✅ met`, `❌ not met`, or
   `⚠️ unclear`, with `file:line` evidence. Build this from the Spec findings in Step 5.
   An AC with no evidence is `⚠️ unclear`, never `✅ met`.
2. **Spec** and **Standards** — the two reports from Step 5, as that skill presents them.
   Do not merge or rerank them.
3. **Bugs** — the findings from Step 6.
4. **Complexity** — the findings from Step 7, as the sub-agent wrote them. They do not
   change any AC row.
5. One line: how many ACs are met, the worst issue in each section, and the `Lean:` line
   from Step 7.

## Step 9 — Post the review on the PR

Only if the user chose "post a review on the PR" and a PR exists.

Post everything as **one** PR review, with each finding as an inline comment on its line.
One review sends one notification and can be read as a whole; many separate comments
cannot.

### Build the inline comments

Take every finding from Steps 5, 6 and 7 that has a `file:line`: bugs, `❌ not met` and
wrong ACs, scope creep, standards issues, and complexity findings. When two reviews found
the same problem on the same line, keep one comment. A correctness bug wins over anything
else. A Complexity finding wins over a Standards finding or a cleanup from Step 6,
because it carries the code to write. Each comment body is one short block:

```
**[Bug]** 🔴 <problem>. <fix>.
**[Spec]** ❌ ไม่ตรงกับ requirement ในการ์ด: <what was asked> แต่ code <what it does instead>.
**[Standards]** 🔵 <rule or smell>. <fix>.
**[Complexity]** 🟡 <what is more complex than needed>. <why the new form is simpler>.
```

A Complexity comment ends with the code to write. Use a GitHub suggestion block, so the
author can apply it with one click, only when all of these hold:

- The sub-agent marked the finding `แทนที่ตรงตัว: ใช่`.
- The comment covers exactly the lines being replaced (`start_line` to `line`, both
  `side: "RIGHT"`), inside one hunk.
- The block holds the finding's `เขียนแบบนี้แทน` code as it is: the full new text of
  those lines, with the file's indentation.

````
**[Complexity]** 🟡 <what is more complex than needed>. <why the new form is simpler>.
```suggestion
<replacement lines>
```
````

Otherwise use a plain code block with a language tag. GitHub applies a suggestion exactly
as written, so a wrong one breaks the author's code.

The reader of the PR never sees the AC list or the spec file, so a posted comment must
not name an AC ID (`AC2`), the words "acceptance criteria", or the spec's "Out of scope"
list. Spec findings from Step 5 come with AC IDs, so rewrite each one before it becomes a
comment; do not only change the label. Word it by where the requirement came from (the
`source` on its AC line):

- From the card: "ไม่ตรงกับ requirement ในการ์ด", and name the place if it helps (the
  description, subtask `<ID>`, or a comment).
- From grilling: "ไม่ตรงกับ requirement ที่ตกลงกัน". Do not claim the card says
  something it does not.
- Scope creep: "การ์ดไม่ได้ขอส่วนนี้", not "out of scope per spec".

GitHub accepts an inline comment only on a line that is part of the PR diff. Check each
one against `gh pr diff <number> --repo <owner>/<repo>` (GitHub's own diff, not the local
one):

- An added or context line: `side: "RIGHT"`, `line` is its number in the new file.
- A deleted line: `side: "LEFT"`, `line` is its number in the old file.
- A range: add `start_line` (and `start_side`), with both ends in the same hunk.
- A line outside every hunk cannot take an inline comment. Move it to the review body
  under "Findings outside the diff", with its `file:line`.

Line numbers come from the local branch, so they are only valid if the local head is the
PR head. Compare `git -C <repo> rev-parse HEAD` with
`gh pr view <number> --repo <owner>/<repo> --json headRefOid -q .headRefOid`. If they
differ, stop and tell the user — the comments would land on the wrong lines.

### Build the review body

Keep the body short, since the detail lives in the inline comments. Follow the same
no-AC rule as the inline comments:

1. A link to the card: `[<customTaskId>](<task url>)`.
2. A verdict: the work meets the card's requirement, or it does not. If it does not, a
   short list of gaps, each written as "asked for X, the code does Y". Requirements that
   are `⚠️ unclear` go here too, as "could not confirm X". Complexity findings never
   change the verdict.
3. "Findings outside the diff", if there are any.
4. One line: the worst issue in each section, plus the `Lean:` line if there are
   complexity findings. Do not count ACs.

Before posting, check the payload file (see below) for AC leftovers:

```bash
grep -niE '\bAC[0-9]+\b|acceptance criteri' <payload file>
```

Any hit stops the post. A comment or the body still points at the AC list: rewrite that
part, show the user what changed, and run the check again.

### Show the draft, then post

Show the user the body and the list of inline comments (`path:line` and the text). Post
only after the user says yes. Write the payload to a JSON file in the scratchpad:

```json
{
  "commit_id": "<headRefOid>",
  "event": "COMMENT",
  "body": "<review body>",
  "comments": [
    { "path": "src/foo.ts", "line": 42, "side": "RIGHT", "body": "**[Bug]** 🔴 ..." }
  ]
}
```

```
gh api --method POST repos/<owner>/<repo>/pulls/<number>/reviews --input <file>
```

Always use `"event": "COMMENT"`. Do not use `APPROVE` or `REQUEST_CHANGES` unless the user
asks — that is the user's call, and GitHub rejects both on your own PR anyway.

A review is posted all at once or not at all. If GitHub answers `422`, usually one
comment is on a line outside the diff: move that comment to the body, show the user what
moved, and post again. Report the review's `html_url` from the response.
