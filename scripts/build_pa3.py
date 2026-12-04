"""Build docs/pa3/PA3-writeup.pdf from docs/pa3/writeup.md (same approach as build_writeup.py).

Needs the `markdown` package importable (pip install --target <dir> markdown, then --mdlib <dir>) and
Microsoft Edge. Mermaid blocks in the Markdown are rendered in the browser from a CDN at build time.

    python scripts/build_pa3.py [--mdlib DIR] [--edge PATH]
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_writeup import CSS, MERMAID_CDN, ROOT, edge, find_edge  # noqa: E402

DOCS = {"pa3": "PA3-writeup.pdf", "final": "Final-writeup.pdf"}  # docs/<key>/writeup.md -> docs/<key>/<value>


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mdlib", help="folder containing the 'markdown' package")
    ap.add_argument("--edge", help="path to msedge.exe")
    ap.add_argument("--keep-html", action="store_true", help="leave writeup.html in place for inspection")
    ap.add_argument("--doc", choices=sorted(DOCS), default="pa3",
                    help="which write-up to build: pa3 (as submitted) or final (docs/final/writeup.md)")
    a = ap.parse_args()
    PA3, out_name = ROOT / "docs" / a.doc, DOCS[a.doc]
    if a.mdlib:
        sys.path.insert(0, a.mdlib)
    import markdown

    md = (PA3 / "writeup.md").read_text(encoding="utf-8")
    diagrams: list[str] = []

    def stash(m: re.Match) -> str:
        diagrams.append(m.group(1))
        return f"\n\nDIAGRAM-{len(diagrams) - 1}-HERE\n\n"
    md = re.sub(r"```mermaid\n(.*?)```", stash, md, flags=re.S)
    body = markdown.markdown(md, extensions=["fenced_code", "tables", "sane_lists"])
    for i, src in enumerate(diagrams):
        body = body.replace(f"<p>DIAGRAM-{i}-HERE</p>", f'<div class="diagram"><pre class="mermaid">{src}</pre></div>')
    html = (f'<!doctype html><html><head><meta charset="utf-8"><title>ClinicalLingo PA3</title><style>{CSS}'
            ".diagram{text-align:center;margin:4pt 0} .diagram svg{max-width:100%;max-height:4.3in;height:auto}"
            "table{width:100%} h2{page-break-after:avoid} pre,tr{page-break-inside:avoid}</style></head>"
            f'<body>{body}<script src="{MERMAID_CDN}"></script>'
            "<script>mermaid.initialize({startOnLoad:true,theme:'default',flowchart:{htmlLabels:true,curve:'basis'}});</script></body></html>")
    page = PA3 / "writeup.html"
    page.write_text(html, encoding="utf-8")
    out = PA3 / out_name
    with tempfile.TemporaryDirectory(prefix="cl-edge-") as tmp:
        edge(find_edge(a.edge), Path(tmp), "--no-pdf-header-footer", f"--print-to-pdf={out}", page.as_uri())
    if not a.keep_html:
        page.unlink(missing_ok=True)
    print("pdf ->", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
