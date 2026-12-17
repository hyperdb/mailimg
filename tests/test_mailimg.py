from email import policy
from email.message import EmailMessage
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mailimg import (
    download_image,
    download_from_eml_files,
    image_filename,
    image_urls_from_message,
    normalize_image_url,
    unique_destination,
)


class MailimgTests(unittest.TestCase):
    def test_extracts_only_http_images_from_html_parts(self) -> None:
        message = EmailMessage(policy=policy.default)
        message.set_content("plain text")
        message.add_alternative(
            '<img src="https://example.com/a%20b.png">'
            '<img src="cid:inline-image">'
            '<img src="data:image/png;base64,abc">'
            '<img src="//example.com/protocol-relative.png">',
            subtype="html",
        )

        self.assertEqual(
            image_urls_from_message(message),
            ["https://example.com/a%20b.png"],
        )

    def test_rejects_non_http_and_credentialed_urls(self) -> None:
        self.assertIsNone(normalize_image_url("file:///C:/secret.png"))
        self.assertIsNone(normalize_image_url("https://user:pass@example.com/a.png"))

    def test_uses_url_filename_and_sanitizes_unsafe_names(self) -> None:
        self.assertEqual(image_filename("https://example.com/a%20b.png?size=2"), "a b.png")
        self.assertEqual(image_filename("https://example.com/CON"), "_CON")
        self.assertEqual(image_filename("https://example.com/"), "image")

    def test_avoids_overwriting_existing_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output_dir = Path(directory)
            (output_dir / "photo.jpg").write_bytes(b"existing")

            self.assertEqual(
                unique_destination(output_dir, "photo.jpg"),
                output_dir / "photo-2.jpg",
            )

    def test_saves_downloaded_bytes(self) -> None:
        class FakeResponse:
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *args: object) -> None:
                return None

            def read(self, size: int) -> bytes:
                return b"image bytes"

        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "photo.jpg"
            with patch("mailimg.urlopen", return_value=FakeResponse()):
                download_image("https://example.com/photo.jpg", destination)
            self.assertEqual(destination.read_bytes(), b"image bytes")

    def test_duplicate_urls_are_downloaded_once(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target_dir = root / "mail"
            output_dir = root / "images"
            target_dir.mkdir()
            output_dir.mkdir()

            content = (
                'Content-Type: text/html; charset="utf-8"\n\n'
                '<img src="https://example.com/photo.jpg">'
            )
            (target_dir / "one.eml").write_text(content, encoding="utf-8")
            (target_dir / "two.eml").write_text(content, encoding="utf-8")

            with patch("mailimg.download_image") as download:
                self.assertEqual(download_from_eml_files(target_dir, output_dir), (1, 0))
                download.assert_called_once()

    def test_skip_existing_does_not_download_or_create_numbered_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target_dir = root / "mail"
            output_dir = root / "images"
            target_dir.mkdir()
            output_dir.mkdir()
            (output_dir / "photo.jpg").write_bytes(b"existing")
            (target_dir / "one.eml").write_text(
                'Content-Type: text/html; charset="utf-8"\n\n'
                '<img src="https://example.com/photo.jpg">',
                encoding="utf-8",
            )

            with patch("mailimg.download_image") as download:
                self.assertEqual(
                    download_from_eml_files(target_dir, output_dir, skip_existing=True),
                    (0, 0),
                )
                download.assert_not_called()

            self.assertEqual(
                sorted(item.name for item in output_dir.iterdir()),
                ["photo.jpg"],
            )

    def test_existing_file_gets_numbered_name_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target_dir = root / "mail"
            output_dir = root / "images"
            target_dir.mkdir()
            output_dir.mkdir()
            (output_dir / "photo.jpg").write_bytes(b"existing")
            (target_dir / "one.eml").write_text(
                'Content-Type: text/html; charset="utf-8"\n\n'
                '<img src="https://example.com/photo.jpg">',
                encoding="utf-8",
            )

            with patch("mailimg.download_image") as download:
                self.assertEqual(download_from_eml_files(target_dir, output_dir), (1, 0))
                download.assert_called_once_with(
                    "https://example.com/photo.jpg", output_dir / "photo-2.jpg"
                )


if __name__ == "__main__":
    unittest.main()
