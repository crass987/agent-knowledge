#!/bin/bash
# link.sh — connect agent-knowledge to Claude Code and other agents
# Usage: ./link.sh [--unlink]
#
# Deploys: skills/* -> ~/.claude/skills/, agents/* -> ~/.claude/agents/, and
# merges the harness hooks into ~/.claude/settings.json (idempotent, preserves all
# existing keys): infostyle-critic Stop gate, ponytail SubagentStart primer and,
# when the Astra meta-repo is present, the Jira ticket-template PreToolUse guard and
# the doc-lint PostToolUse adviser, the punct-fix PreToolUse rewriter and the
# punctuation primer at session/subagent start.
# One command => skill + agent + hook everywhere.

set -e

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
ACTION="${1:-link}"

LINKS_CLAUDE="$HOME/.claude/skills"
LINK_AGENTS="$HOME/.claude/agents"
TARGET_SKILLS="$REPO_DIR/skills"
TARGET_AGENTS="$REPO_DIR/agents"
# Roles of the Astra wave team (Astra/.claude/agents/). Linked user-wide too, so
# worker sessions in git-worktrees of sibling repos see the real agent types
# instead of spawning general-purpose with "read the role file" in the brief.
ASTRA_AGENTS="${ASTRA_AGENTS:-$HOME/Documents/Code_projects/Astra/.claude/agents}"
# Astra meta-repo root (two levels up from .claude/agents) — home of the wave canon.
ASTRA_META="${ASTRA_META:-$(cd "$(dirname "$(dirname "$ASTRA_AGENTS")")" 2>/dev/null && pwd)}"
TARGET_STANDARDS="$REPO_DIR/standards"
GATE="$REPO_DIR/hooks/infostyle_critic_gate.py"
HOOK_INSTALLER="$REPO_DIR/scripts/install_global_hook.py"
# Command the harness will run at Stop. python3 (PATH) keeps it portable across machines.
GATE_CMD="python3 \"$GATE\""
# SubagentStart: режим ponytail разработчикам (hooks/ponytail_primer.py)
PRIMER="$REPO_DIR/hooks/ponytail_primer.py"
PRIMER_CMD="python3 \"$PRIMER\""
PRIMER_MATCHER='go-developer|console-developer'
# PreToolUse: Jira tickets of Astra Monitoring follow meta/ticket-template.md
# (one-pager for humans); a done-comment carries «Как проверить».
JIRA_GUARD="$ASTRA_META/meta/scripts/jira_ticket_guard.py"
JIRA_GUARD_CMD="python3 \"$JIRA_GUARD\""
JIRA_MATCHER='mcp__jira__create_issue|mcp__jira__jira_extras|mcp__jira__add_comment'
# PostToolUse: Markdown documents of the Astra meta-repo are linted on write
# (meta/scripts/punct-lint.py: no ";" in prose, «ёлочки», «…»). Adviser, not a blocker.
DOC_LINT="$ASTRA_META/meta/scripts/doc_lint_guard.py"
DOC_LINT_CMD="python3 \"$DOC_LINT\""
# PreToolUse: Russian quotes and ellipsis are fixed in the Edit/Write call itself
# (Astra/meta/scripts/punct_fix.py), so the writer never sees those findings.
PUNCT_FIX="$ASTRA_META/meta/scripts/punct_fix.py"
PUNCT_FIX_CMD="python3 \"$PUNCT_FIX\""
# SessionStart + SubagentStart: three punctuation rules before any writing
# (hooks/punct_primer.py). The semicolon cannot be auto-fixed, so it is taught.
PUNCT_PRIMER="$REPO_DIR/hooks/punct_primer.py"
PUNCT_PRIMER_CMD="python3 \"$PUNCT_PRIMER\""

# install/remove one global hook (merge into ~/.claude/settings.json)
# sync_hook <script> <command> <installer args...>
sync_hook() {
  local script="$1" cmd="$2"; shift 2
  if [ ! -f "$script" ] || [ ! -f "$HOOK_INSTALLER" ]; then
    echo "  ($(basename "$script") or installer missing — hook sync skipped)"
    return 0
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    echo "  WARN: python3 not on PATH — $(basename "$script") hook not synced (skill+agent still linked)."
    return 0
  fi
  python3 "$HOOK_INSTALLER" "$cmd" "$@"
}

sync_hooks() {
  sync_hook "$GATE" "$GATE_CMD" "$@"
  sync_hook "$PRIMER" "$PRIMER_CMD" --event SubagentStart --matcher "$PRIMER_MATCHER" "$@"
  sync_hook "$JIRA_GUARD" "$JIRA_GUARD_CMD" --event PreToolUse --matcher "$JIRA_MATCHER" "$@"
  sync_hook "$DOC_LINT" "$DOC_LINT_CMD" --event PostToolUse --matcher 'Edit|Write|MultiEdit' "$@"
  sync_hook "$PUNCT_FIX" "$PUNCT_FIX_CMD" --event PreToolUse --matcher 'Edit|Write|MultiEdit' "$@"
  sync_hook "$PUNCT_PRIMER" "$PUNCT_PRIMER_CMD" --event SessionStart "$@"
  sync_hook "$PUNCT_PRIMER" "$PUNCT_PRIMER_CMD" --event SubagentStart "$@"
}

