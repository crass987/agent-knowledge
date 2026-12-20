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
- To profiles: B · Proposed for C2 by the agent: D
## Разделение находок
- **[service]** <finding> → … · <почему>
## Applied edits
- [<service>] <what changed in C2> — checker: APPROVE
## Queued
- [<service>] <drift> — 🔎 <rationale>
```

Update the section «Сверка» in C2 for every section you touched: what was
re-checked, against which repo commits, on what date.

Run the budget before committing:

```
python3 "$ASTRA/meta/scripts/doc_budget_lint.py" --readability --max-refs 0 --blocks \
  analytics-hub/internal_docs/docs/Архитектура/C2-контейнеры.md
python3 "$ASTRA/meta/scripts/c2_diagram_lint.py" \
  analytics-hub/internal_docs/docs/Архитектура/C2-*.md
```

The diagram lint matters as soon as a diagram has `linkStyle`: mermaid
numbers edges in source order (a line with `A & B --> C` is two edges), so
adding or moving an edge shifts the colours onto other arrows. After any edit
to an edge re-check the `linkStyle` indices against the edges, not only the count.

The overview diagram is coloured by owner's decision (20.12.2026): nodes by
component kind (`classDef` svc / collect / store / infra / ui / ext), arrows by
kind of data (metrics, logs and signals, traces, storage, config and
management, API calls, auth). The legend under it is a second mermaid block and
must stay in the same colours. Keep new arrows in that scheme.
```

A `[FAIL]` blocks the commit: fix the document, do not raise the limits.
`--max-refs 0` means no ticket numbers and no commit hashes in C2 at all.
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
- **A flow section has three layers** (owner-approved format, 13.12.2026):
  **Коротко** — up to three sentences: who takes part and where the data goes;
  **Шаги** — a «Шаг | Что происходит» table for the normal path, diagrams
  verbatim; **Что важно знать** — up to five bullets of at most 300 characters each
  (was eight bullets; 20.12.2026):
  failures, data loss, conditions that change behaviour, limits. One bullet is
  one theme.
- **A «Что важно знать» bullet earns its place by changing the reader’s
  action** (owner’s rule, 20.12.2026): the reader sets something up, restarts,
  checks, or learns where data can be lost. A fact that only describes how the
  service works inside belongs in the profile `meta/repos/<service>.md` —
  config keys, field and file names, how the code learns a value, library
  internals. Write the bullet as situation → what happens → what to do. Leave
  a code name only when the reader must find it to act. The checker asks of
  every new bullet: «what will the reader do differently?» — no answer, the
  bullet goes to the profile.
  `doc_budget_lint.py --blocks` enforces the limits mechanically (five bullets,
  300 characters per bullet, six code names per block, no `file.go:123` in the
  text); a section listed in
  `BLOCK_DEBT` is exempt until it is rewritten in this style — rewrite one,
  remove it from the list in the same commit. Length limits alone did not stop
  the clutter: on 19.12 every «Метрики» bullet was under 400 characters and
  the block carried 25 code names.
- **Essence, not size.** Short sentences take more bytes than dense prose —
  that is fine. Noise does not go into C2: how something works inside, config
  keys and flags when the thought survives without them, repeats of what the
  table or diagram already say. Service cards live on `C2-сервисы.md` (it starts
  with `<!-- budget-lint: reference -->` and is not held to the readability gates).
  There is no third page for details: how something works inside lives in the code.
- **Sentence ≤ 250 characters, bullet ≤ 400, paragraph ≤ 600. No «;» in prose.**
- **C2 carries what is visible between services; the profile carries what an
  agent cannot find in the repository; the rest stays in the code** (owner's
  rule, 20.12.2026). A connection, a data flow, a dependency, a port, a table
  belong in C2. A contract with a neighbour and a trap confirmed by the code
  belong in `meta/repos/<service>.md`. How a service works inside (caches,
  internal files, scrape details, upload formats, limits) belongs in the code:
  an «undocumented in C2» finding about internals goes nowhere, not to the
  profile, not to the review queue.
- **A rewrite goes through writer ≠ checker.** In the 13.12.2026 run every one
  of six rewritten sections came back from the checker with an invention or a
  distortion (SDK "sends spans to the agent" where the diagram shows a direct
  path to the collector, a retry ceiling attributed to the wrong delay). The
  checker verifies against the old text: nothing invented, nothing distorted,
  nothing essential lost.

## Edge cases

- **No source access** (🔒) → queue, never guess.

## Record where every finding went (owner's rule, 20.12.2026)

The owner must see, after each run, what was kept out of C2 and why. For every
finding of the audit — applied or not — the fix summary carries one line in a
section «Разделение находок»:

    - **[service]** <finding> → C2 | профиль <repo> | очередь | никуда · <почему>

The «почему» is a justification, not a label: which question decided it —
«это связь между сервисами: X теперь принимает поток от Y», «внутреннее
устройство: ключ задаёт интервал, между сервисами ничего не меняется»,
«нужен выбор владельца: поведение за флагом».

Where a finding goes (owner's decision, 20.12.2026):

- **никуда** — the default. An internal mechanism of one repository, a config
  key, a limit that changes nothing between services: its home is the code. It
  goes to the handover document for the repository owners, and the team writes
  it into their own `AGENTS.md` if they need it. A retelling of the code is not
  moved from document to document.
- **C2** — what the reader of the architecture must know: connections between
  services, data flow. A fact about how services behave towards each other on
  failure goes to the block «Что важно знать» of that flow.
- **профиль** — only what an agent opening someone else's repository needs and
  cannot find in that repository: a contract with neighbours, and a trap whose
  cause is in another repository or whose consequence hits a neighbour. A trap
  internal to the repository goes to the owners for their own `AGENTS.md`, not
  to the profile. The agent names the file that confirms a kept trap, the profile
  passes `doc_budget_lint.py --profile`, or the fact does not go there.
- **очередь** — needs the owner's choice.

When a document is being closed or slimmed, its facts are not migrated into
profiles or C2 «so nothing is lost». A fact enters a document when someone hit
it and verified it against the code, not when an old document is taken apart.
The old text stays in git.

If a finding goes to the profile but a case can be made for C2 — the reader
could lose data, the failure is silent, a connection between services is
involved — propose the C2 sentence in the same line: «предложение в C2: <текст
пункта>», with the reason. The owner reads the proposals and says which to
add; the agent does not add them on its own.

The run summary gets one status line:
`Stage 3 — findings split: A to C2, B to profiles, C queued, D nowhere, E proposed for C2`.
D and E are often the largest and zero respectively — say so; an empty list is a result too.
- **Edit rewires a whole flow** (broad semantic change) → queue even if code-wins; flag HIGH-for-review in summary.
- **Maker/checker disagree on facts** → REJECT, queue.
- **Stable keys, never file line numbers.** Subagents get a drift or a
  queue item by an id (`c2-NN`) or by its text, never by a line number of
  `review-queue.md`: lines shift, and a header line reads as an item (19.12:
  79 of 202 verdicts pointed at the wrong line).
- **A repair agent applies the listed corrections only.** Never brief it to
  «устранить противоречие»: it rewrites the whole flow (19.12: «Логи»). A
  whole-flow rewrite stays in the review queue. A contradiction with an
  already applied edit is fixed with a point edit, or that edit is reverted.
- **Several edits touch one passage → the largest goes first**, the rest are
  merged into the already changed text.
