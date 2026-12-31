"""Serialize portable reports with escaped HTML and literal CSV text."""

import csv
import html
import json
from pathlib import Path
from typing import Any


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False, allow_nan=False)
    return str(value)


def _csv_cell(value: Any) -> str:
    text = _cell(value)
    # Preserve numeric types and neutralize spreadsheet formulas in input text.
    if isinstance(value, str) and text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def write_reports(
    out: Path, title: str, payload: dict, columns: list[str], rows: list[dict]
) -> None:
    """Write a JSON record, a CSV table and a self-contained HTML dashboard."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    with (out / "report.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        writer.writerows(
            [_csv_cell(row.get(column)) for column in columns] for row in rows
        )

    def safe(value: Any) -> str:
        return html.escape(_cell(value))

    metrics = "".join(
        f"<div><span>{safe(key.replace('_', ' '))}</span><strong>{safe(value)}</strong></div>"
        for key, value in payload["summary"].items()
        if not isinstance(value, (dict, list))
    )
    details = "".join(
        f"<section><h2>{safe(key.replace('_', ' ').title())}</h2><pre>{safe(value)}</pre></section>"
        for key, value in payload["summary"].items()
        if isinstance(value, (dict, list))
    )
    table = "".join(
        "<tr>"
        + "".join(f"<td>{safe(row.get(column))}</td>" for column in columns)
        + "</tr>"
        for row in rows
    )
    heading = "".join(
        f'<th scope="col">{safe(column.replace("_", " "))}</th>' for column in columns
    )
    body = f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{safe(title)}</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f2f6f6;color:#102d34;font:16px system-ui}}
main{{max-width:1280px;margin:auto;padding:40px 24px}}
header{{border-top:5px solid #007c72;padding:24px 0}}h1{{font-size:clamp(30px,5vw,48px);margin:0}}
p{{line-height:1.55}}.metrics{{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:12px}}
.metrics div,section{{background:white;padding:16px;border:1px solid #cbdcdb;border-radius:8px}}
span,strong{{display:block}}strong{{font-size:24px;overflow-wrap:anywhere}}span{{color:#466367}}
.layout{{display:grid;grid-template-columns:repeat(auto-fit,minmax(275px,1fr));gap:12px;margin:14px 0}}
pre{{white-space:pre-wrap;font-size:14px}}h2{{margin:0 0 9px;font-size:19px}}
.scroll{{overflow:auto;border:1px solid #cbdcdb;border-radius:6px}}
table{{border-collapse:collapse;width:100%;background:white}}td,th{{text-align:left;vertical-align:top;
padding:11px;border-bottom:1px solid #dbe8e7;min-width:75px}}th{{background:#e1efed}}
input{{padding:9px;font:inherit;margin:8px 0 12px;max-width:100%}}label{{font-weight:600}}
</style>
<main>
<header><h1>{safe(title)}</h1><p>{safe(payload["note"])}</p></header>
<div class="metrics">{metrics}</div><div class="layout">{details}</div>
<label for="filter">Filter evidence</label><br><input id="filter" type="search">
<div class="scroll"><table><thead><tr>{heading}</tr></thead><tbody>{table}</tbody></table></div>
<p id="count" aria-live="polite"></p>
</main>
<script>
const input = document.querySelector('#filter');
const rows = [...document.querySelectorAll('tbody tr')];
function update() {{
  const query = input.value.trim().toLowerCase();
  let shown = 0;
  for (const row of rows) {{
    row.hidden = !row.textContent.toLowerCase().includes(query);
    if (!row.hidden) shown++;
  }}
  document.querySelector('#count').textContent = shown + ' of ' + rows.length + ' evidence rows';
}}
input.addEventListener('input', update);
update();
</script></html>
"""
    (out / "index.html").write_text(body, encoding="utf-8")
