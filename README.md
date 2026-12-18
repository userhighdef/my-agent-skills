# my-agent-skills

A collection of my agent skills for working with ClickUp cards.

## Skills

| Skill | Purpose |
|---|---|
| `implement-clickup-task` | Implement a ClickUp task, then optionally commit and open a PR. |
| `plan-clickup-task` | Plan a ClickUp card, write a spec, and split it into subtasks before coding. |
| `spec-clickup-task` | Turn a ClickUp card or idea into a spec, without code or subtasks. |
| `review-with-clickup` | Review a branch or PR against its ClickUp card. |
| `test-with-clickup` | Manually test a PR or branch against its ClickUp card and produce evidence. |

## Layout

Each skill lives under `skills/<name>/` with a `SKILL.md`.

## Related files

Project-specific facts such as repositories, workspace paths, branch/commit/PR convention,
local test setup, and local accounts are kept outside the skills in the workspace
`CONTEXT.md` (`/Users/zack/my-logiz-lab/CONTEXT.md`). The skills point there instead of
duplicating those facts.
