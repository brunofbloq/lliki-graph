# Repository Rules and Protected Paths

## Protected or Sensitive Paths

`AGENTS.md` defines the stable, project-neutral agent contract. Keep project
knowledge in `wiki/`. The rules in [[wiki-rules|Wiki Rules]] are lliki-managed.
Keep manual index edits outside generated regions; `lliki index` regenerates them.

## Modification Procedures

For new work, start at [[wiki-index|Wiki Index]] and follow the relevant folder
index. When resuming, read `wiki/tasks/scratchpad.md` first and verify any
active task snapshot against current files. Use `lliki` when available for
mechanical inspection and validation; `lliki doctor` checks wiki structure.

## Repository Structure and Ownership

The working tree contains `lliki_graph/` (Python package), `test/` (tests and
support files), `.github/workflows/` (automation) and `pyproject.toml` (package
configuration). See [[docs/project-overview|Project Overview]] for the difference
between this tree and HEAD. Code ownership and approval requirements are unknown.

## Prohibited Changes

Do not use the scratchpad as a durable record or store transcripts or copied
task specifications there. Additional project-specific restrictions on source
or workflow edits need validation.

## Evidence

- `AGENTS.md` and `wiki/wiki-rules.md`: navigation, handover and generated content.
- `pyproject.toml` and the working-tree directories listed above: repository layout.
