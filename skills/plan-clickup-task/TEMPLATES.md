# Templates

All of these are written in Thai (see Language in `SKILL.md`). Keep code, IDs, endpoint
and type names as they are.

## Spec

Path: `specs/<ID>/spec.md` in the workspace (`CONTEXT.md` → Workspace layout). This local
file is the copy agents read. The copy uploaded to the card is for people.

**Versions.** `spec-clickup-task` and `plan-clickup-task` both write this file and upload
it, so they number it the same way:

- When you write or change the spec, the header's `<N>` is one more than the highest of
  the old header's version and the `.v<N>` of attachments named `*-<ID>-*.v*.md`. If
  neither exists, it is 1.
- The upload is named `<YYYY-MM-DD>-<ID>-<slug>.v<N>.md`, with the header's `<N>`. Reuse
  the slug of the newest `*-<ID>-*.v*.md` attachment. If there is none, make a kebab-case
  English slug of about four words from the card name.
- If an attachment with the header's `.v<N>` already exists, the spec has not changed since
  that upload. Skip the upload and link that attachment.

Write it from what the grill settled; this is synthesis, not a new interview. Name
behaviours, modules, interfaces, types, schema and API contracts in the repo's
`CONTEXT.md` (domain glossary) vocabulary. Leave file paths and code snippets out, because they go stale.
The one exception is a trimmed snippet from a prototype that pins a decision better than
prose; mark it as from the prototype.

```markdown
# <ID> <ชื่อ card>

> parent: <card url> · spec v<N> · <YYYY-MM-DD>

## ปัญหา (Problem Statement)
ปัญหาจากมุมของผู้ใช้

## ทางแก้ (Solution)
ทางแก้จากมุมของผู้ใช้

## User Stories
1. ในฐานะ <actor> ฉันต้องการ <feature> เพื่อ <benefit>
<!-- a LONG list that covers every aspect of the feature -->

## Implementation Decisions
- module ที่สร้างหรือแก้ และ interface ของมัน
- schema, API contract, การตัดสินใจเชิง architecture
- คำตอบทางเทคนิคที่ได้จาก grill

## Testing Decisions
- test ที่ดีทดสอบพฤติกรรมผ่าน interface ไม่ใช่ implementation
- seam ที่ตกลงกันที่ Gate 2: <seam> — tdd เขียน test ที่ seam เหล่านี้เท่านั้น
- module ที่จะถูก test
- prior art: test แบบเดียวกันที่มีอยู่แล้วใน repo

## Acceptance criteria
- AC1: <ข้อที่ตรวจได้ด้วยตัวเอง> (PM §<หัวข้อใน card>)
- AC2: ...

## Out of Scope

## รอ PM ตัดสิน
- <คำถาม> — slice ที่รอ: <slice>

## Further Notes
<!-- prototype verdicts, research notes, links, "Drift handled" lines -->

Grill files:
- logizlab: CONTEXT.md (patch: specs/<ID>/grill-logizlab.patch)
- my-logiz: docs/adr/0002-<name>.md
```

`spec-clickup-task` writes a spec before any slice exists, so its `slice ที่รอ` is `-`.

**Grill files** lists the files the grill changed in each repo. They stay uncommitted until
a building session commits them.

- When the grill wrote into a scratchpad worktree, save only the listed files before the
  worktree is removed:
  1. `git -C <worktree> add -N -- <listed files>`
  2. `git -C <worktree> diff --binary -- <listed files> > specs/<ID>/grill-<repo>.patch` (workspace `specs/` folder from `CONTEXT.md` → Workspace layout)
  3. Check that every listed file has a `diff --git` line in the patch.
  4. Run `git -C <worktree> status --porcelain`. If it shows a file outside the list, such
     as prototype output, show it and ask before going on.
  5. Remove the worktree with `git -C <repo> worktree remove --force <worktree>`.

  Name the patch on that repo's line.
- The session that commits them applies a patch right after it gets onto its branch. If
  `git -C <repo> apply --check <patch>` passes, run `git -C <repo> apply <patch>`. If
  `git -C <repo> apply --reverse --check <patch>` passes instead, an earlier session
  already applied it, so skip it. If both fail, show the errors and ask.

Every AC can be checked on its own and points back to the part of the card it comes from.

## Breakdown

Path: `specs/<ID>/breakdown.md` in the workspace (`CONTEXT.md` → Workspace layout). Local
only. `SKILL.md` Steps 8–9 say when to write it and fill it in.

```markdown
# <ID> breakdown

| # | slice | ขึ้นกับ | repo / layer | AC | สถานะ | raw id | custom id |
|---|---|---|---|---|---|---|---|
| 01 | <ชื่อ> | - | logizlab / core-api | AC1, AC2 | publish | | |
| 02 | <ชื่อ> | 01 | my-logiz / merchant-app | AC3 | รอ PM | | |
| 03 | <ชื่อ subtask เดิมของ PM> | 01 | my-logiz / merchant-app | AC4 | mapped | <raw> | MLZ-CCCC |

## Grill files
- logizlab: CONTEXT.md
- my-logiz: docs/adr/0002-<name>.md
```

`สถานะ` is `publish` (create it), `รอ PM` (held back until the PM answers) or `mapped` (a
subtask that already existed on the card).

## Subtask

Name: follow the prefix style of the card's existing subtasks (`[LogizLab]`,
`[MyLogiz][BE]`, `[PG][Merchant]`). If there are none, use
`[<Repo>][<BE|FE>] <slice title>`.

`markdown_content`:

```markdown
**Spec:** [<file name>](<attachment url>) (ใช้ไฟล์เวอร์ชันล่าสุด) · parent: <parent ID>
**ขึ้นกับ:** MLZ-AAAA · MLZ-BBBB
**Repo:** logizlab · my-logiz

### เป้าหมาย
<พฤติกรรมแบบ end-to-end ที่ slice นี้ทำให้ใช้ได้ มองจากมุมผู้ใช้>

### ขอบเขต
<พฤติกรรม, interface, type, endpoint, ศัพท์ใน domain>

### QA
- [ ] AC3: <ข้อความเดียวกับใน spec>

_plan-clickup-task · <parent ID> · slice 02_
```

- When nothing blocks the slice, write `**ขึ้นกับ:** ไม่มี — เริ่มได้เลย`.
- The subtask is the contract that a fresh session builds from, and it may wait days on
  the card. Write behaviours and interfaces, so it still holds after files move.
- The last line marks the subtask as written by this skill.

## Pointer comment

For a `mapped` subtask, whose own text stays as the PM wrote it. Post it as comment blocks
(see `CLICKUP.md` → Writing). It carries the same lines the Subtask template adds:

```text
**Spec:** <file name> (link) · parent: <parent ID>
**ขึ้นกับ:** MLZ-AAAA
**Repo:** my-logiz
QA
- AC4: <ข้อความเดียวกับใน spec>
_plan-clickup-task · <parent ID> · slice 03_
```

## Manifest comment

Format: `CLICKUP.md` → "Manifest comment".
