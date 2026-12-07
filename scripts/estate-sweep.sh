#!/bin/sh
# estate-sweep.sh — сверка поместья с meta/ESTATE.md.
# Сам удаляет ТОЛЬКО tmp-класс (TTL 7 дней) и рабочие файлы волн (TTL 30 дней,
# решение владельца 2026-12-07). Остальные классы — кандидат-лист, решает владелец.
# Использование: estate-sweep.sh [путь-к-Astra] [путь-к-агент-ноутбук tmp-каталогу]

# Путь берётся из аргумента или $ASTRA; значение по умолчанию — только для этой машины.
ASTRA="${1:-${ASTRA:-$HOME/Documents/Code_projects/Astra}}"
DRY="${DRY:-0}"   # DRY=1 — ничего не удалять, только показать

sweep_class() {  # $1 = заголовок, $2 = TTL в днях, остальное — пути
  title="$1"; ttl="$2"; shift 2
  echo "== $title (TTL $ttl дней) =="
  found=0
  for f in "$@"; do
    [ -e "$f" ] || continue
    found=1
    # свежий, если внутри есть файл моложе TTL; у пустого файла/каталога свежих нет
    if [ -n "$(find "$f" -type f ! -mtime +"$ttl" 2>/dev/null)" ]; then
      echo "свежий: $f"
    elif [ -n "$(git -C "$ASTRA" ls-files -- "$f" 2>/dev/null)" ]; then
      echo "в гите, не трогаю: $f"
    elif [ "$DRY" = "1" ]; then
      echo "ПРОСРОЧЕН (не удалён, DRY): $f"
    else
      rm -rf "$f" && echo "удалён: $f"
    fi
  done
  [ "$found" = "0" ] && echo "пусто"
  echo
}

sweep_class "tmp-класс" 7 "$ASTRA"/.claude/tmp-*

# Рабочие файлы волн в .claude/ (wave*: брифы, тексты MR, ретро, папки волн; HANDOFF-*).
# Живое из хэндоффа тимлид уносит в папку инициативы при закрытии волны, остальное — расходник.
sweep_class "рабочие файлы волн" 30 "$ASTRA"/.claude/wave* "$ASTRA"/.claude/HANDOFF-*

echo "== кандидаты 30 дней (только список, решает владелец) =="
find "$ASTRA" -maxdepth 1 -name "*.tgz" -mtime +30 2>/dev/null | sed 's/^/бандл: /'
find "$ASTRA"/.claude -maxdepth 1 \( -name "HANDOFF-*" -o -name "PILOT-*" \) -mtime +30 2>/dev/null | sed 's/^/handoff: /'
find "$ASTRA" -maxdepth 1 -name "*.yml" ! -name "repos.yml" -mtime +30 2>/dev/null | sed 's/^/корень yml: /'
echo "== конец сверки =="
