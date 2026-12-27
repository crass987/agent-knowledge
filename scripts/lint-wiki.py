#!/usr/bin/env python3
"""lint-wiki — линтер вики-графа. Один механизм на все дома.

Правила проекта — в tools/lint-wiki.json рядом с запускаемым файлом
tools/lint-wiki.py. Запуск:

    python3 tools/lint-wiki.py            # из проекта
    python3 lint-wiki.py --root <корень>  # из любого места

Корень проекта — каталог над tools/, взятым из пути запуска без
разыменования симлинка. Хук doc-lint-guard.py зовёт этот же файл.

Подключение в доме: без ворктри — симлинк tools/lint-wiki.py на этот файл.
С ворктри — лаунчер: обычный файл tools/lint-wiki.py в доме ищет этот файл
рядом с собой, затем в главном чекауте того же репозитория (git rev-parse
--git-common-dir), затем по AGENT_KNOWLEDGE_DIR, и запускает его (образец —
kim-portal, KIM-752). Симлинк в ворктри не разрешается: линтер не находился,
doc-lint-guard молчал на любой правке .md.

Проверки:
  1. Битые [[цели]]: bare-name цели должны совпадать с basename какого-то .md
     проекта, путевые цели [[path/to/file]] — существовать от корня проекта
     или от файла-источника (с суффиксом .md или без).
  2. Неоднозначные цели: bare-name совпадает с несколькими файлами.
  3. Сироты: страницы графовых слоёв без единой входящей [[ссылки]]. В проекте
     с orphan_warn сирота — предупреждение и не влияет на exit.
  4. Пустышки: .md короче 16 байт — след клика по мёртвой ссылке в Obsidian.
  5. Drift копий протокола (drift): файл содержит текст «contains» и не несёт
     «unless_contains».
  6. SPEC-проверки спек (spec): в шапке есть дата, метка «Статус:/Status:» с
     значением из валидного набора и ссылка на тикет <префикс>-<n>, в теле
     есть секции скоупа и нескоупа. Существование тикетов проверяется через
     yt CLI (env YT_CLI, затем yt_cli_fallback, затем PATH). Недоступность YT
     — предупреждение, не находка. Файл с маркером legacy_marker в шапке
     свободен от SPEC-проверок.

Ссылки внутри `кода` и fenced-блоков не считаются.

Ключи tools/lint-wiki.json (неуказанные берутся из DEFAULTS, неизвестный ключ
— ошибка):
  skip.dirs            каталог с таким именем (на любой глубине) вне графа
  skip.dir_prefixes    то же по началу имени
  skip.dir_parts       синоним skip.dirs
  skip.hidden          пропускать каталоги, чьё имя начинается с точки
  graph.root_files     файлы в корне проекта, входящие в граф
  graph.top_layers     каталоги в корне проекта, входящие в граф
  graph.anywhere_layers каталоги на любой глубине, входящие в граф
  graph.exclude_parts  подкаталоги слоёв, выходящие из графа
  graph.exclude_path_contains
                       подстроки относительного пути, выводящие из графа
  graph.exempt_orphans regex имени файла: сиротой не считать
  graph.exempt_stems   имена без расширения (в нижнем регистре): сиротой не
                       считать
  orphan_warn          true — сироты не влияют на exit
  stubs                false — пустышки не проверять
  drift                список {path, contains, unless_contains}
  spec                 null — спеки не проверять, иначе объект
    dir                каталог спек (по умолчанию docs/specs)
    ticket_prefix       префикс тикета в шапке, обязательный ключ
    file_skip          имена файлов (с начала, без регистра) — служебные
                       индексы, не спеки
    legacy_marker      маркер в шапке: спека свободна от проверок
    valid_status       валидные значения статуса
  yt_cli_fallback      путь к yt CLI, если нет YT_CLI

Гейт: 0 находок (exit 1 иначе), ошибки запуска и настройки — exit 2.
"""
import json
import os
import re
import string
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DEFAULTS = {
    "skip": {"dirs": [], "dir_prefixes": [], "dir_parts": [], "hidden": False},
    "graph": {
        "root_files": [], "top_layers": [], "anywhere_layers": [],
        "exclude_parts": [], "exclude_path_contains": [],
        "exempt_orphans": None, "exempt_stems": [],
    },
    "orphan_warn": False,
    "stubs": True,
    "drift": [],
    "spec": None,
    "yt_cli_fallback": "/Users/CraSS/Documents/Code_projects/SSG/yt-cli/yt",
}

SPEC_DEFAULTS = {
    "dir": "docs/specs",
    "ticket_prefix": None,
    "file_skip": ["readme", "index"],
    "legacy_marker": "<!-- spec-lint: legacy -->",
    "valid_status": [
        "draft", "черновик", "постановка", "принята", "accepted", "approved",
        "решение владельца", "реализовано", "done",
    ],
}

