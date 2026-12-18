---
name: spec-clickup-task
description: "Turn a ClickUp card, or an idea that has no card yet, into a spec, with no code and no subtasks. It reads the card in full, reads the code, grills the user, agrees the test seams, and always saves specs/<card ID>/spec.md in the project. Then it can attach the spec to the card or open a new card for it, copy it to Obsidian, or print it in chat. Use when the user says \"spec MLZ-4158\", \"write a spec for this card\", \"gather requirements for this\", \"/spec-clickup-task\", or describes a feature and wants a spec before anyone builds it. To split a card into subtasks, use plan-clickup-task. To build it, use implement-clickup-task."
---

## T3 compatibility

- Resolve tool names against the active session. Read an installed skill's `SKILL.md` when the provider has no skill-invocation tool; `AskUserQuestion` means the available user-input tool or a chat question.
- Use the configured local `clickup` MCP server first. If its tools are absent, report that the local server needs enabling or reloading in this session.
- For session titles, use T3's `t3_thread_update` with `action: "rename"` and `title` when available; otherwise use the Claude desktop title tool described below, or skip if neither exists.
- In T3, use `preview_status` and `preview_open` before browser cases, then the available `preview_*` tools for interaction, screenshots and recordings. Use Playwright only when T3 preview is unavailable; capture the evidence each case needs with the tools actually exposed and mark missing required evidence as blocked. Background Bash operations mean the active provider's process/session tools.
- Skill names below use the installed unprefixed names. The separate bug-review pass in `review-with-clickup` uses Claude's built-in review when available; otherwise inspect the same fixed diff for correctness bugs and report those separately from the Standards and Spec passes.

# Spec a ClickUp card

This skill covers the requirement-gathering steps of `implement-clickup-task`: read the card,
read the code, then grill. It is also the first seven steps of `plan-clickup-task`. It stops at
a spec. The spec uses the same template as `plan-clickup-task`, so the next skill can pick it
up: `plan-clickup-task` resumes at its Step 8, and `implement-clickup-task` reads it as the
design.

Project facts (workspace paths, repositories and base branch, branch/commit/PR convention,
ClickUp workspace) are in `/Users/zack/my-logiz-lab/CONTEXT.md`; read it when a step below
points there.

**The local file is the source of truth.** Every run writes `specs/<key>/spec.md` in the
workspace (`CONTEXT.md` → Workspace layout). Every destination the user picks gets a copy
of that file after the user approves it. If a destination fails, the spec is still in the
project.

**`<key>`** names the spec everywhere in this skill: its folder, its title, its attachment
and the session title.

- For a card, it is the card's `custom_id` (`MLZ-4158`). Some spaces have no custom IDs, and
  their cards return `custom_id: null`. For those, use the raw `id`.
- For an idea with no card, it is `<YYYY-MM-DD>-<slug>` until a card is opened for it in
  Step 7.

ClickUp calls and their gotchas are in `/Users/zack/.agents/skills/plan-clickup-task/CLICKUP.md`.
The spec format, its version numbers and its "Grill files" list are in the Spec section of
`/Users/zack/.agents/skills/plan-clickup-task/TEMPLATES.md`.

## Language

