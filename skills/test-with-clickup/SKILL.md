---
name: test-with-clickup
description: Manually test a PR or branch against its ClickUp card, through the browser or the API, and produce evidence (video, screenshots, request/response logs). Takes a PR number, a PR URL, a ClickUp task ID, or a ClickUp URL. Use when the user says "test MLZ-4158", "/test-with-clickup 1813", "/test-with-clickup <github PR url>", "manual test this PR", "QA this against the ClickUp card", or pastes an app.clickup.com task URL and asks for a test.
---

## T3 compatibility

- Resolve tool names against the active session. Read an installed skill's `SKILL.md` when the provider has no skill-invocation tool; `AskUserQuestion` means the available user-input tool or a chat question.
- Use the configured local `clickup` MCP server first. If its tools are absent, report that the local server needs enabling or reloading in this session.
- For session titles, use T3's `t3_thread_update` with `action: "rename"` and `title` when available; otherwise use the Claude desktop title tool described below, or skip if neither exists.
- In T3, use `preview_status` and `preview_open` before browser cases, then the available `preview_*` tools for interaction, screenshots and recordings. Use Playwright only when T3 preview is unavailable; capture the evidence each case needs with the tools actually exposed and mark missing required evidence as blocked. Parallel browser lanes use the Playwright MCP servers only; when T3 preview is the only browser, run cases sequentially. Background Bash operations mean the active provider's process/session tools.
- Skill names below use the installed unprefixed names. The separate bug-review pass in `review-with-clickup` uses Claude's built-in review when available; otherwise inspect the same fixed diff for correctness bugs and report those separately from the Standards and Spec passes.

# Manual test against a ClickUp card

Most PRs tested with this skill were opened by someone else. The ClickUp card is the
source of the requirement. The PR description is a second source: it says what the author
thinks they built. When the two disagree, the card wins, unless the user decides otherwise.

The order matters. The test cases and their expected results are fixed **before** any
test runs, so the test measures the app against the requirement and not the other way round.

Every test case ends with an evidence file. A case without one is not a pass.

## Project context

Project facts that belong to this workspace live in `/Users/zack/my-logiz-lab/CONTEXT.md`:
workspace paths, `local-docker` and `local-host` setup, ports and URLs, database access,
local test accounts, shared third-party limits, required local test-only setup, and cleanup.
Read it before Step 2 and follow it instead of repeating those facts here.

## Language