FENCE = re.compile(r"^\s*```", re.M)
INLINE_CODE = re.compile(r"`[^`\n]+`")
WIKILINK = re.compile(r"\[\[([^\]#|]+)(?:#[^\]#|]*)?(?:\|[^\]]*)?\]\]")

HEADING_H1 = re.compile(r"^#\s")
HEADING_H23 = re.compile(r"^#{2,3}\s")
HEADER_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{2}\.\d{2}\.\d{4}\b")
STATUS_WORD = re.compile(r"статус|status", re.I)
STATUS_VALUE = re.compile(r"(?:статус|status)\s*:\s*(.*)", re.I)
STATUS_VALUE_NO_COLON = re.compile(r"(?:статус|status)\s+(.*)", re.I)
SCOPE_HEADING = re.compile(r"скоуп|scope", re.I)
NOSCOPE_HEADING = re.compile(r"нескоуп|out of scope|вне скоупа|non-goal", re.I)
YT_TIMEOUT_S = 30


class LintError(Exception):
    """Ошибка запуска или настройки: текст уходит в stderr, exit 2."""


# --- настройка ---

def merge(defaults: dict, given: dict, path: str = "") -> dict:
    """Наложение настройки проекта на значения по умолчанию."""
    out = dict(defaults)
    for key, value in given.items():
        if key not in defaults:
            raise LintError(
                f"неизвестный ключ {path}{key} в tools/lint-wiki.json")
        if isinstance(defaults[key], dict) and isinstance(value, dict):
            out[key] = merge(defaults[key], value, f"{path}{key}.")
        else:
            out[key] = value
    return out


