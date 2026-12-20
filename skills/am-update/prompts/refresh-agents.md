# Repo Profiles Refresh Instructions

Follow these steps in order.

## Step 1: Sync repos and collect facts

```bash
./sync-repos.sh --force
./meta/scripts/collect-repo-facts.sh
```

`sync-repos.sh --force` brings all repos to server state (correct branch, latest commits); repos with uncommitted changes are skipped with `[DIRTY]` — commit or stash them first (preview: `--dry-run` after a fetch).
After completion, a facts report will be at `meta/reports/facts-YYYY-MM-DD.md` (today's date).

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

Read the generated facts report. For each repo listed, compare the collected facts against `meta/repos/<name>.md`. Fix mismatches in these sections:
- **Commands** — new/removed Makefile targets or npm scripts
- **Tech Stack** — changed dependencies (go.mod, package.json, pyproject.toml)
- **Project Structure** — new/removed directories and packages
- **Cross-Repo Context** — new dependencies between services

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
