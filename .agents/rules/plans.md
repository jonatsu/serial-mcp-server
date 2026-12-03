---
paths:
  - "docs/plans/**"
  - "docs/design/**"
  - "docs/roadmap.md"
---

# Plans, designs, and the roadmap

- Close a finished plan in one commit: move its open follow-ups into `docs/roadmap.md`, set its status line, and\
  `git mv` the plan into `docs/plans/archive/`, fixing its relative links and every link to it.
- A design lives in `docs/design/` for good and stays true to the code: when a change alters what a design says, update\
  the design in the same commit. Never archive a design.
- Place a new roadmap item by the priority rule at the top of `docs/roadmap.md`, and remove an item in the commit that\
  lands its fix, with the CHANGELOG entry.
