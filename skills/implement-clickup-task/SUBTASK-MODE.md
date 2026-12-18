# Subtask mode

Builds one subtask that `plan-clickup-task` created or mapped. The design was settled when
the card was planned, so this mode skips the grill and builds from the subtask. One subtask
per fresh context: after each one, the user runs `/clear` and starts the next.

These steps replace Steps 0–7 in `SKILL.md`. The Language section, repositories and base
branch, workspace folders (`specs/<ID>/...`), and branch/commit/PR convention in
`/Users/zack/my-logiz-lab/CONTEXT.md` still apply, unless a step below changes them.
ClickUp calls follow `/Users/zack/.agents/skills/plan-clickup-task/CLICKUP.md`.

Three sources, in this order of authority:

1. **The subtask** is the contract. Its QA list holds the ACs this run must meet. A newer
   comment on it can change it (CLICKUP.md → "Newer comments win").
2. **The spec** is the design context: decisions, seams, terms.
3. **The parent card** is background.

A `mapped` subtask keeps the PM's own text, so its `**Repo:**` line and QA list are in its
pointer comment. If that comment is missing, take them from its row in
`specs/<parentID>/breakdown.md` in the workspace (`CONTEXT.md` → Workspace layout).

## Done in git

Git is the only judge of whether a subtask is done. ClickUp status does not count, because
the devs set it by hand. A subtask is done when a commit that names its ID exists in one of
its repos:

```bash
git -C <repo> fetch origin
git -C <repo> rev-list --all --count -i -E --grep='<ID>([^0-9]|$)'
```

A count above 0 means done. Use `rev-list`, not `git log`: the RTK hook rewrites
`git log` and can hide matching commits. To show the commits, run
`rtk proxy git -C <repo> log --all --oneline -i -E --grep='<ID>([^0-9]|$)'`.

Some teammates put the ID only in the branch name. When the count is 0, also run
`git -C <repo> branch -a --list '*<ID>[-/]*'`. If a branch turns up, show it with its
commits ahead of `origin/<base>` (base branch in `CONTEXT.md` → Repositories) and ask
whether that subtask counts as done.

## Picking the subtask

If the input is the parent card itself, list its subtasks from the newest manifest
comment, mark each one done or not done with the git check above, show which ones can
start now, and ask which to build. Then continue with that subtask.

## Step 0 — Ask how to land it

Ask this before every subtask, in one `AskUserQuestion` with two questions:

- **Branch**
  - The parent's shared branch, `<parentID>/<slug>`: all subtasks go into one PR for the card
  - A new branch for this subtask, `<subtaskID>/<slug>`, with its own PR
- **End state**
  - Commit and open or update the PR
  - Commit only
  - Neither: stop after implementing

For the shared branch, reuse the name of an existing branch
(`git -C <repo> branch -a --list '*<parentID>[-/]*'`). If there is none, build the slug
from the parent's name.

## Step 1 — Read

- The subtask: `clickup_get_task_details`, its comments and their replies.
- The spec: `specs/<parentID>/spec.md` in the workspace (`CONTEXT.md` → Workspace
  layout). If it is not on this machine, ask before downloading the newest `.v<N>`
  attached to the parent. If that fails, stop and say so.
- The parent: `clickup_get_task_details`, its comments and their replies, and the newest
  manifest comment.
- Rename the session to `<subtaskID> <short task name>`.

Then check for drift, meaning changes to the parent since planning:

1. Write the parent's current `markdown_description` to
   `specs/<parentID>/parent-desc.now.md` with the Write tool, with every secret replaced by
   `[secret on card]` exactly as in CLICKUP.md → "Secrets on the card". Then run
   `diff specs/<parentID>/parent-desc.md specs/<parentID>/parent-desc.now.md`. Both files
   hold placeholders where the secrets were, so a secret never shows up in the diff.
2. List the parent comments and replies that are newer than the manifest's `last-comment`,
   or than the newest `Drift handled` line in the spec's Further Notes, if there is one.
   Skip the ones whose last line starts with `_plan-clickup-task`.

If anything changed, show it and grill only that part (`grilling`, then
`domain-modeling`). Update `spec.md`, copy `parent-desc.now.md` over
`parent-desc.md`, and add `Drift handled: last-comment=<id>` to the spec's Further Notes.
Ask before uploading the spec as a new version, and before changing a subtask whose AC the
change affects.

## Step 2 — Check what is already done

1. Run the "Done in git" check for **this** subtask. If it is already done, show the
   commits and ask whether to continue it, rebuild it, or stop.
2. Find its blockers as in CLICKUP.md → "Dependencies". For each blocker, read its
   `**Repo:**` line with `clickup_get_task_details` (or from its pointer comment or
   breakdown row; with neither, check both repos), then run the "Done in git" check.
3. If a blocker is not done, stop. Name it and wait. The user may tell you to go ahead
   anyway.
4. If a blocker's commits sit on a branch that is not merged into `origin/<base>` and is
   not the branch this subtask will use, ask how to get them:
   - New branch: branch from the blocker's branch, or from `origin/<base>`.
   - Shared branch: merge the blocker's branch into it, or build without it.

