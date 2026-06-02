"""Tests for MIME message building with images and attachments."""

from __future__ import annotations

from email.headerregistry import Address
from pathlib import Path

from mdmail.config import Account
from mdmail.message import MailDraft
from mdmail.send import _build_message


def _make_account(name="test") -> Account:
    return Account(
        name=name,
        smtp_host="smtp.example.com",
        smtp_port=465,
        user="user@example.com",
        password_env="TEST_PASS",
        display_name="Test User",
    )


def _make_draft(**kwargs) -> MailDraft:
    defaults = {
        "subject": "Test",
        "to": [Address("", addr_spec="to@example.com")],
        "body_md": "# Hello\nNo images or attachments.",
        "image_refs": [],
        "attachments": [],
    }
    defaults.update(kwargs)
    return MailDraft(**defaults)


def _addr_spec(header):
    """Extract addr_spec from a parsed header object."""
    return header.addresses[0].addr_spec


class TestBuildMessageBasic:
    def test_plain_message_structure(self):
        draft = _make_draft()
        account = _make_account()
        msg = _build_message(draft, account)

        assert msg["Subject"] == "Test"
        assert _addr_spec(msg["From"]) == "user@example.com"
        assert msg.get_content_type() == "multipart/alternative"

        parts = list(msg.iter_parts())
        assert len(parts) == 2
        assert parts[0].get_content_type() == "text/plain"
        assert parts[1].get_content_type() == "text/html"

    def test_cc_header(self):
        draft = _make_draft(cc=[Address("", addr_spec="cc@example.com")])
        account = _make_account()
        msg = _build_message(draft, account)
        assert _addr_spec(msg["Cc"]) == "cc@example.com"

    def test_reply_to(self):
        draft = _make_draft(reply_to=Address("", addr_spec="reply@example.com"))
        account = _make_account()
        msg = _build_message(draft, account)
        assert _addr_spec(msg["Reply-To"]) == "reply@example.com"

    def test_in_reply_to_and_references(self):
        draft = _make_draft(
            in_reply_to="<msg@example.com>",
            references=["<ref1@example.com>", "<ref2@example.com>"],
        )
        account = _make_account()
        msg = _build_message(draft, account)
        assert msg["In-Reply-To"] == "<msg@example.com>"
        assert msg["References"] == "<ref1@example.com> <ref2@example.com>"


class TestBuildMessageWithImages:
    def test_images_create_multipart_related(self, tmp_path: Path):
        img = tmp_path / "photo.png"
        img.write_bytes(b"\x89PNG fake image data")
        src = "photo.png"

        draft = _make_draft(
            body_md=f"![photo]({src})",
            image_refs=[(img.resolve(), src)],
        )
        account = _make_account()
        msg = _build_message(draft, account)

        content_type = msg.get_content_type()
        assert content_type == "multipart/related"

        parts = list(msg.walk())
        assert len(parts) >= 3

        inner_types = {p.get_content_type() for p in parts}
        assert "text/html" in inner_types
        assert "text/plain" in inner_types

    def test_html_contains_cid_reference(self, tmp_path: Path):
        img = tmp_path / "chart.png"
        img.write_bytes(b"\x89PNG fake image data")
        src = "chart.png"

        draft = _make_draft(
            body_md=f"![chart]({src})",
            image_refs=[(img.resolve(), src)],
        )
        account = _make_account()
        msg = _build_message(draft, account)

        html_part = None
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                html_part = part
                break
        assert html_part is not None

        html_text = html_part.get_content()
        assert "cid:" in html_text
        assert f'src="cid:' in html_text

    def test_image_part_has_content_id_header(self, tmp_path: Path):
        img = tmp_path / "logo.png"
        img.write_bytes(b"\x89PNG fake image data")
        src = "logo.png"

        draft = _make_draft(
            body_md=f"![logo]({src})",
            image_refs=[(img.resolve(), src)],
        )
        account = _make_account()
        msg = _build_message(draft, account)

        cid_found = False
        for part in msg.walk():
            cid = part.get("Content-ID")
            if cid:
                cid_found = True
                assert cid.endswith("@mdmail>")
                assert cid.startswith("<")
                assert part.get_content_type().startswith("image/")
        assert cid_found

    def test_multiple_images_share_structure(self, tmp_path: Path):
        img1 = tmp_path / "a.png"
        img1.write_bytes(b"fake1")
        img2 = tmp_path / "b.png"
        img2.write_bytes(b"fake2")

        draft = _make_draft(
            body_md="![a](a.png) ![b](b.png)",
            image_refs=[
                (img1.resolve(), "a.png"),
                (img2.resolve(), "b.png"),
            ],
        )
        account = _make_account()
        msg = _build_message(draft, account)

        assert msg.get_content_type() == "multipart/related"

        cid_count = sum(1 for p in msg.walk() if p.get("Content-ID"))
        assert cid_count == 2


class TestBuildMessageWithAttachments:
    def test_attachments_create_multipart_mixed(self, tmp_path: Path):
        att = tmp_path / "report.pdf"
        att.write_text("fake pdf content")

        draft = _make_draft(attachments=[att])
        account = _make_account()
        msg = _build_message(draft, account)

        assert msg.get_content_type() == "multipart/mixed"

        parts = list(msg.iter_parts())
        assert len(parts) >= 2

    def test_attachment_has_filename(self, tmp_path: Path):
        att = tmp_path / "data.csv"
        att.write_text("a,b,c\n1,2,3")

        draft = _make_draft(attachments=[att])
        account = _make_account()
        msg = _build_message(draft, account)

        filename_found = False
        for part in msg.walk():
            if part.get_filename() == "data.csv":
                filename_found = True
                assert part.get_content_type() in (
                    "text/csv",
                    "application/octet-stream",
                )
        assert filename_found

    def test_multiple_attachments(self, tmp_path: Path):
        att1 = tmp_path / "a.txt"
        att1.write_text("a")
        att2 = tmp_path / "b.txt"
        att2.write_text("b")

        draft = _make_draft(attachments=[att1, att2])
        account = _make_account()
        msg = _build_message(draft, account)

        filenames = []
        for part in msg.walk():
            fname = part.get_filename()
            if fname:
                filenames.append(fname)
        assert len(filenames) == 2
        assert "a.txt" in filenames
        assert "b.txt" in filenames


class TestBuildMessageWithBoth:
    def test_images_and_attachments_mixed_and_related(self, tmp_path: Path):
        img = tmp_path / "photo.png"
        img.write_bytes(b"\x89PNG fake")
        att = tmp_path / "file.pdf"
        att.write_text("fake pdf")

        draft = _make_draft(
            body_md="![photo](photo.png)",
            image_refs=[(img.resolve(), "photo.png")],
            attachments=[att],
        )
        account = _make_account()
        msg = _build_message(draft, account)

        assert msg.get_content_type() == "multipart/mixed"

        content_types = []
        for part in msg.walk():
            content_types.append(part.get_content_type())

        assert "multipart/related" in content_types
        assert any(
            "application/pdf" in ct
            or "application/octet-stream" in ct
            for ct in content_types
            if "multipart" not in ct and "text" not in ct
        )
