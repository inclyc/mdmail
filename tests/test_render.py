"""Tests for Markdown to HTML rendering, especially nested blockquote hierarchy."""

from __future__ import annotations

import re

from mdmail.render import render_md_to_html


def _blockquotes(html: str) -> list[str]:
    """Extract blockquote nesting structure as a list of 'outer'/'inner' labels."""
    result: list[str] = []
    depth = 0
    for m in re.finditer(r"<(blockquote|/blockquote)\b", html):
        if m.group(1) == "/blockquote":
            depth -= 1
        else:
            depth += 1
            label = "outer" if depth == 1 else "inner"
            result.append(label)
    return result


class TestNestedBlockquotes:
    def test_decreasing_level_with_empty_inner_line(self):
        """Regression: > > foo / > > / > bar should put bar at outer level."""
        html = render_md_to_html("> > foo\n> > \n> bar")
        assert _blockquotes(html) == ["outer", "inner"]

        inner_close = html.find("</blockquote>")
        bar_pos = html.find("bar")
        assert bar_pos > inner_close, "bar should be outside the inner blockquote"

    def test_decreasing_level_no_empty_line(self):
        html = render_md_to_html("> > foo\n> bar")
        assert _blockquotes(html) == ["outer", "inner"]

    def test_increasing_level(self):
        html = render_md_to_html("> reply\n>\n> > original")
        inner_open = html.find("<blockquote", html.find("<blockquote") + 1)
        orig_pos = html.find("original")
        inner_close = html.find("</blockquote>")
        assert orig_pos > inner_open
        assert orig_pos < inner_close

    def test_single_level_with_empty_line(self):
        html = render_md_to_html("> foo\n>\n> bar")
        assert _blockquotes(html) == ["outer"]

    def test_multiple_empty_lines_in_nesting(self):
        html = render_md_to_html(
            "> level1\n>\n> > level2\n> >\n> level1_again"
        )
        bqs = _blockquotes(html)
        assert bqs == ["outer", "inner"]

        level2_pos = html.find("level2")
        level1_again_pos = html.find("level1_again")
        first_inner_close = html.find("</blockquote>")
        assert level2_pos < first_inner_close
        assert level1_again_pos > first_inner_close

    def test_realistic_format_quote_block_output(self):
        md = (
            "> Some reply text.\n"
            ">\n"
            "> On 2026-01-01 12:00, person wrote:\n"
            ">\n"
            "> > Original message"
        )
        html = render_md_to_html(md)

        assert "Some reply text" in html
        assert "On 2026-01-01 12:00, person wrote:" in html
        assert "Original message" in html

        bqs = _blockquotes(html)
        assert bqs == ["outer", "inner"]

        orig_pos = html.find("Original message")
        inner_open = html.find("<blockquote", html.find("<blockquote") + 1)
        inner_close = html.find("</blockquote>")
        assert orig_pos > inner_open
        assert orig_pos < inner_close


class TestAllFeatures:
    def test_strikethrough(self):
        html = render_md_to_html("~~strike~~")
        assert "<del>" in html

    def test_fenced_code_block(self):
        html = render_md_to_html("```python\nprint(1)\n```")
        assert "<pre" in html
        assert "<code" in html

    def test_tables(self):
        html = render_md_to_html("| a | b |\n|---|---|\n| 1 | 2 |")
        assert "<table" in html
        assert "<th" in html

    def test_task_list(self):
        html = render_md_to_html("- [x] done\n- [ ] todo")
        assert "checked" in html or "task-list-item" in html

    def test_headers(self):
        html = render_md_to_html("# H1\n## H2")
        assert "<h1" in html
        assert "<h2" in html

    def test_inline_code(self):
        html = render_md_to_html("`code`")
        assert "<code" in html

    def test_links(self):
        html = render_md_to_html("[text](https://example.com)")
        assert 'href="https://example.com"' in html