## Step 3 — Branch, before writing any code

For each repo on the subtask's `**Repo:**` line:

1. Run `git status`. Uncommitted files listed under `## Grill files` in
   `specs/<parentID>/breakdown.md` belong to this run. Name any other modified file and ask.
2. Get onto the branch:
   - Shared branch: if it exists locally or on origin, switch to it and pull. Otherwise
     create it from `origin/<base>`.
   - New branch: create it from `origin/<base>`, or from the blocker's branch if the user
     chose that in Step 2.
3. If `## Grill files` names a patch for this repo, apply it as described in
   `plan-clickup-task/TEMPLATES.md` → "Grill files".
4. Record `startSHA=$(git -C <repo> rev-parse HEAD)`.

## Step 4 — Build

Skip the grill. Ask the user only when the subtask, with its comments, contradicts itself
or the code as you find it, and only about that contradiction.

Invoke `tdd`. Test at the seams listed under Testing Decisions in the
spec, and only there. Run the typecheck and single test files often, and the full suite
once at the end.

Done when every AC in the subtask's QA list has a passing test at a confirmed seam, the
typecheck is clean, and the full suite output is shown. If a test that this subtask did
not touch fails, show it and ask.

## Step 5 — Review

For each repo, run `git -C <repo> add -N <new files>` so that untracked files show up in
the diff. Then invoke `code-review` with these args:

- Diff command: `git -C <repo> diff <startSHA>`, the working tree against `startSHA`. Tell
  code-review to use this command in place of its own `<fixed-point>...HEAD` diff. The
  commit list is empty, because nothing is committed yet.
- Spec source: this subtask's description and QA list. Add `spec.md` as background, with
  this line for the Spec sub-agent: "Check only the ACs in this subtask's QA list. The
  other ACs belong to other subtasks."
- That skill asks for `/setup-matt-pocock-skills` when `docs/agents/issue-tracker.md` is
  missing. Ignore that here, because the spec is passed directly.

Fix the hard findings without waiting: documented-standard violations, and ACs from this
subtask that are missing or wrong. Rerun the affected tests. Smells are judgement calls;
keep them for the Step 8 report.

## Step 6 — Commit

Commit without stopping for a go. The user decided this on 2026-10-14 for the
`plan-clickup-task` flow: the design was agreed during planning. If the user asked in this
session to stop before commits, stop and show the diff first.

Skip this step if the user chose "neither" in Step 0.

- Stage by name only the files this run changed, plus any uncommitted `## Grill files`
  (for ADRs in a repo where `docs/` is gitignored, see `CONTEXT.md` → Branch, commit and PR
  convention → Commit).
- Subject: `<feat|fix|refactor|chore>: <subtaskID> <message>`, one line, like the team's
  own slice commits (`feat: MLZ-4340 Close lapsed top-ups as EXPIRED`).
- Trailers: `Refs: <subtaskID>`, then the session's `Co-Authored-By:` line.

The subtask ID in the subject and the `Refs` trailer is what "Done in git" finds later.

## Step 7 — PR

Only if the user chose "commit and open or update the PR". Push first:
`git -C <repo> push -u origin <branch>`.

**Shared branch**

- If a PR already exists (`gh pr list --head <branch>`), push and add this subtask to the
  "Subtasks" list in its body with `gh pr edit`.
- Otherwise open one as described in `CONTEXT.md` → Branch, commit and PR convention →
  Pull request, with three changes:
  - The title is the branch name.
  - The body starts with a link to the **parent** card.
  - The body has a "### Subtasks" list with a link to each subtask built so far.

**New branch**

- Open a PR as described in `CONTEXT.md` → Branch, commit and PR convention → Pull request.
- The body starts with a link to the subtask, then one line linking the parent.
- The base is the repo's base branch from `CONTEXT.md` → Repositories, or the blocker's
  branch if this branch was built on it.

**Status**

When a subtask goes into a PR, offer to move it to `pr merging`. A subtask goes into a PR
when the PR is opened or when the subtask is added to an existing one. Show which subtasks
will move and wait for the user's yes (CLICKUP.md → "Writing"), then call
`clickup_update_task`.

- If a shared-branch PR opens after earlier subtasks were committed, move every subtask
  listed in its body.
- After "commit only", the status stays as it is.
- If the list has no `pr merging` status, tell the user and leave the status as it is.

## Step 8 — Report

If every subtask in the manifest is now done in git, the card is complete. Run
`code-review` once more over the whole card, with `spec.md` as the spec.
On the shared branch, diff `git -C <repo> diff origin/<base>...HEAD` in each repo. If the
subtasks are on more than one branch, list the branches and PRs and ask which range to
review.

Then show:

- the commits made, the branch, and the PR URL
- the status change on ClickUp
- both review axes, with the smells left as judgement calls
- the whole-card review, if it ran
- the subtasks that can start now, and the next commands: `/clear`, then
  `/implement-clickup-task <ID>`
