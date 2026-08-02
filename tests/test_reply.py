"""Tests for quote Markdown normalization before rendering."""

from __future__ import annotations

from mdmail.render import render_md_to_html
from mdmail.reply import (
    ReplyTarget,
    format_quote_block,
    strip_quote_markers,
)


def _target() -> ReplyTarget:
    return ReplyTarget(
        message_id="<message@example.com>",
        references=[],
        subject="Subject",
        from_="Alice <alice@example.com>",
        date="2026-08-03 12:00",
    )


class TestFormatQuoteBlock:
    def test_plain_lines_use_visible_hard_breaks(self):
        block = format_quote_block(_target(), "first\nsecond\nthird", "plain")

        assert "> first\\\n> second\\\n> third" in block
        assert "> first  " not in block

        html = render_md_to_html(strip_quote_markers(block))
        assert "first<br>" in html
        assert "second<br>" in html
        assert "third" in html

    def test_fenced_code_is_not_modified(self):
        text = "before\n\n```python\ncode one\ncode two\n```\n\nafter\nnext"
        block = format_quote_block(_target(), text, "plain")

        assert "> ```python\n> code one\n> code two\n> ```" in block
        assert "> code one\\" not in block

        html = render_md_to_html(strip_quote_markers(block))
        assert "code one\ncode two\n" in html
        assert "after<br>" in html

    def test_lists_and_nested_quotes_keep_their_structure(self):
        text = "- one\n- two\n  continuation\n\n> outer\n> next"
        block = format_quote_block(_target(), text, "plain")

        assert "> - one\n> - two\\\n>   continuation" in block
        assert "> > outer\\\n> > next" in block

        html = render_md_to_html(strip_quote_markers(block))
        assert "<li>one</li>" in html
        assert "two<br>" in html
        assert html.count("<blockquote") == 2

    def test_final_renderer_keeps_markdown_extensions(self):
        text = "- [x] done\n\n~~first\nsecond~~"
        block = format_quote_block(_target(), text, "plain")

        html = render_md_to_html(strip_quote_markers(block))

        assert "checked" in html
        assert "<del>first<br>" in html

    def test_empty_text_keeps_empty_quote_fallback(self):
        block = format_quote_block(_target(), "", "plain")

        assert "> (空)" in block

    def test_normal_body_keeps_soft_break_behavior(self):
        html = render_md_to_html("first\nsecond")

        assert "first<br>" not in html
        assert "first\nsecond" in html
