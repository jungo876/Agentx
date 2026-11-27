"""Render the submission documents (Markdown) to PDF through headless Edge/Chrome.

    python tools/md_to_pdf.py docs/ARCHITECTURE.md docs/ABSTRACT.md
    python tools/md_to_pdf.py --font-size 9.5 docs/ARCHITECTURE.md

Writes a .pdf next to each .md file.
"""
import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]

CSS = """
@page {{ size: A4; margin: {margin}mm; }}
html {{ font-size: {font}pt; }}
body {{ font-family: "Segoe UI", Calibri, Arial, sans-serif; color: #1a1a1a; line-height: {lh}; margin: 0; }}
h1 {{ font-size: 1.55rem; margin: 0 0 .35rem; color: #0b3d6e; }}
h2 {{ font-size: 1.12rem; margin: .85rem 0 .3rem; color: #0b3d6e; border-bottom: 1px solid #cfd8e3; padding-bottom: 2px; }}
p {{ margin: .3rem 0; }}
ul, ol {{ margin: .25rem 0 .35rem; padding-left: 1.3rem; }}
li {{ margin: .1rem 0; }}
ul.cols {{ columns: 2; column-gap: 1.6rem; }}
ul.cols li {{ break-inside: avoid; }}
code {{ font-family: Consolas, "Cascadia Mono", monospace; font-size: .92em; background: #f1f4f8; padding: 0 3px; border-radius: 3px; }}
pre {{ background: #f1f4f8; border: 1px solid #dde3ea; border-radius: 4px; padding: 4px 9px; margin: .3rem 0; overflow: hidden; }}
pre code {{ background: none; padding: 0; font-size: .86em; line-height: 1.3; }}
table {{ border-collapse: collapse; margin: .4rem 0; font-size: .95em; }}
th, td {{ border: 1px solid #cfd8e3; padding: 1px 8px; text-align: left; }}
th {{ background: #e8eef5; }}
strong {{ color: #111; }}
"""


def find_browser():
    for b in BROWSERS:
        if Path(b).exists():
            return b
    sys.exit("No Edge or Chrome found")


LIST_ITEM = re.compile(r"^\s*([-*+]|\d+\.)\s")


def loosen_lists(text):
    """Python-Markdown needs a blank line before a list (GitHub does not): add one."""
    out, fenced = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        if (not fenced and LIST_ITEM.match(line) and out and out[-1].strip()
                and not LIST_ITEM.match(out[-1]) and not out[-1].startswith((" ", "\t"))):
            out.append("")
        out.append(line)
    return "\n".join(out)


def compact_short_lists(html, max_chars):
    """Lay out lists whose items are all short in two columns, to save vertical space."""
    def fix(m):
        items = re.findall(r"<li>(.*?)</li>", m.group(0), flags=re.S)
        plain = [re.sub(r"<[^>]+>", "", i) for i in items]
        if len(items) >= 4 and max(map(len, plain)) <= max_chars:
            return m.group(0).replace("<ul>", '<ul class="cols">', 1)
        return m.group(0)
    return re.sub(r"<ul>.*?</ul>", fix, html, flags=re.S)


def render(md_path, browser, font, margin, col_chars, line_height=1.38):
    md_path = Path(md_path).resolve()
    body = markdown.markdown(loosen_lists(md_path.read_text(encoding="utf-8")),
                             extensions=["tables", "fenced_code", "sane_lists"])
    if col_chars:
        body = compact_short_lists(body, col_chars)
    html = (f"<!doctype html><html><head><meta charset='utf-8'><title>{md_path.stem}</title>"
            f"<style>{CSS.format(font=font, margin=margin, lh=line_height)}</style></head><body>{body}</body></html>")
    pdf_path = md_path.with_suffix(".pdf")
    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / (md_path.stem + ".html")
        html_path.write_text(html, encoding="utf-8")
        subprocess.run([browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                        f"--user-data-dir={Path(tmp) / 'profile'}",
                        f"--print-to-pdf={pdf_path}", html_path.as_uri()],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    return pdf_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--font-size", type=float, default=10.5)
    ap.add_argument("--margin", type=float, default=16)
    ap.add_argument("--line-height", type=float, default=1.38)
    ap.add_argument("--columns-under", type=int, default=0,
                    help="two-column layout for lists whose items are all shorter than this")
    args = ap.parse_args()
    browser = find_browser()
    for f in args.files:
        print(render(f, browser, args.font_size, args.margin, args.columns_under, args.line_height))


if __name__ == "__main__":
    main()