Talk to the user in Thai. This covers every question, every `AskUserQuestion` (the
question, the header, and each option's label and description), every status update, and
the hand-off. It still applies while a skill this one invokes, such as
`grilling`, is running. If the user asks for another language, switch.

The spec, the ClickUp card and the Obsidian note are in Thai too, like the team's planned
cards. The repo's `CONTEXT.md` and ADRs stay in English.

Do not translate code, file paths, commands, tool and API names, error messages, task IDs
or AC IDs. Keep common tech words such as spec, PR, branch and subtask in English.

## Step 0 — Ask where the spec goes

Before any other work, ask one `AskUserQuestion` with `multiSelect: true`. Say in the
question that the local file is always written. The options:

- **ClickUp**: on an existing card, attach the spec as a file. With no card, open a new card
  for it.
- **Obsidian**: copy the spec into the Obsidian vault as a note.
- **Chat**: print the full spec in chat.
- **The project file only**: no copies.

Keep the answer for Step 7. An answer typed under "Other" counts only when it clearly
names one of the first three. Otherwise, say these are the destinations this skill has,
and ask again.

## Step 1 — Read the input

**A card** (a custom ID, a raw ID or a task URL): read it with "IDs" and "Reading a card"
in CLICKUP.md. Keep `id`, `custom_id`, `url`, `name`, `list.id`, `parent` and
`attachments[]`. If it has a `parent`, read the parent's comments too. Then route it:

| Card | How to tell | Where it goes |
|---|---|---|
| Bug | `[DEV]` prefix, or the Steps to Reproduce / Actual / Expected template | Stop and offer `implement-clickup-task`, which diagnoses bugs. |
| Investigation | `**ประเภท:** Investigation` in the description | Stop and offer `plan-clickup-task`, which routes it to research. |
| Planned subtask | Its custom ID is in its parent's newest `plan-clickup-task · manifest` comment | Stop. Its spec belongs to the parent. Offer `implement-clickup-task`. |
| Closed | `status.type` is `done` or `closed` | Ask before going on. |
| Feature | Everything else | Continue. |

If a card has more than about ten open subtasks or several large attachments, use the
card-digest route in `/Users/zack/.agents/skills/plan-clickup-task/SKILL.md` Step 1, with
the digest at `specs/<key>/card-digest.md`.

You are done reading when every open subtask, every comment thread, every approved
attachment and every readable link has been read, and you have named anything you skipped
in chat.

**An idea with no card**: the user's words are the input. Make `<key>` from today's date
and a short kebab-case English slug.

**An existing key** (the name of a folder in `specs/`): use that key, and read the card
too if the spec's header links one.

Then rename the session: call `mcp__ccd_session_mgmt__set_session_title` with
`session_id: "self"` and the title `Spec <key> <the name in about six words>`. Skip this if
the tool is not available.

## Step 2 — Find earlier work and pick the repos

Look for earlier work:

- **A spec.** For a card, look for `specs/<key>/spec.md`. If it is not there, look on the
  card for `.md` attachments named `*-<key>-*.v*.md`, and offer to download the newest one
  (CLICKUP.md → "Attachments") and start from it. For an idea, list the folders in `specs/`
  whose names start with a date, and ask whether this idea continues one of them.
- **A plan.** A `plan-clickup-task · manifest` comment on the card means the card was
  planned already, and its subtasks were built from the current spec. Say so, and ask
  before going on.
- **Code.** In both repos, run `git -C <repo> branch -a --list '*<key>*'` and
  `git -C <repo> rev-list --all --count -i -E --grep='<key>([^0-9]|$)'`. Use `rev-list`,
  because the RTK hook rewrites `git log` and can hide matching commits. If either finds
  something, show it and ask whether the spec covers the built work or only new scope.

If you find an earlier spec, show its header line (version and date) and ask how to go on:

- **Publish only**: the spec is approved and only needs new destinations. Keep its version
  and go to Step 7.
- **Update**: the spec is settled. Steps 3–6 run, and Step 4 grills only three things: what
  the spec leaves open, what the user wants to change, and what card comments newer than
  the spec change (CLICKUP.md → "Newer comments win"). Count a comment as newer when it is
  later than the newest `Drift handled` line in Further Notes, or the header date if there
  is none. List those comments before the first round.
- **Start over**: Steps 3–6 run as for a new spec, at the same path.

Then pick the repos using `CONTEXT.md` → Repositories (paths, remotes, base branch, and
card prefixes). A card may need both repos. Say which repos you picked and why, and wait
for the user to confirm.

## Step 3 — Read the code

Let `<base>` be the repo's base branch in `CONTEXT.md` → Repositories. The work will branch
from `origin/<base>`, so read the code as it is there. Run `git -C <repo> fetch origin`. If
the checkout is a clean `<base>` at `origin/<base>`, read it directly. Otherwise, add a
detached worktree with
`git -C <repo> worktree add --detach <scratchpad>/<base>-<repo> origin/<base>` and read
there. The tree you read is also where `domain-modeling` writes in Step 4. If an earlier
spec's "Grill files" names a patch for this repo, apply it to that tree (TEMPLATES.md →
"Grill files"), so the grill builds on its own earlier changes. Search with the
Grep tool and read with the Read tool's `offset` and `limit`, so only the lines you need
enter the context.

