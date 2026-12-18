#!/usr/bin/env python3
"""yt-ticket-guard — PreToolUse: тикет YouTrack по канону с первого раза.

Перехватывает `yt create` / `yt edit --desc …` и прогоняет текст описания
каноническим линтером скилла yt (ticket-lint.py: «Зачем», «Решения владельца»,
«Как проверить», «Границы», UI/UX по маркерам). Ошибка линтера — отказ с его
выводом; предупреждения — на совести автора. Своих правил здесь нет: линтер
один, в скилле, и гвард с ним разойтись не может.

Один механизм на все дома: файл лежит в agent-knowledge/hooks/, в проекте —
симлинк .claude/hooks/yt-ticket-guard.py и строка в .claude/settings.json
(PreToolUse, matcher Bash). Линтер берётся из .claude/skills/yt/ticket-lint.py
проекта (корень — $CLAUDE_PROJECT_DIR); нет скилла — хук молчит.

Отказ только при положительном доказательстве: текст есть, и проверка красная.
Файл --desc нечитаем, описания нет, линтер не смог запуститься — пропускаем.

Срезы волны — короткие тикеты: решения владельца лежат в спеке волны, не в
тикете, полный набор разделов к ним неприменим. Если в проекте есть файл
.claude/yt-wave-prefix (одна строка — префикс тикетов, например `kim`), то
текст со строкой «Волна: <префикс>-NNN» проверяется только на DoD-чеклист
(`- [ ]`), полный линтер по нему не гоняется. Файла нет — все тикеты по
полному канону.

Проверка руками (из корня проекта):
  echo '{"tool_name":"Bash","tool_input":{"command":"yt edit LME-1 --desc t.md"}}' \
    | CLAUDE_PROJECT_DIR="$PWD" python3 .claude/hooks/yt-ticket-guard.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile

# Тела heredoc'ов — не команда (в сценариях может упоминаться «yt create»).
HEREDOC = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?\n.*\n\1(?![\w])", re.S)
# вызов yt: токен, кончающийся на yt, затем create/edit
YT_WRITE = re.compile(r"(?m)(?:^|[;&|]\s*)(\$?[\w./-]*[yY][tT])\s+(create|edit)\b")
DESC = re.compile(r"--desc\s+(\"[^\"]*\"|'[^']*'|\S+)")
CHECKLIST = re.compile(r"(?im)^[ \t]*-[ \t]+\[[ xX]\]")


def wave_prefix(root):
    """Префикс волны проекта или None, если файла настройки нет."""
    try:
        with open(os.path.join(root, ".claude", "yt-wave-prefix"),
                  encoding="utf-8") as handle:
            value = handle.read().strip().lower()
        return value if re.fullmatch(r"[a-z][a-z0-9]*", value) else None
    except (OSError, ValueError):
        return None


def is_wave_slice(text, prefix):
    return re.search(r"(?im)^\s*Волна:\s*" + re.escape(prefix) + r"-\d+", text) is not None


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}, ensure_ascii=False))
    sys.exit(0)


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
    prefix = wave_prefix(root)
    if prefix and is_wave_slice(texts[0], prefix):
        # срез волны — короткий тикет: обязателен только DoD-чеклист
        if not CHECKLIST.search(texts[0]):
            deny("Срез волны без DoD-чеклиста: тикет со строкой «Волна: "
                 + prefix + "-NNN» обязан иметь чеклист (`- [ ]` по каждому\n"
                 "критерию готовности). Дополни описание и повтори.")
        return
    lint = os.path.join(root, ".claude", "skills", "yt", "ticket-lint.py")
    if not os.path.isfile(lint):
        return
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False,
                                         encoding="utf-8") as tmp:
            tmp.write("\n\n---\n\n".join(texts))
            name = tmp.name
    except OSError:
        return
    try:
        r = subprocess.run([sys.executable, lint, name], capture_output=True,
                           text=True, timeout=15)
    except Exception:
        return
    finally:
        try:
            os.unlink(name)
        except OSError:
            pass
    if r.returncode != 0:
        out = (r.stdout or "").strip()
        deny("Тикет не по канону (скилл yt, «Как писать тикет»). Линтер ticket-lint.py:\n"
             + out +
             "\nДополни текст описания и повтори. Без «Зачем», «Решений владельца», "
             "«Как проверить» и «Границ» тикет не уходит.")


if __name__ == "__main__":
    main()
