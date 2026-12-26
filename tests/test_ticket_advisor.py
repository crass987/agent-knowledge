"""Тесты hooks/yt-ticket-advisor.py: советчик по тексту тикета на yt create/edit.

Хук ничего не блокирует: наблюдения линтера уходят модель полем
additionalContext, решения о команде он не принимает. Тесты гоняют хук
процессом на временном проекте, линтер — подставной, без сети.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "hooks" / "yt-ticket-advisor.py"
REAL_LINT = (Path(__file__).resolve().parents[2] / "SSG" / "yt-cli" / "skills" / "yt"
             / "ticket-lint.py")

TALKATIVE = "import sys\nprint('СОВЕТ  нет блока «Что делаем» — не видно, что получится')\n"
SILENT = "import sys\n"
BROKEN = "import sys\nsys.exit(2)\n"


def _project(tmp_path, lint=TALKATIVE):
    root = tmp_path / "proj"
    if lint is not None:
        skills = root / ".claude" / "skills" / "yt"
        skills.mkdir(parents=True)
        (skills / "ticket-lint.py").write_text("#!/usr/bin/env python3\n" + lint)
    return root


def _run(root, command):
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
    env = dict(os.environ, CLAUDE_PROJECT_DIR=str(root))
    out = subprocess.run([sys.executable, str(HOOK)], input=payload,
                         capture_output=True, text=True, env=env)
    assert out.returncode == 0, out.stderr
    return out.stdout


def _context(stdout):
    """additionalContext из ответа хука; проверяет, что решения о команде нет."""
    assert stdout.strip(), "хук промолчал, а должен был подсказать"
    spec = json.loads(stdout)["hookSpecificOutput"]
    assert spec["hookEventName"] == "PreToolUse"
    assert "permissionDecision" not in spec, "хук не решает за режим доступа"
    assert "updatedInput" not in spec
    return spec["additionalContext"]


def test_advice_reaches_context_without_decision(tmp_path):
    root = _project(tmp_path)
    desc = tmp_path / "d.md"
    desc.write_text("текст без блоков\n")
    context = _context(_run(root, f"yt create --project KIM --summary S --desc {desc}"))
    assert context.startswith("Наблюдения советчика по тексту тикета")
    assert "это не запрет" in context.lower() or "а не запрет" in context
    assert "нет блока «Что делаем»" in context


def test_edit_with_desc_file(tmp_path):
    root = _project(tmp_path)
    desc = tmp_path / "d.md"
    desc.write_text("текст\n")
    assert "нет блока" in _context(_run(root, f"yt edit KIM-1 --desc {desc}"))


def test_literal_desc_text_is_linted(tmp_path):
    root = _project(tmp_path)
    # несуществующий путь yt считает текстом описания (урок KIM-409/410)
    assert "нет блока" in _context(_run(root, "yt create --summary S --desc '/no/such/x.md'"))
    assert "нет блока" in _context(_run(root, 'yt edit KIM-1 --desc "купить молоко"'))


def test_quoted_path_is_unquoted(tmp_path):
    root = _project(tmp_path)
    desc = tmp_path / "d.md"
    desc.write_text("текст\n")
    assert "нет блока" in _context(_run(root, f"yt create --summary S --desc '{desc}'"))


def test_variable_form(tmp_path):
    root = _project(tmp_path)
    desc = tmp_path / "d.md"
    desc.write_text("текст\n")
    assert "нет блока" in _context(_run(root, f"YT=/x/yt-cli/yt; $YT create --summary S --desc {desc}"))


def test_silent_when_linter_has_nothing_to_say(tmp_path):
    root = _project(tmp_path, SILENT)
    desc = tmp_path / "d.md"
    desc.write_text("**Что не так.** x\n**Что делаем.** y\n**Как проверить.** z\n")
    assert _run(root, f"yt create --summary S --desc {desc}") == ""


def test_silent_without_desc(tmp_path):
    root = _project(tmp_path)
    for command in ("yt create --project KIM --summary S",
                    "yt edit KIM-1 --summary X",
                    "yt show KIM-1",
                    "yt stage KIM-1 Test",
                    "cat ticket.md"):
        assert _run(root, command) == "", command


def test_heredoc_is_not_a_command(tmp_path):
    root = _project(tmp_path)
    desc = tmp_path / "d.md"
    desc.write_text("текст\n")
    command = "cat << 'EOF'\nyt create --desc %s\nEOF\nyt stage KIM-1 Test" % desc
    assert _run(root, command) == ""


def test_silent_when_command_writes_the_file_itself(tmp_path):
    root = _project(tmp_path)
    gen = tmp_path / "gen.md"
    command = ("python3 -c \"open('%s','w').write('x')\" && yt create --summary S --desc %s"
               % (gen, gen))
    assert _run(root, command) == ""


def test_silent_without_linter_in_project(tmp_path):
    root = _project(tmp_path, lint=None)
    desc = tmp_path / "d.md"
    desc.write_text("текст\n")
    assert _run(root, f"yt create --summary S --desc {desc}") == ""


def test_silent_when_linter_fails(tmp_path):
    root = _project(tmp_path, BROKEN)
    desc = tmp_path / "d.md"
    desc.write_text("текст\n")
    assert _run(root, f"yt create --summary S --desc {desc}") == ""


def test_desc_with_equals_sign(tmp_path):
    root = _project(tmp_path)
    desc = tmp_path / "d.md"
    desc.write_text("текст\n")
    assert "нет блока" in _context(_run(root, f"yt create --summary S --desc={desc}"))


def test_interpreter_prefix(tmp_path):
    root = _project(tmp_path)
    desc = tmp_path / "d.md"
    desc.write_text("текст\n")
    assert "нет блока" in _context(_run(root, f"python3 /x/yt-cli/yt create --summary S --desc {desc}"))


def test_worktree_falls_back_to_main_checkout(tmp_path):
    """В ворктри симлинк скилла не разрешается — линтер берётся из главного чекаута."""
    main = tmp_path / "main"
    main.mkdir()
    git = ["git", "-C", str(main), "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run(git + ["init", "-q"], check=True)
    skills = main / ".claude" / "skills" / "yt"
    skills.mkdir(parents=True)
    (skills / "ticket-lint.py").write_text("#!/usr/bin/env python3\n" + TALKATIVE)
    subprocess.run(git + ["add", "-A"], check=True)
    subprocess.run(git + ["commit", "-q", "-m", "init"], check=True)
    worktree = tmp_path / "worktrees" / "wt"
    subprocess.run(git + ["worktree", "add", "-q", str(worktree)], check=True)
    shutil.rmtree(worktree / ".claude" / "skills" / "yt")  # как битый симлинк в ворктри
    desc = tmp_path / "d.md"
    desc.write_text("текст\n")
    assert "нет блока" in _context(_run(worktree, f"yt create --summary S --desc {desc}"))


def test_real_linter_end_to_end(tmp_path):
    """С настоящим ticket-lint.py из yt-cli, если он лежит рядом на этой машине."""
    if not REAL_LINT.is_file():
        import pytest
        pytest.skip("yt-cli/skills/yt/ticket-lint.py не найден рядом")
    root = _project(tmp_path, SILENT)
    (root / ".claude" / "skills" / "yt" / "ticket-lint.py").write_text(REAL_LINT.read_text())
    bad = tmp_path / "bad.md"
    bad.write_text("Слайс BE. Волна: KIM-639. Расчёт цены.\nbackend/cells/urls.py\n- [ ] пункт\n")
    context = _context(_run(root, f"yt create --project KIM --summary S --desc {bad}"))
    assert "это слайс, а не история" in context
    assert "пути к файлам (1)" in context
    assert "нет блока «Что не так»" in context

    good = tmp_path / "good.md"
    good.write_text("**Что не так.** нет кнопки\n**Что делаем.** я хочу кнопку удаления\n"
                    "**Как проверить.** нажать — сохранено\n")
    assert _run(root, f"yt create --project KIM --summary S --desc {good}") == ""