Read the repo's `CONTEXT.md` (its domain glossary), the ADRs in `docs/adr/` that touch this
area, and `CLAUDE.md`. Then find:

- the entry points
- the path a request or job takes
- prior art for the feature
- the existing tests, which show the seams

Search in the main loop first. Dispatch an Explore subagent only when a repo's area is too
wide for that, and only one per repo. Give it:

- the code-reading rule above
- the specific questions you need answered
- thoroughness "medium"
- the answer format: at most about 400 words of findings with `file:line`, and no file
  contents

You are done when every question you plan to ask in Step 4 is a decision, not a fact you
could have looked up.

## Step 4 — Grill

Invoke `grilling`, then `domain-modeling`. That pair is
what `grill-with-docs` does. Call them directly, because only the user can invoke
`grill-with-docs`.

Four additions to the grill:

- **Facts.** When a question needs a fact, look it up in the main loop with Grep and Read,
  as in Step 3. This replaces the sub-agent that `grilling` sends for facts. Step 3's limit
  of one Explore subagent per repo still holds.
- **Owner.** Tag each frontier question as one the dev decides or one only the PM can
  answer. Put each PM question under "รอ PM ตัดสิน" in the spec, and draft it as a message
  for the user to send to the PM. The user posts it, not this skill. A comment from this
  skill would look like a requirement change to the drift check in `implement-clickup-task`
  subtask mode.
- **Prototype or research.** If settling a question needs something runnable or outside
  documentation, follow "Prototype or research" in
  `/Users/zack/.agents/skills/plan-clickup-task/SKILL.md` Step 5. Give the subagent the
  code-reading rule from Step 3 of this skill.
- **Grill files.** For each repo, keep a list of every file that `domain-modeling` creates
  or changes. They stay uncommitted. On an update, keep the earlier list and add to it.

**Gate 1**: the frontier is empty and the user confirms shared understanding. PM questions
may still be open.

## Step 5 — Agree the test seams

A seam is the public interface the tests run against. Prefer seams that already exist, at
the highest point possible, and as few as possible. One is ideal. If the shape of a module is
the open question, invoke `codebase-design` for its vocabulary.

**Gate 2**: the user confirms the seams. `tdd` in the later skills writes tests only at the
seams the spec lists as confirmed, so even a small card passes this gate.

## Step 6 — Write the spec

Write `specs/<key>/spec.md` in the workspace (`CONTEXT.md` → Workspace layout) with the
Write tool, using the Spec template in TEMPLATES.md. Follow "Secrets on the card" in
CLICKUP.md.

- The title is `# <key> <name>`.
- The header is `> parent: <card url> · spec v<N> · <YYYY-MM-DD>`. With no card, write
  `ยังไม่มีการ์ด` in place of the URL. Number `<N>` as in TEMPLATES.md → "Versions".
- Under "รอ PM ตัดสิน", the waiting slice is `-`, because no slices exist yet.
- In Further Notes, write "Grill files" as TEMPLATES.md describes. If `domain-modeling`
  wrote into a scratchpad worktree, save its patch now, following the same section.
- On an update that handled newer comments, add `Drift handled: last-comment=<id>` to
  Further Notes.

Show the spec to the user and apply their edits. This step is done when the user approves
the spec.

## Step 7 — Publish

Copy the approved `spec.md` to each destination picked in Step 0. Do ClickUp first, because
opening a new card changes `<key>`, and the Obsidian note uses the final key.

### ClickUp, existing card

Name the upload and check for an existing one as in TEMPLATES.md → "Versions". If the
version is already attached, skip the upload and say so. Otherwise, show the upload and
wait for the user's yes (CLICKUP.md → "Writing"). Then call `clickup_upload_attachment`
with `task_id` = the raw ID, `file_path` = the local spec, and `filename` = that name.

Leave the card's description and comments as they are.

### ClickUp, new card