unlink_all() {
  echo "Removing symlinks..."
  for dir in "$TARGET_SKILLS"/*/; do
    name=$(basename "$dir")
    link="$LINKS_CLAUDE/$name"
    if [ -L "$link" ]; then
      rm "$link"
      echo "  removed: $link"
    fi
  done
  # Remove agent-definition symlinks
  remove_agent_links "$TARGET_AGENTS"
  remove_agent_links "$ASTRA_AGENTS"
  # Remove the global hooks
  sync_hooks --remove
  echo "Done."
}

# remove_agent_dir <dir> — drop ~/.claude/agents/<name> symlinks pointing into <dir>
remove_agent_links() {
  local dir="$1"
  [ -d "$dir" ] || return 0
  for f in "$dir"/*.md; do
    [ -e "$f" ] || continue
    name=$(basename "$f")
    link="$LINK_AGENTS/$name"
    if [ -L "$link" ] && [ "$(readlink "$link")" = "$f" ]; then
      rm "$link"
      echo "  removed: $link"
    fi
  done
}

# Ensure each skill that references _shared/ carries a relative _shared symlink,
# so skill-root-relative refs like `_shared/infostyle-core.md` resolve both in-repo
# and under deploy (where each skill is itself a symlink into this dir). Idempotent.
ensure_shared_links() {
  for dir in "$TARGET_SKILLS"/*/; do
    name=$(basename "$dir")
    if [ "$name" = "_shared" ]; then continue; fi
    if ! grep -rq "_shared/" "$dir" --include="*.md" 2>/dev/null; then continue; fi
    link="$dir/_shared"
    if [ -L "$link" ]; then
      if [ "$(readlink "$link")" = "../_shared" ]; then continue; fi
      rm "$link"
    elif [ -e "$link" ]; then
      echo "  WARNING: $link exists and is not a symlink — skipping."
      continue
    fi
    ln -s ../_shared "$link"
    echo "  _shared link: $name"
  done
}

# link_agent_dir <dir> <label> — symlink each <dir>/*.md into ~/.claude/agents/.
# An existing real file is never clobbered.
link_agent_dir() {
  local dir="$1" label="$2"
  for f in "$dir"/*.md; do
    [ -e "$f" ] || continue
    name=$(basename "$f")
    link="$LINK_AGENTS/$name"
    if [ -L "$link" ]; then
      rm "$link"
    elif [ -e "$link" ]; then
      echo "  WARNING: $link exists and is not a symlink — skipping. Remove it manually."
      continue
    fi
    ln -s "$f" "$link"
    echo "  linked $label: $name"
  done
}

link_all() {
  echo "Linking agent-knowledge to Claude Code..."

  # Ensure target directory exists
  mkdir -p "$LINKS_CLAUDE"

  # Link each skill
  for dir in "$TARGET_SKILLS"/*/; do
    name=$(basename "$dir")
    link="$LINKS_CLAUDE/$name"
    if [ -L "$link" ]; then
      rm "$link"
    elif [ -e "$link" ]; then
      echo "  WARNING: $link exists and is not a symlink — skipping. Remove it manually."
      continue
    fi
    ln -s "$dir" "$link"
    echo "  linked: $name"
  done

  # Self-heal _shared symlinks for skills that reference shared content
  ensure_shared_links

  # Link agent definitions (agents/*.md -> ~/.claude/agents/)
  if [ -d "$TARGET_AGENTS" ]; then
    mkdir -p "$LINK_AGENTS"
    link_agent_dir "$TARGET_AGENTS" "agent"
  fi
  if [ -d "$ASTRA_AGENTS" ]; then
    mkdir -p "$LINK_AGENTS"
    link_agent_dir "$ASTRA_AGENTS" "Astra role"
  else
    echo "  (Astra meta-repo not found at $ASTRA_AGENTS — wave roles not linked)"
  fi

  # Merge the harness hooks into ~/.claude/settings.json (global)
  sync_hooks

  # Link standards as a whole directory
  link_standards="$LINKS_CLAUDE/standards"
  if [ -L "$link_standards" ]; then
    rm "$link_standards"
  fi
  ln -s "$TARGET_STANDARDS" "$link_standards"
  echo "  linked: standards/"

  echo ""
  echo "Done. Skills -> ~/.claude/skills/"
  echo "       Agents -> ~/.claude/agents/"
  echo "       Hooks (Stop gate, ponytail primer, Jira ticket guard, doc lint, punct fix and primer) -> ~/.claude/settings.json"
  echo "To connect a specific project, add to its .gitignore:"
  echo "  .claude/skills"
  echo "  .claude/agents"
  echo ""
  echo "To make AGENTS.md available in a project:"
  echo "  ln -s $REPO_DIR/AGENTS.md <project-root>/AGENTS.md"
}

if [ "$ACTION" = "--unlink" ]; then
  unlink_all
else
  link_all
fi
