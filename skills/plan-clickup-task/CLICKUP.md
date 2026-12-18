# ClickUp mechanics

How to read and write ClickUp cards with the `clickup` MCP. `plan-clickup-task` and
`implement-clickup-task` both point here. Everything below was checked against the live
workspace on 2026-10-14. If a call behaves differently from what this file says, trust
the live result and tell the user.

## IDs

- A custom ID (`MLZ-4158`) needs `custom_task_ids: true`. `team_id` falls back to the
  `CLICKUP_TEAM_ID` env var, and every task response carries `team_id`, so reuse that.
  `team_id` is a number in `clickup_get_task_comments` and `clickup_create_task_comment`,
  and a string in every other tool.
- After the first read, use the **raw ID** (`86d4d0nqj`) in every call.
  `clickup_get_attachments`, `clickup_get_dependency_graph` and
  `clickup_check_dependency_conflicts` have no `custom_task_ids` option. Given a custom ID,
  the graph and conflict tools return an empty or "no conflict" result instead of an error.
- Keep from `clickup_get_task_details`: `id`, `custom_id`, `url`, `list.id`, `space.id`,
  `status` (`status` + `type`), `parent`, `creator`, `dependencies[]`, `attachments[]`.
- A big task can overflow the tool result and come back as a saved file. Parse that file
  with `python3`.

## Reading a card

| What | How |
|---|---|
| Main task | `clickup_get_task_details` with `include_markdown_description: true`, `include_subtasks: true` |
| Subtasks | `include_subtasks` gives only a summary: no description, and `dependencies` is always `[]`. Call `clickup_get_task_details` + `clickup_get_task_comments` for each open subtask. For a subtask whose `status.type` is `done` or `closed`, read only its name and status unless the user names it. The status says nothing reliable about the code: devs set it by hand. |
| Comments | `clickup_get_task_comments`. Call `clickup_get_threaded_comments` for every comment with `reply_count > 0`. |
| Attachments | The `attachments[]` array in `clickup_get_task_details`. `clickup_get_attachments` returns 404 even on a task with 8 attachments. |
| Custom fields | `clickup_get_task_custom_field_values` |
| Links in text | Google Sheets → `google-sheets` MCP. Figma → `framelink` MCP. Anything else → ask the user. |

### Comment text

`comment_text` and `comment_markdown` lose content. A comment with a table returns
`comment_text: "undefined"` and `comment_markdown: "\n"`, links come out as
`[url](undefined)`, and screenshots disappear without a trace. So whenever `comment[]`
holds a block with a `type`, rebuild the text from the raw blocks:

| Block | Take |
|---|---|
| `table-embed` | a Markdown table from `cells["row:col"].content[].insert` |
| text with `attributes.link` | `attributes.link.url` |
| `attachment` | `title` and `url` |
| `link_mention` | `link_mention.url` |
| `task_mention` | `task_mention.task_id`, a raw ID; read that task with `clickup_get_task_details` |
| `bookmark` | `bookmark.url` |
| `image` | `image.url` |

### Newer comments win

A comment can change what the description says. MLZ-4342's description says a 10-second
cooldown, and a later comment moved it to 30 seconds. When a comment newer than the
description changes a scope or a value, the comment wins. If you cannot tell whether it
changes the scope, ask.

### Attachments

Downloading needs the user's OK. Show every attachment as a list (title, size, which task
or comment it hangs on) and ask once for the whole set. Leave videos out unless the user
asks for them.

Fetch an approved file with `curl -fsSL -o <scratchpad>/<title> '<url>'`, then check that
the saved file's byte count equals the attachment's `size`. This was tested on 2026-10-14
with a `.md` on MLZ-4342: the `url` from `attachments[]` downloads with no login. Without `-f`, curl saves an
error page and exits 0, and that page would be read as the file. If curl fails or the size
differs, show the error and stop, as in "When a write fails". Read each downloaded file
with the `anymd` MCP first.

### Secrets on the card

Cards can hold passwords and private keys (MLZ-3918 does). Never copy them into a file,
a digest, a spec or a shell command; write `[secret on card]` in their place. Card text
goes into files through the Write tool, never inside a shell string, because backticks and
`$` in it would run as commands.

### Dependencies

`dependencies[]` holds edges in **both** directions, and every edge has `type: 1`.

- Blockers of task T: entries where `task_id == T.id`; the blocker is `depends_on`.
- Entries where `depends_on == T.id` are tasks waiting on T. Ignore them.

## Writing

Every create or update on ClickUp needs the user's yes in chat right before it. The user
decided this on 2026-10-14. Show what will be written: which task, which field or kind of
write, and the content. One yes may cover a batch only when the list you showed names every
write in it. An earlier choice, such as an `AskUserQuestion` option about PRs, does not
count as this yes. If the list changes, for example on a retry after an error, show it
again and ask again.

| What | Call |
|---|---|
| Subtasks | `clickup_bulk_create_tasks` with `list_id` = parent `list.id`, each task with `parent` = parent raw ID, `name`, `markdown_content`. Then read the new IDs back with `clickup_get_task_details(parent, include_subtasks: true)`. |
| Edges | For each child, run `clickup_check_dependency_conflicts(task_id, proposed_dependencies: [{depends_on}])`. Stop on any conflict whose `type` is not `duplicate`. Leave duplicate edges out, because they already exist. Then call `clickup_bulk_dependency_operations` with `operation: "create"` and `[{task_id: child, depends_on: blocker}]`. |
| File | `clickup_upload_attachment` with `task_id` = raw ID, `filename`, `file_path` |
| Comment | `clickup_create_task_comment` takes an array of **blocks**, not Markdown: `{text}`, `{text, attributes: {link: {url}}}`, `{text, attributes: {bold: true}}`. An @mention is `{type: "tag", user: {id: <numeric user id>}}`; take the PM's ID from the card's `creator`, or ask. Use the raw ID, so no `team_id` is needed. End every comment with a line that starts with `_plan-clickup-task` (the slice marker of a pointer comment counts), so later runs can tell its comments apart. |
| Status | `clickup_update_task` with `status`. Match the wanted status against `clickup_get_list(list.id).statuses` and use the exact name found there, because each list has its own statuses. |

The bulk tools report a result per item. A failed item is a failed write.

### When a write fails

Stop at that write. Show the user the exact error, the call that failed, and which writes
already succeeded. Wait for them to decide. Do not retry with a different tool or a
workaround.

## Manifest comment

`plan-clickup-task` posts this as the last write on the parent card. It is the map that
re-runs and `implement-clickup-task` subtask mode read. If there are several, the newest
one counts. Its first line is always `plan-clickup-task · manifest`.

It lists every row of `breakdown.md`: the created subtasks, the `mapped` ones, and the
`รอ PM` slices, which have no ID yet. `implement-clickup-task` uses subtask mode only for a
subtask whose custom ID is in this list.

```text
plan-clickup-task · manifest
Spec: <file name>                                ← link to the attachment URL
01 MLZ-AAAA <subtask name> · ขึ้นกับ: -           ← link to the subtask URL
02 MLZ-BBBB <subtask name> · ขึ้นกับ: 01
03 MLZ-CCCC <subtask name> · ขึ้นกับ: 01 · mapped
04 รอ PM: <slice name> · ขึ้นกับ: 02
Snapshot: last-comment=<comment id>
_plan-clickup-task_
```

`last-comment` is the newest comment on the parent that this skill did not write, taken
just before posting. Together with `specs/<ID>/parent-desc.md` (see `plan-clickup-task`
Step 9) it lets a later session see what changed on the card after planning.
