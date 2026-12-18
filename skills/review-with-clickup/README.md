# review-with-clickup

A [Claude Code](https://claude.com/claude-code) skill that reviews a pull request against
its ClickUp card.

It reads the card in full (task, subtasks, comment threads, attachments), interviews you
until the acceptance criteria are clear, and only then reads the diff. Then it runs three
reviews and reports each acceptance criterion as met, not met, or unclear, with
`file:line` evidence. The third review finds code that is more complex than it needs to
be and shows the simpler code to write instead.

## Usage

```
/review-with-clickup https://github.com/<owner>/<repo>/pull/1813
/review-with-clickup 1813
/review-with-clickup ABC-123
/review-with-clickup https://app.clickup.com/t/86a1x2y3z
```

A PR is enough. The skill finds the ClickUp card from the PR body, the branch name
(`ABC-123/...`) or the title.

## Flow

0. Ask where the result goes: chat only, or chat and a review on the PR.
1. Read the ClickUp card in full, and rename the session to `Review ABC-123 <task name>`.
2. Find the repo, the PR and the diff range, and confirm them with you.
3. Read the existing code on the base branch — not the diff.
4. Grill you on the requirement (`grilling`) and write the agreed
   acceptance criteria to a spec file.
5. Standards and spec review (`code-review`).
6. Bug review (the built-in `code-review` skill).
7. Complexity review: a read-only sub-agent looks for code to delete, reuse, merge, split
   or flatten, and gives the simpler code for each finding. These findings are advice and
   never change the verdict.
8. Report in chat.
9. Post one PR review, with each finding as an inline comment on its line. A complexity
   fix that swaps exactly the commented lines is posted as a GitHub suggestion, so it can
   be applied with one click. Findings on lines outside the diff go in the review body.
   Nothing is posted until you approve the draft. The acceptance criteria stay private:
   the review never names an AC ID and says only that the code does not match the card's
   requirement.

## Requirements

- Claude Code, with its built-in `code-review` skill.
- The [mattpocock-skills](https://github.com/mattpocock/skills) plugin, for `grilling` and
  `code-review`.
- A ClickUp MCP server that provides the `clickup_*` tools.
- The GitHub CLI (`gh`), logged in.

## Install

```bash
git clone https://github.com/userhighdef/skill-review-with-clickup ~/.claude/skills/review-with-clickup
```

## Credits

The complexity review adapts ideas from
[ponytail](https://github.com/dietrichgebert/ponytail) (MIT).
