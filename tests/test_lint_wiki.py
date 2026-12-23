import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "lint-wiki.py"
CFG = {
    "skip": {"dirs": ["skipme"], "hidden": True},
    "graph": {"root_files": ["CONTEXT.md"], "top_layers": ["adr", "docs"]},
}


def _load():
    spec = importlib.util.spec_from_file_location("lint_wiki", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _project(tmp_path, files: dict, cfg=None) -> Path:
    root = tmp_path / "proj"
    for rel, text in files.items():
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        # короткие файлы добиваются переводами строк: пустышка (<16 байт) —
        # отдельная проверка, у тестов она не случайная
        f.write_text(text + "\n" * max(0, 16 - len(text.encode())), encoding="utf-8")
    (root / "tools").mkdir(parents=True, exist_ok=True)
    (root / "tools" / "lint-wiki.json").write_text(
        json.dumps(cfg if cfg is not None else CFG), encoding="utf-8")
    return root


def _findings(lines):
    return [x for x in lines if not x.startswith(" scanned")
            and not x.startswith(" ===") and not x.startswith(" YT")]


def test_clean_project_passes(tmp_path):
    root = _project(tmp_path, {
        "CONTEXT.md": "[[a]]\n",
        "docs/a.md": "# A\nсм. [[docs/b]] и [[CONTEXT]]\n",
        "docs/b.md": "# B\n",
    })
    lines, code = _load().lint(root)
    assert (code, _findings(lines)) == (0, [])


def test_broken_targets_bare_and_path(tmp_path):
    root = _project(tmp_path, {
        "CONTEXT.md": "[[a]]\n",
        "docs/a.md": "[[nope]] и [[docs/nope]] и [[CONTEXT]]\n",
    })
    lines, code = _load().lint(root)
    findings = _findings(lines)
    assert code == 1
    assert len(findings) == 2, findings
    assert "[[nope]]  in docs/a.md" in findings[0]


def test_links_in_code_ignored(tmp_path):
    root = _project(tmp_path, {
        "notes/a.md": "`[[nope]]`\n\n```\n[[nope2]]\n```\n\n    ```\n[[nope3]]\n    ```\n",
    })
    assert _load().lint(root) == ([' scanned 1 md files',
                                   ' === lint: 0 broken, 0 ambiguous, 0 orphans, 0 drift (+0 stubs, +0 spec; 0 finding(s)) ==='], 0)


def test_orphan_in_graph_layer_only(tmp_path):
    root = _project(tmp_path, {
        "CONTEXT.md": "[[linked]]\n",
        "docs/linked.md": "[[CONTEXT]]\n",
        "docs/orphan.md": "# нет входящих\n",
        "notes/outside.md": "# вне графа\n",
    })
    lines, code = _load().lint(root)
    assert code == 1
    assert _findings(lines) == [" ORPHAN    docs/orphan.md"]


def test_orphan_warn_does_not_fail(tmp_path):
    root = _project(tmp_path, {"docs/orphan.md": "x\n"}, {**CFG, "orphan_warn": True})
    lines, code = _load().lint(root)
    assert code == 0
    assert _findings(lines) == [" ORPHAN(warn) docs/orphan.md"]
    assert "+1 orphan-warn" in lines[-1]


def test_path_link_and_exempt_stem(tmp_path):
    root = _project(tmp_path, {
        "docs/README.md": "[[docs/a]]\n",
        "docs/a.md": "[[README]]\n",
    }, {**CFG, "graph": {**CFG["graph"], "exempt_stems": ["readme"]}})
    assert _load().lint(root)[1] == 0


def test_ambiguous_target(tmp_path):
    root = _project(tmp_path, {
        "CONTEXT.md": "[[adr/ADR-001-topic]]\n",
        "adr/ADR-001-topic.md": "# ADR\n[[common]]\n[[CONTEXT]]\n",
        "docs/common.md": "# 1\n",
        "notes/common.md": "# 2\n",
    })
    lines, code = _load().lint(root)
    assert code == 1
    assert _findings(lines) == [
        " AMBIGUOUS [[common]] in adr/ADR-001-topic.md → "
        "['docs/common.md', 'notes/common.md']",
        " ORPHAN    docs/common.md"]  # неоднозначная цель входящей не считается


def test_skip_dirs_and_hidden(tmp_path):
    root = _project(tmp_path, {
        "CONTEXT.md": "[[a]]\n",
        "docs/a.md": "# a\n",
        "docs/skipme/b.md": "[[nope]]\n",
        "skipme/c.md": "[[nope]]\n",
        "docs/.hidden/d.md": "[[nope]]\n",
    })
    assert _load().lint(root)[0][0] == " scanned 2 md files"


def test_stub_and_drift(tmp_path):
    root = _project(tmp_path, {
        "CONTEXT.md": "[[a]]\n",
        "docs/a.md": "# a\n",
        "CLAUDE.md": "Схема связности\n",
    }, {"drift": [{"path": "CLAUDE.md", "contains": "Схема связности",
                   "unless_contains": "v1"}]})
    (root / "docs" / "empty.md").write_text("x\n", encoding="utf-8")
    findings = _findings(_load().lint(root)[0])
    assert len(findings) == 2
    assert findings[0].startswith(" DRIFT     CLAUDE.md")
    assert findings[1].startswith(" STUB      docs/empty.md")


def test_spec_static_findings_without_yt(tmp_path, monkeypatch):
    monkeypatch.setenv("YT_CLI", str(tmp_path / "no-yt"))
    root = _project(tmp_path, {
        "CONTEXT.md": "[[a]]\n",
        "docs/a.md": "# a\n",
        "docs/specs/README.md": "индекс\n",
        "docs/specs/bad.md": "# Плохая спека\n",
        "docs/specs/legacy.md": "<!-- spec-lint: legacy -->\n# Старая\n",
        "docs/specs/good.md": (
            "# Хорошая\n2026-12-23, Статус: draft, KIM-1\n\n"
            "## Скоуп\n\n## Out of Scope\n"),
    }, {"graph": {**CFG["graph"], "exclude_parts": ["specs"]},
        "spec": {"ticket_prefix": "KIM"}})
    lines, code = _load().lint(root)
    assert code == 1
    spec = [x for x in _findings(lines) if x.startswith(" SPEC")]
    assert len(spec) == 5, spec
    assert all("bad.md" in x for x in spec)
    assert any("YT        недоступен" in x for x in lines)


def test_config_errors(tmp_path, capsys):
    mod = _load()
    root = _project(tmp_path, {})
    (root / "tools" / "lint-wiki.json").write_text('{"orphans": true}', encoding="utf-8")
    with pytest.raises(mod.LintError, match="orphans"):
        mod.lint(root)
    assert mod.main(["--root", str(tmp_path / "proj"), "extra"]) == 2
    assert mod.main(["--root", str(tmp_path)]) == 2
    assert mod.main([]) == 2  # ядро без настройки рядом
    assert "lint-wiki.json" in capsys.readouterr().err


def test_runs_through_symlink_in_project(tmp_path):
    root = _project(tmp_path, {"docs/orphan.md": "x\n"})
    entry = root / "tools" / "lint-wiki.py"
    entry.symlink_to(SCRIPT)
    env = {**os.environ, "PYTHONPATH": "", "CLAUDE_PROJECT_DIR": str(tmp_path)}
    r = subprocess.run([sys.executable, str(entry)], capture_output=True,
                       text=True, env=env, cwd=tmp_path)
    assert r.returncode == 1 and "docs/orphan.md" in r.stdout, r
    r = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True,
                       text=True, env=env, cwd=root)
    assert r.returncode == 2, r
