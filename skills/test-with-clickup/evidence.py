#!/usr/bin/env python3
"""Evidence helper for test-with-clickup.

  evidence.py call <out-file> <METHOD> <URL> [-H 'Key: value']... [-d JSON | -d @file]
                   [--storage-state <playwright-storage-state.json>]
  evidence.py redact <file>...
  evidence.py html <run-dir>
"""

import argparse
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

SECRET_HEADER = re.compile(r"authorization|cookie|token|secret|api[-_]?key|session", re.I)
SECRET_KEY = re.compile(r"password|passwd|token|secret|api[-_]?key|authorization|cookie", re.I)
REDACTED = "<redacted>"


def redact_json(value):
    if isinstance(value, dict):
        return {k: REDACTED if SECRET_KEY.search(k) else redact_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_json(v) for v in value]
    return value


def format_body(raw: str) -> str:
    if not raw:
        return "(empty)"
    try:
        return json.dumps(redact_json(json.loads(raw)), indent=2, ensure_ascii=False)
    except ValueError:
        return redact_text(raw)


def format_headers(headers) -> str:
    return "\n".join(f"{k}: {REDACTED if SECRET_HEADER.search(k) else v}" for k, v in headers) or "(none)"


# Covers header lines, JSON pairs and bearer tokens in files saved by other tools
# (Playwright network dumps), where the structure is not known in advance.
def redact_text(text: str) -> str:
    text = re.sub(r"(?im)^(\s*(?:[-*]\s+)?[\w-]*(?:authorization|cookie|token|secret|api[-_]?key|session)[\w-]*\s*:\s*).+$",
                  rf"\1{REDACTED}", text)
    text = re.sub(r'(?i)("name"\s*:\s*"[\w-]*(?:authorization|cookie|token|secret|api[-_]?key|session|password|passwd)[\w-]*"\s*,\s*"value"\s*:\s*)"[^"]*"',
                  rf'\1"{REDACTED}"', text)
    text = re.sub(r'(?i)("[\w-]*(?:password|passwd|token|secret|api[-_]?key|authorization|cookie)[\w-]*"\s*:\s*)"[^"]*"',
                  rf'\1"{REDACTED}"', text)
    text = re.sub(r"(?i)([?&][\w-]*(?:token|secret|api[-_]?key|signature|session|password|passwd|pwd)[\w-]*=)[^&\s\"']+",
                  rf"\1{REDACTED}", text)
    text = re.sub(r"(?i)((?:^|[?&])[\w-]*(?:password|passwd|pwd)[\w-]*=)[^&\s\"']+",
                  rf"\1{REDACTED}", text)
    return re.sub(r"(?i)\bbearer\s+[\w.~+/=-]+", f"Bearer {REDACTED}", text)


def cookie_header(storage_state: Path, url: str) -> str | None:
    host = urlsplit(url).hostname or ""
    cookies = json.loads(storage_state.read_text()).get("cookies", [])
    matching = [c for c in cookies if host == c["domain"].lstrip(".") or host.endswith(c["domain"])]
    return "; ".join(f"{c['name']}={c['value']}" for c in matching) or None


def call(args):
    headers = [tuple(part.strip() for part in h.split(":", 1)) for h in args.header]
    if args.storage_state:
        cookies = cookie_header(Path(args.storage_state), args.url)
        if cookies:
            headers.append(("Cookie", cookies))

    body = args.data
    if body and body.startswith("@"):
        body = Path(body[1:]).read_text()
    if body and not any(k.lower() == "content-type" for k, _ in headers):
        headers.append(("Content-Type", "application/json"))

    request = urllib.request.Request(args.url, data=body.encode() if body else None,
                                     method=args.method.upper(), headers=dict(headers))
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=args.timeout) as response:
            status, reason, resp_headers, raw = response.status, response.reason, response.getheaders(), response.read()
    except urllib.error.HTTPError as error:
        status, reason, resp_headers, raw = error.code, error.reason, error.headers.items(), error.read()
    except urllib.error.URLError as error:
        status, reason, resp_headers, raw = 0, f"connection failed: {error.reason}", [], b""
    elapsed_ms = round((time.monotonic() - started) * 1000)

    log = "\n".join([
        f"# {args.method.upper()} {args.url}",
        f"Time: {time.strftime('%Y-%m-%d %H:%M:%S %z')}",
        "",
        "## Request headers", format_headers(headers),
        "", "## Request body", format_body(body or ""),
        "", f"## Response: {status} {reason} ({elapsed_ms} ms)",
        "", "## Response headers", format_headers(resp_headers),
        "", "## Response body", format_body(raw.decode(errors="replace")),
        "",
    ])
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(log)
    print(log)
    print(f"Saved: {out}")


