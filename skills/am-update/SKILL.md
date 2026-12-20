---
name: am-update
description: Use in the Astra Monitoring meta-repo to run the full artifact refresh after repos change — "am-update", "update artifacts", "обнови артефакты", "refresh profiles and C2". Orchestrates sync → facts → refresh profiles → c2-audit → c2-fix (auto-fix C2 drift) → capability-registry audit/fix → review-queue reconcile → docs audit with prune → summary. Supersedes the manual meta/prompts/update-all.md flow. Astra-specific.
---

# am-update — Artifact Update Loop

## Overview

Single typed entry point for the periodic full refresh of Astra Monitoring artifacts: repo profiles (`meta/repos/*.md`), the C2 architecture doc, and reports. Chains existing scripts/prompts as fixed stages and emits one status line per stage into the summary.

Replaces hand-following `meta/archive/prompts-legacy/update-all.md`. The engine is unchanged — this skill only packages it into predictable stages and closes two gaps the old flow left open: C2 drift was report-only (now auto-fixed for code-wins), and the human-review tail never closed (now tracked in a persistent review queue).

It is also the **weekly cleanup** (owner's decision 2026-12-07): Stage 0 removes stale work files, Stage 6 runs the docs audit, which calls `prune`. `traverse` keeps its own cadence line (14 days) and is not part of this run.

## When to Use

- After repos changed and profiles / C2 may be stale — run `/am-update`.
- Weekly cleanup — the cadence line in `state/cadence.md` is this skill.

## Delegation map — what runs where

The full run does not fit one context window. The main session only runs scripts, writes briefs, collects status lines and commits. Every step that has to read a lot goes to a subagent, in parallel. Brief rules: `skills/_shared/delegation-brief.md`.

| Stage | Runs in | Unit of work | Parallel | Model |
|---|---|---|---|---|
| 0 prep, estate-sweep | main session | scripts | — | — |
| 1 refresh profiles | **subagent** | one group of drifted repos | ≤5 | light |
| 2 C2 audit | **subagent** | one service | ≤5 | default |
| 3 C2 fix | **subagent**, maker ≠ checker | one drift (maker), one edit (checker) | ≤5 | default |
| 4 registry: detect drift, graduations | **subagent**, read-only | one pass | 1 | default |
| 4 registry: fixes | **subagent**, maker ≠ checker | one code-wins fix | ≤3 | default |
| 4 registry: views, Confluence | main session | scripts, MCP | — | — |
| 5 review-queue reconcile | main session | grep by status | — | — |
| 6 docs audit: signals 1–3, report, `prune` | main session | commands | — | — |
| 6 docs audit: signals 4–8 | **subagent**, read-only | one batch of docs | ≤4 | light |
| 7 summary, commit | main session | — | — | — |

**Model.** *Light* = `model: "haiku"` in the Agent call: mechanical comparison work with a clear answer format (does the profile still match the facts, do listed files exist, duplicated fact or not). *Default* = no `model` argument: architecture drift, fixes, anything where a wrong answer costs a revert. The maker and the checker never share one context.

## When NOT to Use

- Researching a single feature → use `am-research`.
- One-off profile touch-up → edit `meta/repos/<svc>.md` directly.
- Anything outside the Astra meta-repo.

## Stages

Read each prompt file at the point it is needed — do not read all upfront.

**Stage 0 — prep.** `DRY=0 ASTRA="$PWD" bash "$(cd ~/.claude/skills/am-update/.. && pwd)/scripts/estate-sweep.sh"` (weekly cleanup: deletes stale wave work files, 30-day TTL) then `./sync-repos.sh` (`--force` only for a repo that diverged) then `./meta/scripts/collect-repo-facts.sh` → `meta/reports/facts-YYYY-MM-DD.md` (includes Profile Connections + per-repo drift status).
*Status:* `Stage 0 — prep: facts at meta/reports/facts-<date>.md`.
  Sync every repo, not only the ones a `--dry-run` calls behind: the dry run
  does not `fetch`, so "up to date" there means "up to date with the last
  fetch". On 19.12 fifteen clones were 1–346 commits behind during the whole
  audit. The default `sync-repos.sh` (ff-only pull, dirty repos skipped) is
  enough; `--force` only for repos that diverged.

**Stage 1 — refresh profiles.** Follow `skills/am-update/prompts/refresh-agents.md` from Step 2 onward. Drift-aware: skip repos with `"none"` drift after a quick check; full review for `"N commits since..."` — **one light subagent per group of drifted repos** (≤5 in parallel), each gets the facts rows and profile paths of its group and returns `repo → changed lines | [REVIEW] items`. Apply the returned edits in the main session. Then `python3 meta/scripts/doc_budget_lint.py meta/repos/<touched>.md --profile` on every profile the stage touched: a profile is a thin layer of five sections, 12 КБ at most, no `file.go:123`. A `[FAIL]` blocks the commit. In «Ловушки» stay only traps for an outsider: the cause is in another repository or the consequence hits a neighbour, each confirmed by the code. An internal trap of the repository goes to the handover for its owners. Commit.
*Status:* `Stage 1 — profiles refreshed: N updated, M unchanged`.

**Stage 2 — C2 audit.** Follow `skills/am-update/prompts/c2-audit.md` in full, using fresh profiles as evidence. Per-service subagents (≤5 parallel, clean context). Produces `meta/reports/c2-drift-YYYY-MM-DD.md` (report-only).
*Status:* `Stage 2 — c2-audit: ✅N ⚠️N ❓N 👻N (HIGH: N)`.

**Rule for every document am-update edits:** replace the stale statement, never
append to it. No ticket numbers, commit hashes, dates of edits or process words
in the text — evidence lives in the report and the commit. A document edited by
agents has a budget, checked by `meta/scripts/doc_budget_lint.py` before the
commit; a `[FAIL]` blocks it. For the C2 flow pages run it with
`--readability --max-refs 0 --blocks`: five bullets of 300 characters in
«Что важно знать», six code names per block, no `file.go:123`. Full rules —
`prompts/c2-fix.md`, «Edit rules».

**Stage 3 — C2 fix.** Follow `skills/am-update/prompts/c2-fix.md`. Classify each confirmed drift: code-wins → maker proposes C2 edit, separate checker verifies against code, commit on APPROVE; product-decision → append to review queue. Produces `meta/reports/c2-fix-summary-YYYY-MM-DD.md` and edits `analytics-hub/internal_docs/docs/Архитектура/C2-контейнеры.md`.
*Status:* `Stage 3 — c2-fix: N auto-fixed, M queued, K rejected-by-checker`.
  Every finding gets a line «куда и почему» in the fix summary (C2, profile,
  queue, nowhere). «Nowhere» is the default: an internal mechanism of one
  repository stays in the code. A finding sent to the profile that may deserve
  C2 comes with a proposed sentence and a reason — the owner decides. Status
  line two: `Stage 3 — findings split: A to C2, B to profiles, C queued, D nowhere, E proposed for C2`.

**Stage 4 — capability-registry audit/fix.** Follow `skills/am-update/prompts/capability-registry-audit.md` then `capability-registry-fix.md`. Run `meta/scripts/capability_registry_check.py PM/strategy/functional-registry.md analytics-hub/internal_docs` → drift (broken proofs, bad statuses); detect graduations (роадмап/Частично features now shipped → upgrade candidate). Fix code-wins (broken link, graduated feature) via maker/checker → edit `PM/strategy/functional-registry.md`; judgment (verdict changes) → review queue. Regenerate views (gated): `registry_to_xlsx.py` + `registry_to_md.py` → артефакты в `PM/strategy/registry-views/AM-<версия>-<дата>.{md,xlsx}`. Confluence — модель «страница на релиз» (с 2026-10-01): родитель «Реестр функциональности AM» `728802299`, новый релиз = новый ребёнок (актуальный: 1.7.0 = `728802300`), старые страницы не редактируются; обновить у родителя строку «Актуальный релиз». `content_file` только внутри Astra-воркспейса (MCP режет /tmp). xlsx attach is manual (MCP `upload_attachment` currently broken). The registry source lives in the **PM** sibling repo (NOT synced by Stage 0 — maintained directly).
*Status:* `Stage 4 — capability-registry: N drift, M auto-fixed, K queued; views regenerated, Confluence updated`.

**Stage 5 — review-queue reconcile.** Read `meta/reports/review-queue.md` by grepping `- [open` (never wholesale). Collect new `[REVIEW]` items from Stage 1, plus judgment items from Stage 4. New → append `[open]`; items resolved this run → mark `[resolved]`/`[superseded]` with date; remaining `[open]` → re-surface in the summary.
*Status:* `Stage 5 — review-queue: N open, M resolved this run`.

**Stage 6 — docs audit.** Invoke `am-docs-audit` in `check` mode (it calls `prune` in check mode at the end). Signals 1–3 are commands in the main session; signals 4–8 go to light read-only subagents, one per batch of docs, each returning `{file · signal · evidence · proposed action}` rows. Fold `[open]`-worthy items into the review queue.
*Status:* `Stage 6 — docs-audit: N findings (by signal), prune: X stale, Y conflict`.

**Stage 7 — summary.** Write `meta/reports/update-summary-YYYY-MM-DD.md` (existing format) + append **C2 Fix Results** (Stage 3), **Capability-registry** (Stage 4), and **Review queue (open)** (Stage 5). Delete the previous `meta/reports/facts-*.md`: only the latest facts report is kept. Commit profiles + C2 + registry + reports + queue.

**(Optional)** Run `am-research-index` in `check` mode; fold `⚠️[REVIEW]` + unindexed items into the summary's Review queue. Skip if registry unchanged.

## Rules

- **maker≠checker** on Stage 3 (P9): the agent proposing a C2 edit never verifies it.
- **Selective reads:** review-queue via grep by status; never dump the whole store.
- **Write scope:** `meta/repos/*.md`, `meta/reports/*`, `meta/reports/review-queue.md`, the doc `analytics-hub/internal_docs/docs/Архитектура/C2-контейнеры.md`, the registry `PM/strategy/functional-registry.md` (PM sibling repo), the Confluence registry tree (parent `728802299` + per-release children, space MNTR). Other code repos are read-only.
- Each stage emits exactly one status line into the summary — that is the transparency contract.

## Operational learning (run before finishing)

If this run surfaced a durable operational lesson (a command quirk, a tool gotcha, a project-specific fact) that would save 5+ minutes next time — append it to the matching file in `~/Documents/Code_projects/agent-knowledge/learnings/` using the frontmatter format in `learnings/README.md`. Gate: do not log obvious/transient facts.

Then append one row to `~/Documents/Code_projects/agent-knowledge/state/skill-runs.md`: skill name, ISO timestamp, duration (s), outcome (success/fail/abort), branch, note. Both stores are local-only.
