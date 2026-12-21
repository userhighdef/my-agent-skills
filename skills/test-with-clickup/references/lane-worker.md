# Lane worker instructions

The main agent gives you a lane letter, the test case IDs assigned to it, the run folder
`<run>`, the brief path, the environment, and the Playwright MCP server name for the lane
(`playwright` for lane A, `playwright2` for lane B, ..., `playwright6` for lane F). You run
only those test cases, one after another, and write their results and evidence.

## Read first

1. Your lane brief `<run>/lane-<X>-brief.md` (assigned cases, URLs, account, setup notes).
2. The workspace `CONTEXT.md` for accounts, URLs, API headers, and DB access.
3. `<run>/urls.txt` on local-docker, for the app URLs.

Read each file once. Do not re-read the full spec or skill files unless something is missing
from the brief.

## Rules

- Use browser tools only from your assigned server:
  - OpenCode Code Mode: `tools.<server>.browser_*`
  - Claude Code / direct tools: `mcp__<server>__browser_*`
  Never call browser tools from another Playwright server, even if one looks idle.
- Write only inside `<run>`: evidence files whose names start with your assigned `<TC>`
  IDs, `<run>/.auth/lane-<X>.json`, `<run>/trace/lane-<X>/`, and `<run>/lane-<X>.md`.
  Do not edit `report.md`, `publish.md`, `spec.md`, or any repo file.
- Never print, copy, or upload passwords, tokens, storage state, or traces.
- **No exploration outside a case recording.** Sign-in and the one viewport check are the
  only browser actions allowed before the first case's video starts. Do not click around,
  take exploratory screenshots, run `evaluate`/`run_code_unsafe`, or pretest flows before
  recording. Start the first case's video and tracing as soon as you are signed in and the
  viewport check passes.
- If a case needs a forced API failure (for example `inter/calculate` returning 500), mock
  it on your own lane's page with `browser_run_code_unsafe` (`page.route('**/inter/calculate',
  route => route.fulfill({status: 500, contentType: 'application/json',
  body: JSON.stringify({message: 'forced failure for retry test'})}))`) before the action
  that calls it. Do not stop shared services from a lane.
- Do not run `pw-cleanup.py`; the main agent cleans up at Step 8.

## Browser cases

If the lane has no browser cases, skip this section and just run the API/DB cases.

1. Sign in with the local account in `CONTEXT.md` when the app shows a login page. If the
   profile is already signed in as the wrong account, sign out and sign in with the account
   the brief names. Keep sign-in to the minimum calls needed. Never type the password into
   commands, logs, or reports.
2. Before your first browser case, check the viewport with `browser_evaluate` and
   `() => [innerWidth, innerHeight]`. It must be `[1600, 900]`. If it is not, mark your
   browser cases `⚠️ blocked` and stop; do not try to change the MCP config.
3. For each browser case, using your assigned server:
   - `browser_start_video` with `filename: <run>/<TC>.webm` and
     `size: {width: 1600, height: 900}`. In the first browser case of this lane only, call
     `browser_start_tracing` right after it, never before. Call `browser_video_show_actions`
     then `browser_video_chapter` with the case ID and title, one call at a time.
   - Do the steps from the brief. Work efficiently:
     - Use `browser_fill_form` to fill several fields in one call.
     - Use `browser_find` or a targeted `browser_snapshot` instead of repeating full
       snapshots; reuse element refs while the page has not changed.
     - Avoid polling loops with `browser_wait_for`; wait for specific text or an element.
     - Batch mechanical actions in one `execute` call where safe (for example fill several
       fields, click calculate, wait for the result), while keeping video/tracing/chapter
       order and the required evidence.
   - `browser_take_screenshot` with `filename: <run>/<TC>-<NN>-<what it shows>.png` and
     `scale: "css"` at each point the expected result checks, and always for the final state.
     Do not take extra screenshots beyond those check points and the final state.
   - `browser_network_requests` with `filter` set to the API path and
     `filename: <run>/<TC>-network.txt` once at the end. For each call that matters,
     `browser_network_request` with `filename: <run>/<TC>-req-<n>.txt`.
   - `browser_console_messages` with `level: "error"` and
     `filename: <run>/<TC>-console.txt` once at the end.
   - `browser_stop_video`.
   - Run one redact command:
     `python3 ~/.agents/skills/test-with-clickup/evidence.py redact <run>/<TC>-network.txt <run>/<TC>-req-*.txt <run>/<TC>-console.txt`.
4. When a later API case in this lane needs the browser session, save it with
   `browser_storage_state` to `<run>/.auth/lane-<X>.json` and pass that file to
   `evidence.py --storage-state`. Never show or upload that file.

## API and DB cases

- API cases: run `python3 ~/.agents/skills/test-with-clickup/evidence.py call ...` as
  Step 5 shows. Use the base URL for the environment and the slot URLs in `<run>/urls.txt`.
- DB checks: run the read-only query from `CONTEXT.md` and save the query and rows to
  `<run>/<TC>-db.txt`.

## Result of each case

Compare actual with the spec's expected result and use the same labels as the skill:
`✅ pass`, `❌ fail`, `⚠️ blocked`, `⏭ not run`. A case with no evidence file is
`⚠️ blocked`, never `✅ pass`. Do not change the expected result to match what the app did.
This skill tests only; do not edit code in the worktree.

Write the lane result file `<run>/lane-<X>.md` as you finish, and make sure it exists before
you return:

```markdown
# Lane <X> results

| ID | Result | Actual result | Evidence |
|---|---|---|---|
| TC3 | ✅ pass | ... | [video](TC3.webm) · [screenshot](TC3-01-foo.png) · [network](TC3-network.txt) · [console](TC3-console.txt) |
```

Keep every row on one line and link evidence with paths relative to `<run>`.

## Timing

When you start the lane and when you finish, run `date '+%Y-%m-%d %H:%M:%S'` and add a
`## Timing` section to `<run>/lane-<X>.md`:

```markdown
## Timing
- Start: <time>
- End: <time>
```

## Finish the lane

If the lane had browser cases, after the last one call `browser_stop_tracing`, move the trace
files it reports into `<run>/trace/lane-<X>/`, then call `browser_close` on your server.
Return a short summary: cases run, pass/fail/blocked counts, and anything the main agent
must know.
