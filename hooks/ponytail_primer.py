#!/usr/bin/env python3
"""ponytail_primer — SubagentStart: режим минимального изменения разработчикам Astra.

Каждому запуску go-developer и console-developer подкладывает текст
skills/ponytail/SKILL.md в контекст (additionalContext). Механика взята из
харнесса SSG (kim-portal/.claude/hooks/subagent-primer.py): просьба «прочитай
такой-то файл» в описании роли срабатывает через раз, текст из хука агент
получает всегда.

Кому не выдаём: ревьюерам, тестерам, писателям доков — «меньше кода» толкает
их в обратную сторону. Остальных агентов хук не трогает.

Ничего не блокирует: любая неисправность — молча exit 0, сабагент работает как
без хука.

Проверка руками:
  echo '{"agent_type":"go-developer","cwd":"'"$PWD"'"}' \
    | python3 hooks/ponytail_primer.py
"""
import json
import os
import select
import sys

AGENTS = ("go-developer", "console-developer")
PONYTAIL = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "..", "skills", "ponytail", "SKILL.md")
LEAD = "Режим работы (skills/ponytail/SKILL.md) — обязательные правила на весь запуск:"


def read_stdin():
    """JSON со stdin, не дольше секунды: хук не должен задерживать запуск."""
    ready, _, _ = select.select([sys.stdin], [], [], 1.0)
    return sys.stdin.read() if ready else ""


def strip_frontmatter(text):
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            return text[end + 4:].lstrip("\n")
    return text


def main():
    try:
        payload = json.loads(read_stdin() or "{}")
    except ValueError:
        return
    if str(payload.get("agent_type") or "").strip() not in AGENTS:
        return
    try:
        with open(PONYTAIL, encoding="utf-8") as handle:
            body = strip_frontmatter(handle.read()).strip()
    except OSError:
        return  # нет файла — выдаём без него
    if not body:
        return
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "SubagentStart",
            "additionalContext": LEAD + "\n" + body,
        }
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
