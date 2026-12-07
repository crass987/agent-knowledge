#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Idempotently install (or remove) a hook in the GLOBAL ~/.claude/settings.json.
Merge-only: preserves every existing key (env, tokens, mcpServers, plugins...).
Safe to re-run; `./link.sh` deploys the skill + agent + hooks together.

Usage:
  install_global_hook.py "<command string>"           # install (Stop event)
  install_global_hook.py "<command string>" --remove  # remove
  install_global_hook.py "<command>" --event SubagentStart --matcher 'a|b'

Never crashes the deploy: on any parse/write error it prints a warning and exits 0.
Creates ~/.claude/settings.json.bak before the first write (belt-and-suspenders for
a file that may carry secrets).
"""
import json
import os
import shutil
import sys

SETTINGS = os.path.expanduser("~/.claude/settings.json")
BAK = SETTINGS + ".bak"


def _load():
    try:
        with open(SETTINGS, "r", encoding="utf-8") as f:
            return json.load(f), None
    except FileNotFoundError:
        return {}, None
    except Exception as e:
        return None, str(e)


def _has(groups, command):
    for grp in groups:
        if isinstance(grp, dict):
            for h in grp.get("hooks") or []:
                if isinstance(h, dict) and h.get("command") == command:
                    return True
    return False


def _parse(argv):
    """<command> [--remove] [--event <name>] [--matcher <regex>]; default event Stop."""
    opts = {"command": None, "remove": False, "event": "Stop", "matcher": None}
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--remove":
            opts["remove"] = True
        elif arg in ("--event", "--matcher"):
            if i + 1 >= len(argv):
                raise ValueError(f"{arg} needs a value")
            opts[arg[2:]] = argv[i + 1]
            i += 1
        elif opts["command"] is None:
            opts["command"] = arg
        else:
            raise ValueError(f"unexpected argument {arg!r}")
        i += 1
    if not opts["command"]:
        raise ValueError("command is required")
    return opts


def main():
    try:
        o = _parse(sys.argv[1:])
    except ValueError as e:
        print(f"usage: install_global_hook.py <command> [--remove] "
              f"[--event <Stop|SubagentStart|...>] [--matcher <regex>]  ({e})",
              file=sys.stderr)
        sys.exit(0)
    command, remove, event = o["command"], o["remove"], o["event"]

    cfg, err = _load()
    if err is not None:
        print(f"  WARN: cannot parse {SETTINGS} ({err}); hook not "
              f"{'removed' if remove else 'installed'}.", file=sys.stderr)
        sys.exit(0)

    hooks = cfg.get("hooks")
    if not isinstance(hooks, dict):
        if remove:
            print("  no hooks block; nothing to remove.")
            sys.exit(0)
        hooks = {}
        cfg["hooks"] = hooks

    groups = hooks.get(event)
    if not isinstance(groups, list):
        if remove:
            print(f"  no {event} hook; nothing to remove.")
            sys.exit(0)
        groups = []
        hooks[event] = groups

    if remove:
        if not _has(groups, command):
            print("  hook not present; nothing to remove.")
            sys.exit(0)
        for grp in groups:
            if isinstance(grp, dict):
                grp["hooks"] = [h for h in (grp.get("hooks") or [])
                                if not (isinstance(h, dict) and h.get("command") == command)]
        groups[:] = [grp for grp in groups if isinstance(grp, dict) and (grp.get("hooks"))]
        if not groups:
            del hooks[event]
        if not hooks:
            del cfg["hooks"]
        msg = "removed"
    else:
        if _has(groups, command):
            print(f"  hook already present ({event}).")
            sys.exit(0)
        entry = {"type": "command", "command": command}
        if o["event"] == "SubagentStart":
            entry["timeout"] = 10
        group = {"hooks": [entry]}
        if o["matcher"]:
            group["matcher"] = o["matcher"]
        groups.append(group)
        msg = "installed"

    # backup (reflects last-known-good), then write — preserve key order, 2-space indent
    try:
        if os.path.exists(SETTINGS):
            shutil.copyfile(SETTINGS, BAK)
        with open(SETTINGS, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print(f"  {msg} {event} hook -> {SETTINGS}")
        if os.path.exists(BAK):
            print(f"  backup: {BAK}")
    except Exception as e:
        print(f"  WARN: write failed ({e}); settings.json untouched.", file=sys.stderr)
        sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"  WARN: {e}", file=sys.stderr)
