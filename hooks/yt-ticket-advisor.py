#!/usr/bin/env python3
"""yt-ticket-advisor — PreToolUse: наблюдения советчика по тексту тикета.

Перехватывает `yt create` / `yt edit --desc …`, прогоняет текст описания
линтером скилла yt (ticket-lint.py) и передаёт его наблюдения модели полем
additionalContext — рядом с результатом команды. Ничего не блокирует и ничего
не разрешает: проверка команды остаётся за режимом доступа.

Совет, а не запрет: гейт, который отказывал на ошибках линтера, заставлял
агентов писать под линтер, а не по сути (урок Астры, решение владельца
2026-12-26). Линтер видит форму, смысл проверяют автор и независимый критик.
Своих правил здесь нет: линтер один, в скилле.

Один механизм на все дома: файл лежит в agent-knowledge/hooks/, строка в
.claude/settings.json проекта (PreToolUse, matcher Bash). Дом без ворктри
подключает его симлинком .claude/hooks/yt-ticket-advisor.py. Дом с ворктри —
лаунчером: обычный файл с тем же именем у себя ищет этот файл рядом с собой,
затем в главном чекауте того же репозитория, затем по AGENT_KNOWLEDGE_DIR, и
запускает его с тем же потоком ввода (образец — kim-portal, KIM-751).
Симлинк в ворктри не разрешается: python3 выходит с кодом 2, и сессия в
ворктри теряет Bash.

Линтер берётся из .claude/skills/yt/ticket-lint.py проекта (корень —
$CLAUDE_PROJECT_DIR). В ворктри относительный симлинк скилла не разрешается —
тогда линтер ищется в главном чекауте того же репозитория
(git rev-parse --git-common-dir). Нет линтера — хук молчит.

Говорит только при положительном доказательстве: текст есть, линтер
запустился и написал наблюдения. Файл --desc нечитаем, описания нет, линтер
не смог запуститься, замечаний нет — молча exit 0.

Проверка руками (из корня проекта):
  echo '{"tool_name":"Bash","tool_input":{"command":"yt edit KIM-1 --desc t.md"}}' \
    | CLAUDE_PROJECT_DIR="$PWD" python3 .claude/hooks/yt-ticket-advisor.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile

# Тела heredoc'ов — не команда (в сценариях может упоминаться «yt create»).
HEREDOC = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?\n.*\n\1(?![\w])", re.S)
# вызов yt: токен, кончающийся на yt (можно с интерпретатором), затем create/edit
YT_WRITE = re.compile(r"(?m)(?:^|[;&|]\s*)(?:(?:python3?|bash|sh)\s+)?"
                      r"(\$?[\w./-]*[yY][tT])\s+(create|edit)\b")
DESC = re.compile(r"--desc(?:\s+|=)(\"[^\"]*\"|'[^']*'|\S+)")

LEAD = ("Наблюдения советчика по тексту тикета (скилл yt, «Как писать тикет»). "
        "Это наблюдения о форме, а не запрет: решает автор, текст под них не "
        "подгоняют — расхождение объясняют по сути.")


def desc_texts(cmd):
    """Тексты --desc: существующий файл → содержимое, иначе литеральный текст."""
    texts = []
    for m in DESC.finditer(cmd):
        raw = m.group(1)
        value = raw[1:-1] if raw[:1] in "\"'" else raw
        path = os.path.expanduser(value.strip())
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8", errors="replace") as handle:
                    texts.append(handle.read())
                continue
            except OSError:
                continue  # нечитаем — не доказательство
        if path in cmd.replace(raw, "", 1):
            continue  # команду сама пишет этот файл: в момент хука его ещё нет
        texts.append(value)
    return texts


def advisor_paths(root):
    """Где искать линтер: проект, затем его главный чекаут (для ворктри)."""
    yield os.path.join(root, ".claude", "skills", "yt", "ticket-lint.py")
    try:
        common = subprocess.run(["git", "-C", root, "rev-parse", "--git-common-dir"],
                                capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        return
    if common:
        main = os.path.dirname(os.path.abspath(os.path.join(root, common)))
        if os.path.abspath(main) != os.path.abspath(root):
            yield os.path.join(main, ".claude", "skills", "yt", "ticket-lint.py")


def advice(root, texts):
    """Наблюдения линтера по текстам описаний или пустая строка."""
    lint = next((path for path in advisor_paths(root) if os.path.isfile(path)), None)
    if lint is None:
        return ""
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False,
                                         encoding="utf-8") as tmp:
            tmp.write("\n\n---\n\n".join(texts))
            name = tmp.name
    except OSError:
        return ""
    try:
        r = subprocess.run([sys.executable, lint, name, "--quiet-ok"],
                           capture_output=True, text=True, timeout=15)
    except Exception:
        return ""
    finally:
        try:
            os.unlink(name)
        except OSError:
            pass
    if r.returncode != 0:
        return ""
    return (r.stdout or "").strip()


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    cmd = str((data.get("tool_input") or {}).get("command") or "")
    cmd = HEREDOC.sub("", cmd)
    if not YT_WRITE.search(cmd):
        return
    texts = desc_texts(cmd)
    if not texts:
        return
    root = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    notes = advice(root, texts)
    if not notes:
        return
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "additionalContext": LEAD + "\n" + notes,
    }}, ensure_ascii=False))


if __name__ == "__main__":
    main()
