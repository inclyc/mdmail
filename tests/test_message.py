"""Tests for message parsing, image extraction, and attachment parsing."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from mdmail.config import Contacts
from mdmail.message import _extract_local_images, parse_md


class TestExtractLocalImages:
    def test_extracts_simple_relative_image(self):
        refs = _extract_local_images("![alt](img.png)", Path("/tmp"))
        assert len(refs) == 1
        path, src = refs[0]
        assert src == "img.png"
        assert path == Path("/tmp/img.png").resolve()

    def test_skips_http_urls(self):
        refs = _extract_local_images(
            "![a](https://example.com/img.png) ![b](img.png)", Path("/tmp")
        )
        assert len(refs) == 1
        _, src = refs[0]
        assert src == "img.png"

    def test_skips_data_uris(self):
        refs = _extract_local_images(
            "![a](data:image/png;base64,abc) ![b](local.png)", Path("/tmp")
        )
        assert len(refs) == 1

    def test_handles_multiple_images(self):
        refs = _extract_local_images(
            "![a](1.png) ![b](2.jpg)", Path("/tmp")
        )
        assert len(refs) == 2
        assert refs[0][1] == "1.png"
        assert refs[1][1] == "2.jpg"

    def test_handles_empty_alt(self):
        refs = _extract_local_images("![](x.png)", Path("/tmp"))
        assert len(refs) == 1
        assert refs[0][1] == "x.png"

    def test_handles_spaces_in_path(self):
        refs = _extract_local_images("![alt](my image.png)", Path("/tmp"))
        assert len(refs) == 1
        assert refs[0][1] == "my image.png"

    def test_no_images(self):
        refs = _extract_local_images("Hello world", Path("/tmp"))
        assert refs == []

    def test_skips_empty_src(self):
        refs = _extract_local_images("![]()", Path("/tmp"))
        assert refs == []


class TestParseMd:
    def test_parse_with_images(self, tmp_path: Path):
        img = tmp_path / "photo.png"
        img.write_text("fake image")
        md_file = tmp_path / "test.md"
        md_file.write_text(
            "---\n"
            "subject: Hello\n"
            "to:\n"
            "  - test@example.com\n"
            "---\n"
            "![photo](photo.png)\n"
        )
        contacts = Contacts(table={})
        draft = parse_md(md_file, contacts)
        assert len(draft.image_refs) == 1
        assert draft.image_refs[0][0] == img.resolve()
        assert draft.image_refs[0][1] == "photo.png"

    def test_parse_with_missing_image_warns(self, tmp_path: Path, caplog):
        md_file = tmp_path / "test.md"
        md_file.write_text(
            "---\n"
            "subject: Hello\n"
            "to:\n"
            "  - test@example.com\n"
            "---\n"
            "![photo](missing.png)\n"
        )
        contacts = Contacts(table={})

        with caplog.at_level(logging.WARNING):
            draft = parse_md(md_file, contacts)
        assert len(draft.image_refs) == 0
        assert "图片不存在" in caplog.text

    def test_parse_with_attachments(self, tmp_path: Path):
        att = tmp_path / "report.pdf"
        att.write_text("fake pdf")
        md_file = tmp_path / "test.md"
        md_file.write_text(
            "---\n"
            "subject: Hello\n"
            "to:\n"
            "  - test@example.com\n"
            "attachments:\n"
            "  - report.pdf\n"
            "---\n"
            "Body\n"
        )
        contacts = Contacts(table={})
        draft = parse_md(md_file, contacts)
        assert len(draft.attachments) == 1
        assert draft.attachments[0] == att.resolve()

    def test_parse_with_missing_attachment_raises(self, tmp_path: Path):
        md_file = tmp_path / "test.md"
        md_file.write_text(
            "---\n"
            "subject: Hello\n"
            "to:\n"
            "  - test@example.com\n"
            "attachments:\n"
            "  - missing.pdf\n"
            "---\n"
            "Body\n"
        )
        contacts = Contacts(table={})
        with pytest.raises(FileNotFoundError):
            parse_md(md_file, contacts)

    def test_parse_with_no_images_or_attachments(self, tmp_path: Path):
        md_file = tmp_path / "test.md"
        md_file.write_text(
            "---\n"
            "subject: Hello\n"
            "to:\n"
            "  - test@example.com\n"
            "---\n"
            "Body\n"
        )
        contacts = Contacts(table={})
        draft = parse_md(md_file, contacts)
        assert draft.image_refs == []
        assert draft.attachments == []

    def test_dedup_same_path(self, tmp_path: Path):
        img = tmp_path / "a.png"
        img.write_text("fake")
        md_file = tmp_path / "test.md"
        md_file.write_text(
            "---\n"
            "subject: Hello\n"
            "to:\n"
            "  - test@example.com\n"
            "---\n"
            "![a](a.png)\n![b](./a.png)\n"
        )
        contacts = Contacts(table={})
        draft = parse_md(md_file, contacts)
        assert len(draft.image_refs) == 1

    def test_remote_images_not_in_image_refs(self, tmp_path: Path):
        md_file = tmp_path / "test.md"
        md_file.write_text(
            "---\n"
            "subject: Hello\n"
            "to:\n"
            "  - test@example.com\n"
            "---\n"
            "![remote](https://example.com/img.png)\n"
        )
        contacts = Contacts(table={})
        draft = parse_md(md_file, contacts)
        assert draft.image_refs == []
