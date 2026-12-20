# Repo Profiles Refresh Instructions

Follow these steps in order.

## Step 1: Sync repos and collect facts

```bash
./sync-repos.sh                 # fast-forward pull of every repo
./sync-repos.sh --force <repo>  # only for a repo that diverged, one by one
./meta/scripts/collect-repo-facts.sh
```

`sync-repos.sh --force` resets a repo to server state and throws away local commits. `--dry-run` does not `fetch`: its «up to date» means «up to date with the last fetch» (19.12: fifteen clones were 1–346 commits behind for the whole audit). So pull every repo first, and use `--force` only for a repo that diverged, after checking `git log origin/<branch>..HEAD` is empty. Repos with uncommitted changes are skipped with `[DIRTY]` — commit or stash them first.
After completion, a facts report will be at `meta/reports/facts-YYYY-MM-DD.md` (today's date). Only the latest report is kept: delete the previous `meta/reports/facts-*.md` in the same commit.

## Step 1b: Cover every cloned repo

`repos.yml` is the list of repos, `meta/repos/` is the list of profiles. Compare
them — Stage 1 used to take its work list from `meta/repos/`, so every new repo
stayed without a profile until someone noticed (19.12: six repos, among them
`ai-agent` and the three 1C components).

```bash
for r in $(yq '.core[].name' repos.yml) $(yq '.infra[].name' repos.yml); do
  [ -f "meta/repos/$r.md" ] || echo "NO PROFILE: $r"
done
```

For each `NO PROFILE` not on the skip list: one writer agent creates
`meta/repos/<repo>.md` from `TEMPLATE.md` (state, not history; the canonical
`## Cross-Repo Context` heading — `collect-repo-facts.sh` reads it), a separate
checker verifies every fact against the code. Do not let a drift agent create a
profile on the side: on 19.12 one did, and nothing had checked it against the
template.

Skip list (owner's decision): `sizing-calculator` gets no profile.

## Step 2: Read the report and fix profiles

Read the generated facts report. For each repo listed, compare the collected facts against `meta/repos/<name>.md`.

The profile is a thin layer (owner's decision, 20.12.2026): five sections from
`TEMPLATE.md`, ceiling 12 КБ, reader — an agent opening someone else's
repository for the first time. It adds what the repository does not have: role,
contracts with neighbours, traps verified against the code. Fix mismatches in:

- **Как работать** — a link to the repo's `AGENTS.md` stays valid, or the few
  commands changed
- **Карта** — a directory was renamed or removed
- **Контракты с соседями** — new dependencies between services, shared library
  versions at the consumers
- **Ловушки** — a trap is no longer true: check against the code, then remove. A trap whose cause is inside this repository does not belong here: send it to the owners

Do not add to the profile: file trees, endpoint lists, configuration dumps,
file line references, internal mechanisms, history, a retelling of the repo's
`AGENTS.md`. Operator facts (behaviour on failure, a full disk, a queue limit) do not go to the profile. One about a connection between services goes to the block «Что важно знать» in `analytics-hub/internal_docs/docs/Архитектура/C2-контейнеры.md`; one about the internals of a single repository goes nowhere — the code is its home.

The section «Ловушки» keeps only a trap for an outsider: its cause is in another repository, or its consequence hits a neighbour, and the reader cannot see the cause here (owner's decision, 20.12.2026). A trap internal to the repository — a build target, a config key, a port — goes to the handover document for repository owners, the team writes it into their own `AGENTS.md`. Every trap kept is verified against the code: the agent names the file that confirms it. A trap without that confirmation, or one that no longer holds, is removed, not annotated.

The profile is checked by the machine, not by words in a prompt:

```bash
python3 meta/scripts/doc_budget_lint.py meta/repos/<name>.md --profile
```

It fails on a profile over 12 КБ and on any `file.go:123`. Run it on every profile the run touched; a `[FAIL]` blocks the commit. A fact that does not fit the ceiling does not go to the profile.

New profiles are created from `TEMPLATE.md` in the same five sections. The heading `## Контракты с соседями` is the one `collect-repo-facts.sh` reads.

Priority focus:
1. Repos with HIGH drift (>50 commits since last refresh) — check project structure first
2. Repos with MEDIUM drift (10-50 commits) — check for package renames, new dirs
3. Repos with LOW drift (<10 commits) — usually just version bumps, quick scan

Flag uncertain changes with `[REVIEW]` — do not guess.

## Step 3: Commit and push to meta-repo

All changes go to the meta-repo only:
- Commit updated profile files in `meta/repos/`
- Commit any updated meta docs
- Push to main

## Step 4: Write summary report

Write a summary to `meta/reports/refresh-summary-YYYY-MM-DD.md` with three sections:
- **Changes Applied** — table of what was fixed
- **Cross-Reference Updates** — changes to other meta/ docs
- **Needs Review** — items flagged with [REVIEW] that need human eyes

## Rules

- **The profile is state, not history.** No ticket numbers, commit hashes,
  edit dates or change narration in the body. The refresh comment is
  `<!-- Last refreshed: YYYY-MM-DD -->` and nothing else. The checker reads
  the added lines of `git diff`, not only the author's list: on 19.12 every
  profile came back with tickets and hashes despite this rule.
**CRITICAL: You MUST ONLY modify documentation files in the meta-repo (meta/repos/*.md, files under meta/reports/, AGENTS.md). NEVER modify any files in the service repositories. This is a read-only operation on all service code — your write scope is strictly limited to .md files in the meta-repo.**