1. Ask which list the card goes in.
   - Call `clickup_get_spaces` with the Zimpligital workspace `workspace_id` from
     `CONTEXT.md` → ClickUp. Match the space the user names.
   - Call `clickup_get_lists` with `container_type: "space"` and that space's ID. This
     returns folderless lists and the lists inside folders. A large result comes back as a
     saved file; parse it with `python3` for `id`, `name` and `folder.name`.
   - Show the lists as a numbered list in chat, and let the user pick one.
   - Read about ten card names in that list with `clickup_get_tasks` to copy their naming
     style.
2. Show both writes and wait for one yes:
   - `clickup_create_task` with `list_id`, `name`, and `markdown_content`. The content
     starts with the line `spec ล่าสุดอยู่ในไฟล์แนบ (.v<N>.md)`, followed by the spec
     without its title and header lines.
   - The upload of the spec, with the name from TEMPLATES.md → "Versions". Show `<new key>`
     and `<new card url>` as placeholders in its filename, title and header.
3. Create the card. Read it back with `clickup_get_task_details` to get its `id`,
   `custom_id` and `url`.
4. Move `specs/<old key>/` to `specs/<new key>/`. In every `.md` file you moved, use the Edit
   tool to replace `specs/<old key>/` with `specs/<new key>/`. In the spec, set the header's
   `parent:` to the new URL and the title to `# <new key> <name>`. Rename the session. From
   here on, `<key>` is the new key.
5. Upload the spec as in "ClickUp, existing card". The yes from item 2 covers this upload,
   because only the placeholders you showed have changed.

If a write fails, follow "When a write fails" in CLICKUP.md.

### Obsidian

1. Find the vault: read `vaults.*.path` in
   `~/Library/Application Support/obsidian/obsidian.json`. With one vault, use it. With
   several, ask which one. With none, tell the user and skip this destination.
2. Find an earlier note: Grep the vault for frontmatter whose `source:` is this spec's path
   (or the old `specs/<old key>/` path, if a card was opened in this run), or whose
   `clickup:` is this card's URL.
3. Pick the file:
   - With an earlier note, write to it.
   - Otherwise, write `<vault>/<key> <name> spec.md`. For `<name>`, take the card or idea
     name, drop its leading `[...]` tags, and remove any of `\ / : * ? " < > | # ^ [ ]`. Cut
     `<name>` at a character boundary so that the file name is at most 200 UTF-8 bytes. Thai
     letters take 3 bytes each.
   - If the file you will write already exists, the user may have edited it in Obsidian.
     Read it, and ask whether to overwrite it, write a new note beside it, or skip.
4. Write the frontmatter below, then the spec body. Leave out `clickup:` when there is no
   card.

```yaml
---
source: <absolute path of the workspace spec, see CONTEXT.md → Workspace layout>
clickup: <card url>
spec_version: <N>
updated: <YYYY-MM-DD>
tags: [spec]
---
```

### Chat

Print the full spec.

This step is done when every destination picked in Step 0 has its copy, checked, or has
its failure shown to the user. To check: the attachment appears in a fresh read of the
card's `attachments[]`, the note file exists, and the spec is printed.

## Step 8 — Hand off

Show:

- the spec path and version, and where each copy went: the attachment name, the new card's
  URL, or the Obsidian note path
- the grill files in each repo and any patch, still uncommitted. The session that builds
  the card commits them.
- the PM questions, drafted for the user to send
- the next command:
  - `/implement-clickup-task <key>` if the work fits in one session and has no blocking
    edge inside it, or if the card has a `parent`. `plan-clickup-task` does not plan
    subtasks.
  - otherwise `/plan-clickup-task <key>`, which picks up the spec at its Step 8
  - with no card yet, both need a card first. Run `/spec-clickup-task <key>`, choose
    "Publish only" and pick ClickUp. To create the card by hand instead, rename
    `specs/<key>/` to its key, and set the spec's title, its header's `parent:` and the
    Obsidian note's `source:` to match.

Remove any worktree you added in Step 3. If it holds grill changes, remove it only after
their patch is saved (TEMPLATES.md → "Grill files").
