"""Markdown → 内联 CSS HTML。"""

from __future__ import annotations

import markdown2
import premailer

_DEFAULT_CSS = """
body { font-family: -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
       font-size: 14px; line-height: 1.65; color: #222; }
h1, h2, h3 { line-height: 1.3; }
h1 { font-size: 1.6em; border-bottom: 1px solid #eee; padding-bottom: .3em; }
h2 { font-size: 1.3em; }
code { background: #f4f4f4; padding: 2px 4px; border-radius: 3px;
       font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 0.9em; }
pre { background: #f4f4f4; padding: 12px; border-radius: 4px; overflow-x: auto; }
pre code { background: transparent; padding: 0; }
blockquote { border-left: 4px solid #ddd; padding: 0 1em; color: #666; margin: 1em 0; }
table { border-collapse: collapse; }
th, td { border: 1px solid #ddd; padding: 6px 10px; }
th { background: #f7f7f7; }
a { color: #0366d6; }
"""


def render_md_to_html(md_text: str, css: str | None = None) -> str:
    body = markdown2.markdown(
        md_text,
        extras=["tables", "fenced-code-blocks", "strike", "task_list"],
    )
    style = css if css is not None else _DEFAULT_CSS
    html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>{style}</style></head>
<body>{body}</body></html>"""
    return premailer.transform(html)