Talk to the user in Thai. This covers every question, every `AskUserQuestion` (the
question, the header, and each option's label and description), every status update, and
the report. It still applies while a skill this one invokes, such as `grilling`, is running.
If the user asks for another language, switch.

Do not translate code, file paths, commands, tool and API names, error messages, task IDs,
test case and AC IDs, environment names (`local`, `dev`, `UAT`) or result labels
(`✅ pass`, `❌ fail`, `⚠️ blocked`, `⏭ not run`). Keep common tech words such as PR,
commit, branch, endpoint and test case in English, the way Thai developers say them.

`spec.md`, `report.md`, the ClickUp comment and the PR comment use Thai too, so they match
what the user already saw in chat.

## Input

Same as `review-with-clickup`: a PR URL, a PR number, a ClickUp task ID, or a ClickUp URL.
Resolve a PR number and find the task ID from a PR exactly as that skill's Input section
describes. Also keep the PR `headRefName`, `headRefOid`, `body` and `author`.

## Prerequisites

Browser cases use the Playwright MCP (`mcp__playwright__browser_*`, or the matching server
namespace). It records real video with action overlays and saves screenshots, network
requests and traces to files. One Playwright MCP server has one browser context, one
current tab, one video recorder and one trace, so parallel browser lanes need one server
per lane. Configure `playwright` plus `playwright2` through `playwright6` (up to 6
parallel lanes); if their tools are missing, give the user these commands and run only the
API cases until they add them and reload or restart the session:

```bash
claude mcp add --scope user playwright -- /Users/zack/.agents/skills/test-with-clickup/pw-mcp.sh
for n in 2 3 4 5 6; do
  claude mcp add --scope user "playwright$n" -- /Users/zack/.agents/skills/test-with-clickup/pw-mcp.sh --isolated
done
```

In OpenCode, add the same servers under `mcp.servers` (see `CONTEXT.md` → Workspace
layout). `pw-mcp.sh` starts `@playwright/mcp@0.0.82` with `--caps=devtools` (video and
tracing tools), `--viewport-size 1600x900` (every video and screenshot has the same size),
and a browser profile that no other session is using. Chromium locks a profile to one
process, so sessions that share one profile cannot open a browser. Each profile keeps its
sign-ins across runs; when all profiles are taken, the session gets a temporary profile
that forgets its sign-ins when the session ends. The extra servers use `--isolated`: they
do not claim a profile and get a fresh browser context each session, so parallel lanes do
not use up the profile pool. Profile paths and limits are in `CONTEXT.md` → Workspace
layout. The profiles hold live session cookies, so they sit outside `test-evidence/` and
are never uploaded. Always pass absolute paths as `filename`: relative names resolve
against the workspace root, not the evidence folder.

If only `playwright` is available, run every case sequentially. `pw-cleanup.py` stops this
workspace's Playwright MCP servers and Chromium processes and releases profile claims; run
it in Step 8.

API cases use `evidence.py` in this skill's folder. It runs one HTTP call, writes the
request and the response (status, headers, body, time) to a file, and redacts secrets.

## Step 0 — Ask where it runs

Before any work, ask one `AskUserQuestion`:

- `local-docker` (default): the PR runs in its own Docker slot, with its own ports and its own
  copy of the local databases. Other test sessions can run at the same time. See
  `CONTEXT.md` → local-docker.
- `local-host`: the PR runs with `bun` on this Mac at the usual ports, on the local
  databases. Faster to start, but only one test can run at a time. See `CONTEXT.md` →
  local-host.
- `dev` or `UAT`.

Never test on prod, even if asked. Remember the answer. "Local" in the rest of this skill
means both `local-docker` and `local-host`. Parallel browser lanes are for local only; on
`dev` or `UAT` run cases sequentially.

Do not ask about ClickUp or the PR here. That question comes in Step 7, after the user has
seen the report.

## Step 1 — Read the ClickUp card in full

Rename the session as soon as `clickup_get_task_details` returns: call
`mcp__ccd_session_mgmt__set_session_title` with `session_id: "self"` and
`Test <customTaskId> <about six words of the task name>`. Skip this if the tool is missing.

Read the card exactly as `implement-clickup-task` Step 1 describes: subtasks one by one,
threaded replies, every attachment downloaded and read. Attachments matter even more here:
screenshots of the expected UI, spreadsheets of test data and Postman collections are often
the real test plan.

Then read the PR title and body, if there is a PR. Note every claim the author makes, and
any point where it differs from the card.

## Step 2 — Get the code under test running

Read `/Users/zack/my-logiz-lab/CONTEXT.md` first. It owns the workspace paths, local
environment setup, slots, ports, database access, required local test-only setup, and
cleanup commands.

Pick the repo as `review-with-clickup` Step 2 describes, and find the PR from the task ID
the same way. Take only the repo and PR choice from there. Never switch the branch of the
main checkout: the user may be working in it. Use `git -C <repo>` and
`--repo Zimpligital/<repo>` for every command.

The evidence folder for this run and the shared spec are defined in `CONTEXT.md` →
Workspace layout. Use `<run>` for the run folder below. Create both now.

**Local:** test the PR in its own worktree, so the user's checkout is not touched.

1. `git -C <repo> fetch origin pull/<number>/head`. This also works for a PR from a fork.
   With no PR, run `git -C <repo> fetch origin` and use `origin/<branch>` for the branch the
   user names in place of `<headRefOid>` below.
2. `git -C <repo> worktree add --detach <worktree path from CONTEXT.md> <headRefOid>`.
   If that path exists from an earlier run, check `git -C <path> status` is clean, then
   `git -C <path> checkout --detach <headRefOid>`. Use the SHA, not `FETCH_HEAD`:
   `FETCH_HEAD` is per worktree, so the worktree would read a stale one.
3. Copy the env files from the main checkout to the same paths in the worktree, and check
   where each app's DB is, as `CONTEXT.md` → Env files for a worktree describes.
4. **Make shipment numbers unique.** Before starting core-api on local, follow `CONTEXT.md` →
   Local test-only setup → Shipment number uniqueness: set `NODE_ENV=local` in the worktree's
   `apps/core-api/.env` (restart or recreate core-api after the edit). Do not edit
   `generateShipmentNo` code and do not commit the `.env` change.

Then go on with `local-docker` or `local-host` below.

Write the commit SHA under test (`git -C <worktree> rev-parse HEAD`) into the run folder as
`commit.txt`. If the PR gets new commits later, a new run is needed.

**local-docker:** Follow `CONTEXT.md` → local-docker. In short: claim a slot with
`slot.sh claim <customTaskId>`, create the other repo's slot worktree, run `slot.sh
base-refresh` only when needed, and start the slot in the background:
`slot.sh up <n> --mylogiz <my-logiz dir> --logizlab <logizlab dir> > <run>/stack-up.log 2>&1`.
Grill (Step 4) while it runs. Before the first case, check the log ends with an `OK` line for
every app; on failure read the end of the log and `slot.sh logs <n> <service>`. Save
`slot.sh urls <n>` as `<run>/urls.txt` and use those URLs in every case. Read and check data
with `slot.sh sql`, not the `*_local_db` MCP. After editing a slot env file, run
`slot.sh restart <n> <service ...>`.

**local-host:** Follow `CONTEXT.md` → local-host: run `bun install`, ask before running
migrations, check the ports, and start only the apps the cases need in the background,
logging to `<run>/server-<app>.log`. Wait until the port answers.

**Dev or UAT:** ask the user for the base URL and which commit is deployed there. If they do
not know, write "deployed commit unknown" in the report. Do not assume the PR is deployed.

## Step 3 — Learn where to test, not how it was built

Read the code at the base branch with `git -C <repo> show origin/<baseRefName>:<path>`: the
pages, the endpoints, request DTOs, required headers (see `CONTEXT.md` → API basics and data
access), and the data a case needs. `git diff --stat` is fine for finding which pages and
endpoints changed. Do not read the diff itself. This is a black-box test, and knowing the
code makes you test what was built instead of what was asked.

Find the test data you need: which organization, merchant and records to use. Read it with
the read-only database access method for your environment in `CONTEXT.md`.

## Step 4 — Grill the requirement into test cases

Invoke `grilling`. Do not invoke `grill-me` (it sets
`disable-model-invocation: true`) or `domain-modeling` (it writes files into the repo).

Grill until each acceptance criterion has at least one test case with a clear expected
result. Cover the happy path, the edge cases on the card, invalid input, and permissions
when the card touches them. When the card, the comments and the PR description disagree,
the user decides.

Before writing cases that create a shipment through WeFast, read `CONTEXT.md` → Local
test-only setup → WeFast UAT: only `FlashExpressA` works. Use a carrier or route mapped to
`FlashExpressA`. Other carriers are shared-environment limits: put them out of scope or mark
them blocked/not run instead of writing a failing expected result.

When the user confirms, write `spec.md` in the card's evidence folder (see `CONTEXT.md` →
Workspace layout):

```markdown
# <customTaskId> <task name>

<ClickUp task url> · PR: <PR url or "none">

## Acceptance criteria
- AC1: <one testable statement> (source: card description / subtask <ID> / comment by <name> / grilling)

## Test cases
| ID | Test | AC | Channel | Parallel group | Precondition and data | Steps | Expected result |
|---|---|---|---|---|---|---|---|
| TC1 | Carrier is locked in bulk edit | AC1 | browser | A | merchant 001000028, 1 draft order | 1. Open /orders 2. Click Bulk edit | Carrier column shows a disabled dropdown |
| TC2 | API rejects a carrier change | AC1 | API | B | same merchant | POST /api/v1/... body {...} | 400, message "..." |

## Out of scope
- ...

## Decisions from grilling
- <question> → <answer>
```

`Test` is the case title: what the case checks, in a few words, written so a reader who has
not seen the card understands it.

`Parallel group` is a lane letter (`A` through `F`) or `serial`. Cases in the same group
run one after another in table order; different groups run at the same time; `serial` cases
run alone after every group finishes. Use at most one group per available Playwright MCP
server (default 6: `A`–`F`).

- Put cases in the same group when they touch the same mutable data or state (merchant, org,
  record IDs, settings, carrier route, account permissions), when one depends on another's
  result, or when both use a shared external service with limits (for example creating
  shipments through WeFast UAT).
- Cases that change app-wide state (feature flags, stopping a service, editing a route) are
  `serial`.
- Balance groups by estimated work, not by TC number: validation-only cases are light;
  cases with calculate/compare, dialogs, multiple screenshots or forced failures are
  medium or heavy. Spread heavy cases across groups so no group has many more steps than
  the others. Read-only cases that touch no shared mutable state can go in different groups
  to balance the work. Keep dependent cases in order inside their group.
- On dev or UAT, with T3 preview, or when only one Playwright server is available, still
  record the groups but Step 5 runs sequentially in table order.

Show the path and the test case table. This is the plan for the next step.

The AC list stays between you and the user; Step 7 never posts it. Test case titles and
steps end up in video chapters and in the posted report, so they must not name an AC ID.

## Step 5 — Run the test cases

On dev or UAT, or on local with a shared DB host from Step 2, ask before each case that
creates, changes or deletes a record. On local with a local DB, go ahead.

**Parallel lanes.** Use lanes only when all of these hold: the environment is `local-docker`
or `local-host`, the spec has cases in at least two non-`serial` groups, at least two
Playwright MCP servers are available (`playwright`, `playwright2`, ...), and the session
has a subagent tool. Otherwise run every case sequentially in spec order with the procedure
below.

When running lanes:

1. Write `<run>/lane-<group>-brief.md` for each non-empty group: copy its rows from `spec.md`
   (ID, Test, AC, Channel, Precondition and data, Steps, Expected result), the environment
   URLs, the account, and any case-specific setup note from `spec.md` Decisions. Then spawn
   one subagent per non-empty group at the same time, in one message or tool turn. Give each
   subagent: its group letter, assigned TC IDs, `<run>`, brief path, environment, and its
   Playwright server name: group `A` → `playwright`, `B` → `playwright2`, ..., `F` →
   `playwright6`. If the harness has lane agents that allow only that server's tools (in
   OpenCode: `pw-lane-1` through `pw-lane-6`), use them; otherwise use the general subagent
   and tell it to use only its assigned server. Tell it to read
   `/Users/zack/.agents/skills/test-with-clickup/references/lane-worker.md`, its lane brief,
   and the workspace `CONTEXT.md` once. Tell it to start recording the first case
   immediately after sign-in and the viewport check, and not to explore the app outside a
   case recording. Lane workers run their cases one after another and write
   `<run>/lane-<group>.md`.
2. Wait for every lane subagent to finish. Do not use any Playwright server while lanes
   run. If a lane finishes without its result file, or a case has no result row, mark its
   unfinished cases `⚠️ blocked`.
3. After all lanes finish, run `serial` cases one by one in spec order with the procedure
   below, using the default `playwright` server.
4. In Step 6, merge the lane result rows and serial results in spec order.

Each lane worker writes only its own evidence files, `.auth/lane-<group>.json`, and
`trace/lane-<group>/`, so lanes do not overwrite each other's files.

**Sign-in.** On local (`local-host` and `local-docker`), sign in yourself with the local test
account in `CONTEXT.md` → Local test accounts. Open the app with `browser_navigate`; on a
login page, fill the email and password from that table and submit. Never type the password
into commands, chat, saved logs, reports or comments. On dev or UAT, never type a password or
a token: ask the user to sign in in the Playwright browser window and to reply when done. The
profile from `--user-data-dir` keeps the session for later runs. When a later API case needs
the same session, save it with `browser_storage_state` to
`<run>/.auth/storage-state.json` (lane workers use `<run>/.auth/lane-<group>.json`) and pass
that file to `evidence.py --storage-state`. Never show, upload or copy this file. Do not save
a login request as case evidence; if a network log includes one, redact it before publishing.

**Browser case.** Before the first browser case of a lane or of the main/serial phase, check
the viewport with `browser_evaluate` and `() => [innerWidth, innerHeight]`. If it is not
`[1600, 900]`, the MCP is running without `--viewport-size 1600x900`. Give the user the
command from Prerequisites (after `claude mcp remove playwright -s user`) and ask them to
restart the session. If they want to go on anyway, use the measured size, rounded down to
even numbers, as the video `size` below.

For each case:

1. `browser_start_video` with `filename: <run>/<TC>.webm` and
   `size: {width: 1600, height: 900}`. In the first browser case of this lane or phase only,
   call `browser_start_tracing` right after it, never before. Then `browser_video_show_actions`,
   then `browser_video_chapter` with the case ID and its title. Call these one at a time, not in
   parallel: a parallel start and stop can race and lose the video.
   Video and trace share one screencast per page, and the first one to start sets its frame
   size. A trace started first fixes it at 800x450, so the page fills only the top-left
   quarter of a 1600x900 video. Without `size` the video is only 800 px wide, and a size that
   does not match the viewport leaves grey bars. A tab opened during a case starts video and
   trace at the same time, so its `<TC>-1.webm` may still come out quarter size. Check it.
2. Do the steps. Use `browser_snapshot` to find elements.
3. `browser_take_screenshot` with `filename: <run>/<TC>-<NN>-<what it shows>.png` and
   `scale: "css"` at each point the expected result checks. Always take one of the final state.
4. `browser_network_requests` with `filter` set to the API path and
   `filename: <run>/<TC>-network.txt`. For each call that matters,
   `browser_network_request` with `filename: <run>/<TC>-req-<n>.txt`.
5. `browser_console_messages` with `level: "error"` and `filename: <run>/<TC>-console.txt`.
6. `browser_stop_video`.
7. Run `python3 ~/.agents/skills/test-with-clickup/evidence.py redact <run>/<TC>-network.txt <run>/<TC>-req-*.txt <run>/<TC>-console.txt`.

After the last browser case of a lane or phase, call `browser_stop_tracing`, move the trace
files it reports into `<run>/trace/lane-<group>/` (lane worker) or `<run>/trace/main/` (main
agent), then call `browser_close` on that server. A trace holds unredacted cookies and
headers. It stays on this machine.

**API case.**

```bash
python3 ~/.agents/skills/test-with-clickup/evidence.py call <run>/<TC>-api.txt POST <base URL>/api/v1/... \
  -H 'x-organization-slug: <slug>' -H 'x-merchant-no: <merchant no>' \
  -d '{"field":"value"}' --storage-state <run>/.auth/storage-state.json
```

Use the base URL and headers for your environment from `CONTEXT.md` → API basics and data
access. On `local-docker`, use the slot's URL from `<run>/urls.txt`. One call per file. For a
case with several calls, number them: `<TC>-api-1.txt`, `<TC>-api-2.txt`.

**DB check.** When the expected result is a stored value, run the read-only `SELECT` for
your environment from `CONTEXT.md` → API basics and data access. Save the query and its rows
to `<run>/<TC>-db.txt`.

**Result of a case.** Compare what happened with the expected result in the spec, and mark it:

| Result | When |
|---|---|
| ✅ pass | Actual matches expected, **and** the evidence files exist (`ls` them) |
| ❌ fail | Actual differs from expected. Write both down |
| ⚠️ blocked | The case could not finish: missing data, app error before the step, no access |
| ⏭ not run | Out of time or skipped by the user |

Known shared-environment limits in `CONTEXT.md` (for example WeFast UAT accepting only
`FlashExpressA`, or duplicate `custom_shipment_id` because `NODE_ENV=local` was not set) are
setup problems, not `❌ fail`: fix the setup and rerun. If the case still cannot finish, mark
it `⚠️ blocked`.

A case with no evidence file is `⚠️ blocked`, never `✅ pass`. Do not change the expected
result to match what the app did. If the expected result now looks wrong, ask the user.

This skill tests; it does not fix. When a case fails, do not edit code in the worktree.

## Step 6 — Report

Write `<run>/report.md` in Thai and show it in chat.
Link every evidence file with a path relative to the report.

1. **Summary** — one line: cases passed out of total, the environment, the commit SHA,
   the PR link, the card link.
2. **Acceptance criteria** — one row per AC: its cases and a result. An AC is ✅ only if all
   its cases pass.
3. **Test cases** — `ID | Test | AC | Channel | Expected result | Result | Actual result | Evidence`.
   Copy `Test` and the expected result from `spec.md`, so a reader sees what each case
   checks. Keep these column names in English: `evidence.py html` finds the columns by name.
   If lanes ran, merge the rows from `<run>/lane-<group>.md` with the serial results in spec
   order; do not add the lane column to the report table. For a re-test or benchmark, include
   the lane start/end times from the lane files in a timing section of the report.
4. **Bugs found** — for each failed case: steps to reproduce, expected, actual, evidence.
5. **Not tested** — blocked and not-run cases and why, and anything left out of scope.

**HTML report.** After `report.md` is shown, ask one `AskUserQuestion`: create
`report.html` to read the report in a browser, or not. Ask every run; an answer from an
earlier run does not count. If the user says yes:

```bash
python3 ~/.agents/skills/test-with-clickup/evidence.py html <run>
open <run>/report.html
```

The page shows `report.md` with colored results, then one card per test case with its
result, title, expected and actual result (from the Test cases table), and its videos, screenshots
and logs, grouped by the file name prefix before the first `-` (`TC1-…`, `TC10a-…` goes to
`TC10`, `TC_MLZ4402_001-…`). Logs over 50 KB and other files, such as `.xlsx`, are links,
not inlined. It points at the
files with relative paths, so it works only inside the run folder. If `report.md` changes
later, run the command again.

## Step 7 — Publish

Nothing leaves this machine unless the user says yes in this step. A request made earlier
in the session does not count; ask again here.

1. After the report is shown, ask one `AskUserQuestion`, multi-select: upload to the ClickUp
   card, comment on the PR, or neither. "Neither" is the default. If the user picks neither,
   stop here and go to Step 8.
2. Write `<run>/publish.md`, the text that gets posted. The ClickUp card and the PR do not
   show the AC list, so a reader there could not follow AC IDs. Build it from `report.md`:
   - Drop section 2 (Acceptance criteria) and the `AC` column of the test case table.
   - In "Bugs found", write the expected result as the requirement itself. When it comes
     from the card, say "ไม่ตรงกับ requirement ในการ์ด" and name the place if it helps
     (the description, subtask `<ID>`, or a comment). When it comes from grilling, say
     "ไม่ตรงกับ requirement ที่ตกลงกัน" instead. Do not claim the card says something
     it does not.
   - Do not name an AC ID or the words "acceptance criteria" anywhere.

   `report.md` stays as it is, for chat and for this machine.
3. For each place the user picked, show the draft comment and the exact list of files that
   will be uploaded. Post only after the user says yes to that draft. A yes for ClickUp is
   not a yes for the PR.

Before any upload, check that no secret got past the redaction:

```bash
grep -rniE 'session_token=[^<]|bearer [a-z0-9]|cookie: [^<]|[?&][a-z_-]*(token|key|signature|password|passwd|pwd)=[^<]' <run> --include='*.txt' --include='*.md'
```

Any hit stops publishing. Redact that line by hand, run the check again, and tell the user
which file it was in.

Then check that no AC reference is left in what gets posted:

```bash
grep -niE '\bAC[0-9]+\b|acceptance criteri' <run>/publish.md
```

Any hit stops publishing too. Rewrite that part as step 2 above says, and run the check
again.

**ClickUp comment.** Upload each evidence file with `clickup_upload_attachment`, `file_path`
set to the file and `task_id` set to the raw task ID. Upload the videos, the screenshots and
the redacted `.txt` logs. Never upload `trace/`, `.auth/`, `lane-*.md`, the server logs,
`spec.md`, `report.md` or `report.html`. Then post `publish.md` as one comment with `clickup_create_task_comment`. If an upload fails, say which file
and why, and leave it out of the comment.

**PR comment.** `gh` cannot attach files to a comment. Post the report with
`gh pr comment <number> --repo Zimpligital/<repo> --body-file <run>/publish.md`, and point
to the ClickUp card for the videos and screenshots.

## Step 8 — Clean up

First stop the browser processes and release the browser profiles used by this run:

```bash
python3 ~/.agents/skills/test-with-clickup/pw-cleanup.py
```

It kills the Playwright MCP server processes and Chromium processes for this workspace and
removes their `.playwright-profile*.claim` files. After this, Playwright tools are
unavailable in this session until it is reloaded or restarted. If another test session in
the same workspace uses the same harness, its browser shares these servers; wait until that
session finishes before running cleanup.

Then clean up as `CONTEXT.md` → Cleanup describes: on `local-host`, stop the servers this run
started; on `local-docker`, save each app's logs and run `slot.sh down <n>`, stopping only
the slot this run claimed, and offer `slot.sh prune` if Docker is short of disk. Restore any
temporary slot DB change made for `FlashExpressA`. The worktree `.env` change for
`NODE_ENV=local` is untracked and stays with the worktree.

Ask before removing the worktree with `git -C <repo> worktree remove <path>`; the user may
want to test the next commit there. The other repo's `slot-<n>` worktree can stay: the next
run in that slot checks it out again. Keep the evidence folder.
