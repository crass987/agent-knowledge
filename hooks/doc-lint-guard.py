#!/usr/bin/env python3
"""doc-lint-guard — PostToolUse: линтер документов сразу на писателе.

Решение владельца 27.11.2026 («если пишешь и правишь доки — прогоняй линтер,
следи за связями»). После Edit/Write/MultiEdit .md прогоняет линтер вики-графа
проекта и возвращает писателю находки В ПРАВЛЕНОМ ФАЙЛЕ тем же ходом (exit 2 →
stderr виден агенту). Находки в других файлах — одной строкой-счётчиком (их
гейт — общий прогон линтера), чтобы не топить писателя в чужом шуме.

Один механизм на все дома. Этот файл лежит в agent-knowledge/hooks/, в
проекте — строка в .claude/settings.json. Дом без ворктри подключает этот
файл симлинком .claude/hooks/doc-lint-guard.py. Дом с ворктри — лаунчером:
обычный файл с тем же именем ищет этот файл рядом с собой, затем в главном
чекауте того же репозитория (git rev-parse --git-common-dir), затем по
AGENT_KNOWLEDGE_DIR, и запускает его с тем же потоком ввода. Симлинк хука в
ворктри не разрешается: python3 выходит с кодом 2, и сессия теряет Bash
(урок kim-portal, KIM-751). Корень проекта берётся из $CLAUDE_PROJECT_DIR, а
не из расположения файла: симлинк при resolve() уводит в agent-knowledge.

Линтер — tools/lint-wiki.py в корне проекта (симлинк на scripts/lint-wiki.py
этого репо, а в доме с ворктри — лаунчер), правила проекта — в
tools/lint-wiki.json рядом с ним.

Молчит (exit 0): правка не .md, файл вне репо, линтера нет, находок в правленом
файле нет. Ничего не пишет и не правит — только проверяет.

Проверка руками (из корня проекта):
  echo '{"tool_name":"Write","tool_input":{"file_path":"README.md"}}' \
    | CLAUDE_PROJECT_DIR="$PWD" python3 .claude/hooks/doc-lint-guard.py
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

FEEDBACK_TAIL = (
    "Чини немедленно тем же ходом: битая [[цель]] — исправь или убери; "
    "сирота — пролинкуй («Связи»/строка в реестре); незакрытая связь — "
    "уточни цель."
)

EDIT_TOOLS = ("Edit", "Write", "MultiEdit")


def project_root() -> Path:
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env:
        return Path(env).resolve()
    # запасной путь для запуска руками из обычного файла, не симлинка
    return Path(__file__).resolve().parents[2]


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if (data.get("tool_name") or "") not in EDIT_TOOLS:
        return 0
    fp = ((data.get("tool_input") or {}).get("file_path") or "")
    if not fp.endswith(".md"):
        return 0
    p = Path(fp)
    if not p.is_absolute():
        p = Path(os.getcwd()) / p
    p = p.resolve()
    root = project_root()
    lint = root / "tools" / "lint-wiki.py"
    if not lint.exists():
        return 0  # не наш дом
    if root not in p.parents and p != root:
        return 0
    try:
        r = subprocess.run(
            [sys.executable, str(lint)], cwd=str(root),
            capture_output=True, text=True, timeout=25,
        )
    except Exception:
        return 0
    if r.returncode == 0:
        return 0
    lines = (r.stdout or "").splitlines()
    # итоговая строка линтера: «=== lint: N finding(s) ===» или «итого: …»
    total = next((x for x in reversed(lines) if "finding" in x or "итого" in x), "")
    rel = str(p.relative_to(root))
    # путь от корня целиком и с границей: «README.md» не должен совпадать
    # с «…/README.md» — иначе чужая сирота мешает править любой одноимённый файл
    pat = re.compile(r"(?<![\w./\-])" + re.escape(rel) + r"(?![\w./\-])")
    mine = [x for x in lines if pat.search(x)]
    if not mine:
        # правленый файл чист — чужие находки не топим, одна строка-счётчик
        print(f"doc-lint: {p.name} чист; линтер репо: {total.strip()}", file=sys.stderr)
        return 0
    print(f"doc-lint: после правки {rel} линтер нашёл проблемы:", file=sys.stderr)
    for x in mine[:20]:
        print(x, file=sys.stderr)
    print(total, file=sys.stderr)
    print(FEEDBACK_TAIL, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
