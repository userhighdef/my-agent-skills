#!/usr/bin/env python3
"""Stop Playwright MCP servers and Chromium for this workspace and release profile claims.

  pw-cleanup.py [--dry-run] [--lab-dir DIR]
"""

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path


def list_processes():
    out = subprocess.run(
        ["ps", "-axww", "-o", "pid=,ppid=,command="],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    processes = {}
    for line in out.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) < 2:
            continue
        pid, ppid = int(parts[0]), int(parts[1])
        processes[pid] = (ppid, parts[2] if len(parts) == 3 else "")
    return processes


def ancestors(pid, processes):
    seen = set()
    while pid in processes and pid not in seen:
        seen.add(pid)
        pid = processes[pid][0]
        if pid <= 1:
            break
    return seen


def descendants(roots, processes):
    children = {}
    for pid, (ppid, _) in processes.items():
        children.setdefault(ppid, []).append(pid)
    result = set()
    stack = list(roots)
    while stack:
        pid = stack.pop()
        if pid in result:
            continue
        result.add(pid)
        stack.extend(children.get(pid, []))
    return result


def pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def short(command, limit=130):
    return command if len(command) <= limit else command[: limit - 3] + "..."


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--lab-dir")
    args = parser.parse_args()

    raw_lab_dir = (
        args.lab_dir
        or os.environ.get("TWC_LAB_DIR")
        or os.environ.get("CLAUDE_PROJECT_DIR")
        or os.getcwd()
    )
    lab_dir = Path(os.path.abspath(raw_lab_dir))
    output_dir = Path(
        os.path.abspath(
            os.environ.get("TWC_OUTPUT_DIR") or lab_dir / "test-evidence" / "_playwright"
        )
    )
    output_marker = f"--output-dir {output_dir}"
    profile_prefix = f"--user-data-dir {lab_dir}/.playwright-profile"
    profile_eq_prefix = f"--user-data-dir={lab_dir}/.playwright-profile"

    processes = list_processes()
    own = ancestors(os.getpid(), processes) | {os.getpid()}

    def is_mcp(command):
        return (
            "@playwright/mcp" in command or "playwright-mcp" in command
        ) and (
            output_marker in command
            or profile_prefix in command
            or profile_eq_prefix in command
        )

    def is_profile_chrome(command):
        return (
            "--user-data-dir=" in command or "--user-data-dir " in command
        ) and (profile_eq_prefix in command or profile_prefix in command)

    candidates = {
        pid
        for pid, (_, command) in processes.items()
        if pid not in own and (is_mcp(command) or is_profile_chrome(command))
    }
    roots = sorted(pid for pid in candidates if processes[pid][0] not in candidates)

    # In OpenCode the workspace servers are shared by its sessions and owned by the
    # OpenCode service; in Claude Code and T3 they are children of the current app process.
    # Do not fall back to another harness's servers when running inside OpenCode.
    own_roots = [pid for pid in roots if processes[pid][0] in own]
    opencode_roots = [
        pid
        for pid in roots
        if "opencode" in processes.get(processes[pid][0], (0, ""))[1].lower()
    ]
    in_opencode = bool(os.environ.get("OPENCODE_SESSION_ID")) or any(
        "opencode" in processes.get(pid, (0, ""))[1].lower() for pid in own
    )
    if in_opencode:
        selected = opencode_roots
    elif own_roots:
        selected = own_roots
    else:
        selected = [
            pid
            for pid in roots
            if "opencode"
            not in processes.get(processes[pid][0], (0, ""))[1].lower()
        ] or roots
    kill_set = descendants(selected, processes) - own

    release_claims = []
    for claim in sorted(lab_dir.glob(".playwright-profile*.claim")):
        try:
            target = int(os.readlink(claim))
        except (OSError, ValueError):
            target = None
        if target in kill_set or target is None or not pid_alive(target):
            release_claims.append((claim, target))

    if not kill_set and not release_claims:
        print(f"No Playwright MCP processes or stale profile claims for {lab_dir}.")
        return 0

    for pid in sorted(kill_set):
        action = "Would stop" if args.dry_run else "Stopping"
        print(f"{action} PID {pid}: {short(processes[pid][1])}")
    for claim, target in release_claims:
        action = "Would release" if args.dry_run else "Releasing"
        print(f"{action} {claim.name} (PID {target if target is not None else 'unknown'})")

    if args.dry_run:
        return 0

    for pid in sorted(kill_set):
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        except PermissionError as error:
            print(f"Cannot stop PID {pid}: {error}", file=sys.stderr)

    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and any(pid_alive(pid) for pid in kill_set):
        time.sleep(0.1)

    for pid in sorted(kill_set):
        if pid_alive(pid):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except PermissionError as error:
                print(f"Cannot kill PID {pid}: {error}", file=sys.stderr)

    for claim, _ in release_claims:
        try:
            claim.unlink()
        except FileNotFoundError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
