#!/usr/bin/env python3
"""punct_primer — SessionStart и SubagentStart: три правила русской пунктуации.

Писатель ставит «;», "…" и ... по привычке модели, а punct-lint потом
возвращает ему находки — агент тратит ещё один ход на переправку. Кавычки и
многоточие чинит до записи meta/scripts/punct_fix.py (Astra). Точку с запятой
автоматом не исправить — там нужен выбор, поэтому правило дают писателю заранее.

Всем сессиям и всем сабагентам: около 40 токенов на запуск, на любой машине
и в любом репозитории. Файлы агентов, воркеры в ворктри и сессии в соседних
репозиториях настроек проекта метарепо не видят — правило приходит только так.

Ничего не блокирует: любая неисправность — молча exit 0.

Проверка руками:
  echo '{"hook_event_name":"SessionStart","source":"startup"}' \
    | python3 hooks/punct_primer.py
"""
import json
import sys

RULES = (
    "Пунктуация в русском тексте документов (проверяет линтер при записи): "
    "точка с запятой не ставится — запятая в перечислении или точка и новая фраза. "
    "Кавычки — «ёлочкой». Многоточие — одним знаком «…»."
)


def main():
    try:
        event = str(json.load(sys.stdin).get("hook_event_name") or "")
    except Exception:
        return
    if event not in ("SessionStart", "SubagentStart"):
        return
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": event,
        "additionalContext": RULES,
    }}, ensure_ascii=False))


if __name__ == "__main__":
    main()