def redact(args):
    for name in args.files:
        path = Path(name)
        path.write_text(redact_text(path.read_text(errors="replace")))
        print(f"Redacted: {path}")


VIDEO_EXT = {".webm", ".mp4"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
TEXT_EXT = {".txt", ".json", ".log"}
NOT_EVIDENCE = re.compile(r"^(server-.*|commit\.txt|.*\.(md|html))$")
EVIDENCE_GROUP = re.compile(r"^([A-Za-z]+(?:_[A-Za-z0-9]+)*\d*)(?=[-.a-z])")
MAX_INLINE_TEXT = 50_000

CASE_COLUMNS = {
    "test": re.compile(r"^(test|title|สิ่งที่เทส)$", re.I),
    "expected": re.compile(r"expected|คาดหวัง", re.I),
    "actual": re.compile(r"actual|จริง|ผลที่ได้", re.I),
    "result": re.compile(r"^(result|ผล)$", re.I),
}

INLINE = re.compile(
    r"(?P<code>`[^`]+`)"
    r"|\[(?P<text>[^\]]+)\]\((?P<href>[^)\s]+)\)"
    r"|(?P<url>https?://[^\s<|)]+)"
    r"|\*\*(?P<bold>.+?)\*\*"
)
RESULT = re.compile(r"(✅|❌|⚠️|⏭)(\s(?:pass|fail|blocked|not run))?")
RESULT_CLASS = {"✅": "pass", "❌": "fail", "⚠️": "blocked", "⏭": "skip"}


def link(href: str, label: str) -> str:
    target = ' target="_blank" rel="noopener"' if href.startswith("http") else ""
    return f'<a href="{href}"{target}>{label}</a>'


def inline_md(text: str) -> str:
    def replace(match):
        if match["code"]:
            return f"<code>{match['code'][1:-1]}</code>"
        if match["href"]:
            return link(match["href"], inline_md(match["text"]))
        if match["url"]:
            return link(match["url"], match["url"])
        return f"<strong>{inline_md(match['bold'])}</strong>"

    rendered = INLINE.sub(replace, html.escape(text, quote=False))
    return RESULT.sub(lambda m: f'<span class="badge {RESULT_CLASS[m[1]]}">{m[0]}</span>', rendered)


def table_cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def read_table(lines: list[str], i: int) -> tuple[list[list[str]], int]:
    rows = []
    while i < len(lines) and lines[i].lstrip().startswith("|"):
        if not re.match(r"^\s*\|[\s|:-]+\|\s*$", lines[i]):
            rows.append(table_cells(lines[i]))
        i += 1
    return rows, i


def markdown_tables(markdown: str) -> list[list[list[str]]]:
    tables, lines, i = [], markdown.splitlines(), 0
    while i < len(lines):
        if lines[i].lstrip().startswith("|"):
            rows, i = read_table(lines, i)
            tables.append(rows)
        else:
            i += 1
    return tables


def case_columns(header: list[str]) -> dict[str, int]:
    if not header or header[0] != "ID":
        return {}
    return {key: next(i for i, name in enumerate(header) if pattern.search(name))
            for key, pattern in CASE_COLUMNS.items()
            if any(pattern.search(name) for name in header)}


def test_cases(markdown: str) -> dict[str, dict[str, str]]:
    cases: dict[str, dict[str, str]] = {}
    for header, *body in (t for t in markdown_tables(markdown) if t):
        columns = case_columns(header)
        for row in body:
            case = cases.setdefault(row[0], {})
            for key, index in columns.items():
                if index < len(row):
                    case.setdefault(key, row[index])
    return cases


def insert_column(rows: list[list[str]], at: int, name: str, values: list[str]) -> list[list[str]]:
    header, *body = rows
    return [header[:at] + [name] + header[at:]] + [row[:at] + [v] + row[at:] for row, v in zip(body, values)]


# Reports written before the Test and Expected result columns existed take them from spec.md.
def add_spec_columns(rows: list[list[str]], cases: dict[str, dict[str, str]]) -> list[list[str]]:
    columns = case_columns(rows[0])
    if "result" not in columns:
        return rows
    for key, name, at in (("expected", "Expected result", columns["result"]), ("test", "Test", 1)):
        values = [cases.get(row[0], {}).get(key, "") for row in rows[1:]]
        if key not in columns and any(values):
            rows = insert_column(rows, at, name, values)
    return rows


def table_html(rows: list[list[str]], groups: set[str]) -> str:
    head, *body = rows
    def cell(text: str) -> str:
        ids = re.split(r",\s*", text)
        if not all(i in groups for i in ids):
            return inline_md(text)
        return ", ".join(link(f"#ev-{i}", i) for i in ids)

    column_class = {index: f' class="col-{key}"' for key, index in case_columns(head).items()}
    return ('<div class="table"><table><thead><tr>'
            + "".join(f"<th{column_class.get(i, '')}>{inline_md(c)}</th>" for i, c in enumerate(head))
            + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td>{cell(c)}</td>" for c in row) + "</tr>" for row in body)
            + "</tbody></table></div>")


def markdown_to_html(markdown: str, groups: set[str], cases: dict[str, dict[str, str]]) -> str:
    out, lines, i = [], markdown.splitlines(), 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif heading := re.match(r"^(#{1,4})\s+(.*)", line):
            level = len(heading[1])
            out.append(f"<h{level}>{inline_md(heading[2])}</h{level}>")
            i += 1
        elif line.lstrip().startswith("|"):
            rows, i = read_table(lines, i)
            out.append(table_html(add_spec_columns(rows, cases), groups))
        elif re.match(r"^\s*([-*]|\d+\.)\s", line):
            tag = "ol" if re.match(r"^\s*\d+\.", line) else "ul"
            items = []
            while i < len(lines) and (item := re.match(r"^\s*(?:[-*]|\d+\.)\s+(.*)", lines[i])):
                items.append(f"<li>{inline_md(item[1])}</li>")
                i += 1
            out.append(f"<{tag}>{''.join(items)}</{tag}>")
        else:
            para = []
            while i < len(lines) and lines[i].strip() and not re.match(r"^\s*(#|\||[-*]\s|\d+\.\s)", lines[i]):
                para.append(inline_md(lines[i].strip()))
                i += 1
            out.append(f"<p>{'<br>'.join(para)}</p>")
    return "\n".join(out)


def test_case_order(name: str):
    letters = re.match(r"[A-Za-z]+", name)[0]
    number = re.search(r"\d+$", name)
    stem = name[:number.start()] if number else name
    return (letters != "TC", letters, stem, int(number[0]) if number else 0)


def evidence_groups(run: Path) -> dict[str, list[Path]]:
    groups: dict[str, list[Path]] = {}
    for path in sorted(run.iterdir(), key=lambda p: p.name):
        if not path.is_file() or NOT_EVIDENCE.match(path.name):
            continue
        if match := EVIDENCE_GROUP.match(path.name):
            groups.setdefault(match[1], []).append(path)
    return dict(sorted(groups.items(), key=lambda kv: test_case_order(kv[0])))


def case_summary_html(case: dict[str, str]) -> str:
    labels = (("test", "Test"), ("expected", "Expected result"), ("actual", "Actual result"))
    rows = [(label, case[key]) for key, label in labels if case.get(key)]
    if not rows:
        return ""
    return '<dl class="case">' + "".join(
        f"<dt>{label}</dt><dd>{inline_md(text)}</dd>" for label, text in rows) + "</dl>"


def evidence_html(name: str, files: list[Path], case: dict[str, str]) -> str:
    src = lambda p: html.escape(p.name)
    videos = [p for p in files if p.suffix.lower() in VIDEO_EXT]
    images = [p for p in files if p.suffix.lower() in IMAGE_EXT]
    texts = [p for p in files if p.suffix.lower() in TEXT_EXT and p.stat().st_size <= MAX_INLINE_TEXT]
    others = [p for p in files if p not in videos + images + texts]
    result = inline_md(case["result"]) if case.get("result") else ""
    parts = [f'<section class="evidence" id="ev-{name}"><h3>{name} {result}</h3>', case_summary_html(case)]
    parts += [f'<figure class="video"><video controls preload="metadata" src="{src(p)}"></video>'
              f"<figcaption>{src(p)}</figcaption></figure>" for p in videos]
    if images:
        parts.append('<div class="shots">' + "".join(
            f'<a href="{src(p)}" target="_blank"><figure><img loading="lazy" src="{src(p)}" alt="{src(p)}">'
            f"<figcaption>{src(p)}</figcaption></figure></a>" for p in images) + "</div>")
    for p in texts:
        body = html.escape(p.read_text(errors="replace"))
        parts.append(f"<details><summary>{src(p)}</summary><pre>{body}</pre></details>")
    if others:
        parts.append('<ul class="files">' + "".join(
            f'<li><a href="{src(p)}">{src(p)}</a> <span>{p.stat().st_size // 1024 or 1} KB</span></li>'
            for p in others) + "</ul>")
    parts.append("</section>")
    return "\n".join(parts)


PAGE_CSS = """
:root{--bg:#f7f7f5;--card:#fff;--text:#1f2328;--muted:#656d76;--line:#d8dee4;--code:#eff1f3;
--pass:#1a7f37;--pass-bg:#dafbe1;--fail:#cf222e;--fail-bg:#ffebe9;--blocked:#9a6700;--blocked-bg:#fff8c5;
--skip:#57606a;--skip-bg:#eaeef2;--link:#0969da}
@media (prefers-color-scheme:dark){:root{--bg:#0d1117;--card:#161b22;--text:#e6edf3;--muted:#8d96a0;
--line:#30363d;--code:#262c36;--pass:#3fb950;--pass-bg:#12261e;--fail:#f85149;--fail-bg:#2d1214;
--blocked:#d29922;--blocked-bg:#2b2111;--skip:#8d96a0;--skip-bg:#21262d;--link:#4493f8}}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--text);
font:16px/1.65 -apple-system,BlinkMacSystemFont,"Sukhumvit Set","Noto Sans Thai","Segoe UI",sans-serif}
main{max-width:1200px;margin:0 auto;padding:32px 16px 80px}
h1{font-size:1.7rem;margin:0 0 24px}
h2{font-size:1.25rem;margin:40px 0 12px;padding-bottom:6px;border-bottom:1px solid var(--line)}
h3{margin:0 0 12px}
a{color:var(--link)}
code{background:var(--code);padding:1px 6px;border-radius:5px;font-size:.88em}
.table{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:10px}
table{border-collapse:collapse;width:100%}
th,td{padding:10px 12px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{background:var(--code);font-weight:600;white-space:nowrap}
tr:last-child td{border-bottom:0}
.badge{display:inline-block;padding:1px 9px;border-radius:999px;font-weight:600;white-space:nowrap;font-size:.9em}
.badge.pass{color:var(--pass);background:var(--pass-bg)}
.badge.fail{color:var(--fail);background:var(--fail-bg)}
.badge.blocked{color:var(--blocked);background:var(--blocked-bg)}
.badge.skip{color:var(--skip);background:var(--skip-bg)}
.evidence{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px;margin:16px 0;
scroll-margin-top:16px}
.evidence:target{outline:2px solid var(--link)}
figure{margin:0}
figcaption{color:var(--muted);font-size:.85rem;margin-top:4px;word-break:break-all}
.video{margin-bottom:16px}
video{width:100%;max-height:70vh;background:#000;border-radius:8px}
.shots{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px;margin-bottom:16px}
.shots a{text-decoration:none}
.shots img{width:100%;height:170px;object-fit:cover;object-position:top;border:1px solid var(--line);border-radius:8px}
details{border:1px solid var(--line);border-radius:8px;margin:8px 0}
summary{cursor:pointer;padding:8px 12px;font-family:ui-monospace,Menlo,monospace;font-size:.9rem}
pre{margin:0;padding:12px;overflow-x:auto;background:var(--code);border-top:1px solid var(--line);
font-size:.82rem;line-height:1.5}
th.col-test{min-width:200px}
th.col-expected,th.col-actual{min-width:240px}
.evidence h3 .badge{font-size:.8rem;vertical-align:middle;margin-left:6px}
.case{display:grid;grid-template-columns:max-content 1fr;gap:6px 16px;margin:0 0 16px;padding:12px 16px;
background:var(--code);border-radius:8px}
.case dt{font-weight:600;color:var(--muted)}
.case dd{margin:0}
.files{margin:8px 0 0;padding-left:20px}
.files span{color:var(--muted);font-size:.85rem}
@media (max-width:600px){.case{grid-template-columns:1fr}.case dd{margin-bottom:8px}}
.to-top{position:fixed;right:20px;bottom:20px;width:48px;height:48px;border-radius:50%;display:grid;
place-items:center;background:var(--link);color:#fff;font-size:22px;text-decoration:none;
box-shadow:0 4px 14px rgba(0,0,0,.25);opacity:0;pointer-events:none;transition:opacity .2s}
.to-top.show{opacity:.9;pointer-events:auto}
.to-top:hover{opacity:1}
"""

TO_TOP_SCRIPT = """
const toTop = document.querySelector('.to-top');
addEventListener('scroll', () => toTop.classList.toggle('show', scrollY > 400), {passive: true});
toTop.addEventListener('click', event => {
  event.preventDefault();
  scrollTo({top: 0, behavior: 'smooth'});
});
"""


def build_html(args):
    run = Path(args.run_dir)
    report_md = (run / "report.md").read_text()
    groups = evidence_groups(run)
    cases = test_cases(report_md)
    spec = run.parent / "spec.md"
    if spec.exists():
        for case_id, spec_case in test_cases(spec.read_text()).items():
            if case_id in cases:
                for key in ("test", "expected"):
                    if spec_case.get(key):
                        cases[case_id].setdefault(key, spec_case[key])
    names = set(groups) | {c for c, case in cases.items() if case and re.match(r"[A-Za-z]", c)}
    cards = {name: groups.get(name, []) for name in sorted(names, key=test_case_order)}
    title_match = re.search(r"^#\s+(.*)", report_md, re.M)
    title = html.escape(title_match[1] if title_match else run.name)
    page = f"""<!doctype html>
<html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>{PAGE_CSS}</style></head>
<body><main id="top">
{markdown_to_html(report_md, set(cards), cases)}
<h2>Evidence</h2>
{"".join(evidence_html(name, files, cases.get(name, {})) for name, files in cards.items())}
</main>
<a class="to-top" href="#top" title="กลับขึ้นบน" aria-label="กลับขึ้นบน">↑</a>
<script>{TO_TOP_SCRIPT}</script>
</body></html>
"""
    out = run / "report.html"
    out.write_text(page)
    print(f"Saved: {out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(required=True)

    p_call = sub.add_parser("call")
    p_call.add_argument("out")
    p_call.add_argument("method")
    p_call.add_argument("url")
    p_call.add_argument("-H", "--header", action="append", default=[])
    p_call.add_argument("-d", "--data")
    p_call.add_argument("--storage-state")
    p_call.add_argument("--timeout", type=float, default=60)
    p_call.set_defaults(run=call)

    p_redact = sub.add_parser("redact")
    p_redact.add_argument("files", nargs="+")
    p_redact.set_defaults(run=redact)

    p_html = sub.add_parser("html")
    p_html.add_argument("run_dir")
    p_html.set_defaults(run=build_html)

    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    sys.exit(main())