def load_config(root: Path) -> dict:
    cfg_path = root / "tools" / "lint-wiki.json"
    try:
        given = json.loads(cfg_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise LintError(f"нет {cfg_path}: правила проекта лежат в этом файле")
    except json.JSONDecodeError as exc:
        raise LintError(f"{cfg_path}: {exc}")
    if not isinstance(given, dict):
        raise LintError(f"{cfg_path}: ожидается объект JSON")
    cfg = merge(DEFAULTS, given)
    if cfg["spec"] is not None:
        cfg["spec"] = merge(SPEC_DEFAULTS, cfg["spec"], "spec.")
        if not cfg["spec"]["ticket_prefix"]:
            raise LintError("spec.ticket_prefix не задан")
    return cfg


def project_root(args: list[str]) -> Path:
    """args — аргументы без имени скрипта."""
    if len(args) == 2 and args[0] == "--root":
        return Path(args[1]).resolve()
    if args:
        raise LintError("запуск: lint-wiki.py [--root <корень проекта>]")
    # Без resolve(): симлинк уводит в agent-knowledge, а корень — проект
    here = Path(__file__).absolute().parent
    if not (here / "lint-wiki.json").is_file():
        raise LintError(
            "рядом с запускаемым файлом нет tools/lint-wiki.json — "
            "укажи --root <корень проекта>")
    return here.parent


# --- общие проверки ---

def is_excluded(p: Path, root: Path, cfg: dict) -> bool:
    parts = p.relative_to(root).parts
    for part in parts[:-1]:
        skip = cfg["skip"]
        if (skip["hidden"] and part.startswith(".")
                or part in skip["dirs"] or part in skip["dir_parts"]
                or any(part.startswith(x) for x in skip["dir_prefixes"])):
            return True
    return False


def strip_code(text: str) -> str:
    out, in_fence = [], False
    for line in text.splitlines():
        if FENCE.match(line):
            in_fence = not in_fence
            out.append("")
            continue
        out.append("" if in_fence else INLINE_CODE.sub("", line))
    return "\n".join(out)


def link_findings(root: Path, md_files: list, cfg: dict):
    """Битые и неоднозначные цели и карта входящих ссылок."""
    basenames = defaultdict(list)
    for p in md_files:
        basenames[p.stem].append(p)

    inbound: defaultdict[Path, set] = defaultdict(set)
    broken, ambiguous = [], []
    for src in md_files:
        text = strip_code(src.read_text(encoding="utf-8", errors="replace"))
        for target in WIKILINK.findall(text):
            target = target.strip()
            if not target:
                continue
            if "/" in target:  # путевая форма
                cand = [root / target, root / f"{target}.md",
                        src.parent / target, src.parent / f"{target}.md"]
                hit = next((c for c in cand if c.exists()), None)
                if hit is None:
                    broken.append((src, target))
                elif hit.suffix == ".md":
                    inbound[hit].add(src)
            else:  # bare name
                hits = basenames.get(target, [])
                if not hits:
                    broken.append((src, target))
                elif len(hits) > 1:
                    ambiguous.append(
                        (src, target, [str(h.relative_to(root)) for h in hits]))
                else:
                    inbound[hits[0]].add(src)
    return broken, ambiguous, inbound


def in_graph(p: Path, root: Path, graph: dict) -> bool:
    rel = p.relative_to(root)
    posix = rel.as_posix()
    if graph["exempt_orphans"] and re.search(graph["exempt_orphans"], p.name):
        return False
    if p.stem.lower() in graph["exempt_stems"]:
        return False
    if any(s in posix for s in graph["exclude_path_contains"]):
        return False
    parts = rel.parts
    if len(parts) == 1 and p.name in graph["root_files"]:
        return True
    if any(x in parts for x in graph["anywhere_layers"]):
        return True
    return (parts[0] in graph["top_layers"]
            and not any(x in parts for x in graph["exclude_parts"]))


def drift_findings(root: Path, rules: list) -> list:
    found = []
    for rule in rules:
        f = root / rule["path"]
        if not f.exists():
            continue
        txt = f.read_text(encoding="utf-8", errors="replace")
        if rule["contains"] in txt and rule["unless_contains"] not in txt:
            found.append(rule["path"])
    return found


# --- SPEC-проверки спек ---

def spec_header(text: str) -> str:
    """Шапка спеки: строки до первого H2/H3, сама H1-строка в шапку не входит."""
    header_lines = []
    for line in text.splitlines():
        if HEADING_H23.match(line):
            break
        if HEADING_H1.match(line):
            continue
        header_lines.append(line)
    return "\n".join(header_lines)


def status_value(line: str) -> str:
    """Хвост строки-метки: после «Статус:/Status:», либо просто после слова «статус»."""
    m = STATUS_VALUE.search(line) or STATUS_VALUE_NO_COLON.search(line)
    return m.group(1) if m else ""


def check_status(header: str, valid: list) -> list:
    """SPEC-находка по статусу в шапке (или [] — метка есть и значение валидно)."""
    for line in header.splitlines():
        if not STATUS_WORD.search(line):
            continue
        cleaned = status_value(line).replace("*", " ").replace("_", " ")
        words = [w.strip(string.punctuation).lower() for w in cleaned.split()]
        words = [w for w in words if w]
        if not words:
            return ['статус "" не из валидного набора']
        first = words[0]
        if first in valid:
            return []
        # «решение владельца ...» — единственная двусловная метка валидного набора
        if len(words) > 1 and f"{first} {words[1]}" in valid:
            return []
        return [f'статус "{first}" не из валидного набора']
    return ["нет статуса в шапке"]


def static_spec_findings(header: str, text: str, ticket: re.Pattern,
                         valid: list) -> list:
    findings = []
    if not HEADER_DATE.search(header):
        findings.append("нет даты в шапке")
    findings.extend(check_status(header, valid))
    # Нескоуп-заголовок первым: его текст содержит «скоуп»-подстроку,
    # иначе «## Out of Scope» засчитался бы и как скоуп.
    has_scope, has_noscope = False, False
    for line in text.splitlines():
        if not HEADING_H23.match(line):
            continue
        if NOSCOPE_HEADING.search(line):
            has_noscope = True
        elif SCOPE_HEADING.search(line):
            has_scope = True
    if not has_scope:
        findings.append("нет секции скоупа")
    if not has_noscope:
        findings.append("нет секции нескоупа")
    if not ticket.search(header):
        findings.append("нет ссылки на тикет в шапке")
    return findings


def resolve_yt_cli(fallback: str) -> str:
    from_env = os.environ.get("YT_CLI")
    if from_env:
        return from_env
    return fallback if Path(fallback).exists() else "yt"


def yt_show(cli: str, ticket_id: str) -> tuple:
    """Один вызов `yt show <ID>` → ('ok'|'missing'|'error', причина для error)."""
    try:
        proc = subprocess.run(
            [cli, "show", ticket_id],
            capture_output=True, text=True, timeout=YT_TIMEOUT_S,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return ("error", str(exc).strip())
    if proc.returncode == 0:
        return ("ok", "")
    if proc.returncode == 4:  # «не найдено» — штатный ответ CLI про отсутствие тикета
        return ("missing", "")
    detail = (proc.stderr or proc.stdout or "").strip()[:200]
    return ("error", f"exit {proc.returncode}: {detail}")


def check_tickets(cli: str, ids: set) -> dict:
    """Проверка уникальных id: один вызов на id, параллельно, 8 потоков."""
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {tid: pool.submit(yt_show, cli, tid) for tid in sorted(ids)}
        return {tid: f.result() for tid, f in futures.items()}


def spec_findings(root: Path, spec: dict, yt_fallback: str):
    """Возвращает (находки (файл, причина), строки-предупреждения YT)."""
    findings, warnings = [], []
    ticket = re.compile(rf"{re.escape(spec['ticket_prefix'])}-\d+(?![\d-])", re.I)
    spec_files = []
    specs_dir = root / spec["dir"]
    if specs_dir.is_dir():
        for p in sorted(specs_dir.rglob("*.md")):
            if not p.name.lower().startswith(tuple(spec["file_skip"])):
                spec_files.append(p)

    static_by_file, tickets_by_file = [], {}
    for p in spec_files:
        text = strip_code(p.read_text(encoding="utf-8", errors="replace"))
        header = spec_header(text)
        if spec["legacy_marker"] in header:
            continue  # legacy-спека: все SPEC-проверки пропущены
        static_by_file.append(
            (p, static_spec_findings(header, text, ticket, spec["valid_status"])))
        tickets_by_file[p] = {m.group(0).upper() for m in ticket.finditer(text)}

    all_ids = set().union(*tickets_by_file.values()) if tickets_by_file else set()
    yt_results = {}
    if all_ids:
        yt_results = check_tickets(resolve_yt_cli(yt_fallback), all_ids)
        if not any(r[0] in ("ok", "missing") for r in yt_results.values()):
            # Ни один вызов не дошёл до CLI — YT недоступен, это не находка
            first = sorted(all_ids)[0]
            warnings.append(
                f" YT        недоступен ({yt_results[first][1]})"
                f" — проверка существования {len(all_ids)} тикет-id пропущена")
            yt_results = {}
        else:
            for tid in sorted(all_ids):
                outcome, detail = yt_results[tid]
                if outcome == "error":
                    warnings.append(f" YT        {tid}: {detail} — id пропущен")

    for p, static in static_by_file:
        for reason in static:
            findings.append((p, reason))
        for tid in sorted(tickets_by_file[p]):
            if yt_results.get(tid, ("skip", ""))[0] == "missing":
                findings.append((p, f"тикет {tid} не найден в YT"))
    return findings, warnings


# --- прогон ---

def lint(root: Path):
    """Возвращает (строки вывода, exit-код): 0 — чисто, 1 — есть находки."""
    cfg = load_config(root)
    md_files = [p for p in root.rglob("*.md") if not is_excluded(p, root, cfg)]

    broken, ambiguous, inbound = link_findings(root, md_files, cfg)
    graph = cfg["graph"]
    orphans = sorted(
        p for p in md_files if in_graph(p, root, graph) and not inbound.get(p))
    drift = drift_findings(root, cfg["drift"])
    stubs = [p for p in md_files if p.stat().st_size < 16] if cfg["stubs"] else []
    spec, warnings = spec_findings(root, cfg["spec"], cfg["yt_cli_fallback"]) \
        if cfg["spec"] else ([], [])

    lines = [f" scanned {len(md_files)} md files"]
    lines += warnings
    label = "ORPHAN(warn)" if cfg["orphan_warn"] else "ORPHAN"
    for src, target in broken:
        lines.append(f" BROKEN    [[{target}]]  in {src.relative_to(root)}")
    for src, target, hits in ambiguous:
        lines.append(
            f" AMBIGUOUS [[{target}]] in {src.relative_to(root)} → {hits}")
    for p in orphans:
        lines.append(f" {label:<9} {p.relative_to(root)}")
    for d in drift:
        lines.append(f" DRIFT     {d}")
    for p in stubs:
        lines.append(
            f" STUB      {p.relative_to(root)} — {p.stat().st_size} байт, пустышка")
    for p, reason in spec:
        lines.append(f" SPEC      {p.relative_to(root)} — {reason}")

    orphan_findings = 0 if cfg["orphan_warn"] else len(orphans)
    total = len(broken) + len(ambiguous) + orphan_findings + len(drift) \
        + len(stubs) + len(spec)
    extras = [f"+{len(stubs)} stubs", f"+{len(spec)} spec"]
    if cfg["orphan_warn"]:
        extras.append(f"+{len(orphans)} orphan-warn")
    lines.append(
        f" === lint: {len(broken)} broken, {len(ambiguous)} ambiguous, "
        f"{orphan_findings} orphans, {len(drift)} drift "
        f"({', '.join(extras)}; {total} finding(s)) ===")
    return lines, 1 if total else 0


def main(argv: list[str]) -> int:
    try:
        lines, code = lint(project_root(argv))
    except LintError as exc:
        print(f"lint-wiki: {exc}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
