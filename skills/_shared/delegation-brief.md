# Brief for a subagent in a cleanup run

A cleanup run (`am-update`, `am-docs-audit`, `prune`, `traverse`) is split into subagent jobs. The main session orchestrates; a subagent does one job and returns one answer.

## Who runs where

| Work | Runs in | Model |
|---|---|---|
| scripts, status lines, commits, final decisions | main session | — |
| mechanical comparison with a fixed answer format: does the fact still hold, does the path exist, is the fact repeated | subagent, read-only | light (`model: "haiku"`) |
| architecture drift, fixes, anything where a wrong answer costs a revert | subagent | default (no `model` argument) |
| verification of somebody else's edit | separate subagent, never the author | default |

Light is not a saving on everything. Give it to haiku only when the answer can be checked by eye: a table, a yes/no, a path.

## Brief rules

1. **One job per subagent.** One group of repos, one service, one batch of documents. Never "audit everything".
2. **Self-sufficient.** The subagent starts with a clean context: give it paths, what to compare with what, and what counts as a finding. It should not have to ask back.
3. **Write scope.** Read-only unless the job is an edit. Say so in the first line: «только чтение, файлы не править». An editing subagent gets the exact list of files it may touch.
4. **Answer format.** One table or one list, fixed columns. Only findings and the lines to change; no retelling of what was read. A job with no findings returns «чисто».
5. **Uncertain → flag, do not guess.** Mark as `[REVIEW]` with the reason. The main session decides what to do with it.
6. **Parallelism.** Up to 5 subagents at once. Independent jobs go in one batch.
7. **Batches stay small.** 3–5 documents or repos per batch: a big batch reads worse and is harder to check.

## In the main session

- Do not re-read what the subagents read. Trust the returned rows, spot-check one or two.
- A bad or off-format answer: re-run that one subagent with a stricter brief. Do not do the job by hand in the main context.
- Fold the results into the report and the status line; the report is written by the main session.
