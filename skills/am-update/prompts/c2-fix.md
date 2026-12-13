# C2 Architecture Drift Fix

Turn confirmed C2 drifts into applied edits (code-wins) or queued decisions (product-decision). Maker≠checker (P9).

**Standalone trigger:** user says `c2-fix`
**Part of:** `am-update` Stage 3
**Depends on:** fresh `meta/reports/c2-drift-YYYY-MM-DD.md` (run `c2-audit` first)

---

## Phase 1 — Load + classify

Read `meta/reports/c2-drift-<date>.md`. For each ⚠️ Drift / ❓ Undocumented / 👻 Ghost, classify:

- **code-wins** → auto-fix candidate. Code/facts unambiguous, C2 simply wrong/stale. Examples: wrong port, missing/extra connection with clear code evidence, count off ("37"→"36"), stale note.
- **product-decision** → queue. Needs a human/product call. Examples: ambiguous behavior, feature-flag conditional, planned→partial, "should this even be in C2".

Record classification + one-line rationale per drift.

## Phase 2 — Maker (per code-wins drift)

Spawn a **maker subagent** (`Agent`, `subagent_type: "general-purpose"`, clean context) per code-wins drift. Inputs: the drift (C2 says / Code shows / Source), path to `analytics-hub/internal_docs/docs/Архитектура/C2-контейнеры.md`, relevant code/facts. Maker returns the **exact edit** (old → new text in C2) + evidence relied on.

Up to 5 makers in parallel. HIGH severity first.

Give every maker the **edit rules** from the section below. The maker returns the
whole new sentence, table cell or paragraph — not a fragment to splice in.

## Phase 3 — Checker (per proposed edit)

Spawn a **separate checker subagent** (clean context, NOT the maker) per proposed edit. Checker:
1. Re-verifies the edit against code/facts independently.
2. Re-checks classification: if actually a product-decision → REJECT, route to review queue.
3. Returns `APPROVE` or `REJECT <reason>`.
4. Rejects edits that break the **Edit rules** below (appended qualifier, ticket
   number or hash in the text, oversized cell) even when the fact is right.

Only APPROVED edits proceed.

## Phase 4 — Apply + report

Apply APPROVED edits to `analytics-hub/internal_docs/docs/Архитектура/C2-контейнеры.md`. For REJECTED + product-decision drifts, append to `meta/reports/review-queue.md` under `## Open`:

```
- [open] **[<service>]** <drift title> — source: c2-drift-<date> · 📅 opened <date> · 🔎 <rationale>
```

Write `meta/reports/c2-fix-summary-<date>.md`:

```markdown
# C2 Fix Summary — {date}
- Auto-fixed (code-wins, checker-approved): N
- Queued (product-decision / checker-rejected): M
## Applied edits
- [<service>] <what changed in C2> — checker: APPROVE
## Queued
- [<service>] <drift> — 🔎 <rationale>
```

Update the section «Сверка» in C2 for every section you touched: what was
re-checked, against which repo commits, on what date.

Run the budget before committing:

```
python3 "$ASTRA/meta/scripts/doc_budget_lint.py" analytics-hub/internal_docs/docs/Архитектура/C2-контейнеры.md
```

A `[FAIL]` blocks the commit: fix the document, do not raise the limits.
Commit C2 edits + c2-fix-summary + review-queue updates. The commit message and
`c2-fix-summary` carry the evidence — the document does not.

## Edit rules (why the document stopped growing)

C2 went from a description to 130 KB in nine runs because each run appended a
qualifier, a ticket number and a commit hash to the old sentence. Every next run
then read all of it. The rules:

- **Replace, never append.** The new statement is written whole and the old one
  is deleted. No «(уточнение …)», no «раньше считалось …», no second clause
  bolted onto the first. If the fact reversed, the document states today's fact
  only — the reversal is in the git history.
- **No provenance in the text.** No `MON-1234`, no commit hashes, no dates of
  edits, no process words (`APPROVE`, `REJECT`, `maker/checker`, `drift fixes`).
  Evidence goes to `c2-fix-summary` and the commit message.
- **No change log in the document.** «История изменений» is `git log` of the file.
- **One thought per cell.** A table cell is ≤ 400 characters (aim for 240). The
  details go to the service card on `C2-сервисы.md`, the cell keeps one sentence.
- **Default vs shipped are two sentences.** «В коде по умолчанию — X.» «В поставке
  (platform chart) — Y.» Never one sentence with both.
- **Removed is removed.** A component out of runtime gets one line under
  «Выведено из рантайма и не используется» on `C2-сервисы.md` — not a row in the
  main table and not a paragraph of commit hashes.
- **Line length ≤ 1000, file ≤ 96 KB.** One assertion per sentence.

## Edge cases

- **No source access** (🔒) → queue, never guess.
- **Edit rewires a whole flow** (broad semantic change) → queue even if code-wins; flag HIGH-for-review in summary.
- **Maker/checker disagree on facts** → REJECT, queue.
