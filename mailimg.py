from __future__ import annotations

import argparse
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from html.parser import HTMLParser
import re
import sys
from pathlib import Path, PurePosixPath
from typing import Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit, urlunsplit
from urllib.request import urlopen


MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024
DOWNLOAD_TIMEOUT_SECONDS = 20
WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{number}" for number in range(1, 10)),
    *(f"LPT{number}" for number in range(1, 10)),
}


class ImageSourceParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.urls: list[str] = []

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        if tag.lower() != "img":
            return

        for name, value in attrs:
            if name.lower() == "src" and value:
                url = normalize_image_url(value)
                if url:
                    self.urls.append(url)
                break


def normalize_image_url(value: str) -> str | None:
    try:
        parts = urlsplit(value.strip())
        if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
            return None
        if parts.username is not None or parts.password is not None:
            return None
        return urlunsplit(
            (parts.scheme.lower(), parts.netloc, parts.path, parts.query, "")
        )
    except ValueError:
        return None


def image_urls_from_message(message: EmailMessage) -> list[str]:
    urls: list[str] = []
    for part in message.walk():
        if part.get_content_type() != "text/html":
            continue
        parser = ImageSourceParser()
        parser.feed(part.get_content())
        parser.close()
        urls.extend(parser.urls)
    return urls


def image_filename(url: str) -> str:
    filename = unquote(PurePosixPath(urlsplit(url).path).name)
    filename = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", filename)
    filename = filename.rstrip(" .")
    if not filename or filename in {".", ".."}:
        filename = "image"
    if filename.split(".", 1)[0].upper() in WINDOWS_RESERVED_NAMES:
        filename = f"_{filename}"
    return filename


def unique_destination(output_dir: Path, filename: str) -> Path:
    candidate = output_dir / filename
    existing_names = {item.name.casefold() for item in output_dir.iterdir()}
    if candidate.name.casefold() not in existing_names:
        return candidate

    stem, suffix = candidate.stem, candidate.suffix
    number = 2
    while True:
        candidate = output_dir / f"{stem}-{number}{suffix}"
        if candidate.name.casefold() not in existing_names:
            return candidate
        number += 1


def eml_files(target_dir: Path) -> Iterable[Path]:
    return sorted(
        (path for path in target_dir.rglob("*")
         if path.is_file() and path.suffix.lower() == ".eml"),
        key=lambda path: str(path).casefold(),
    )


def download_image(url: str, destination: Path) -> None:
    with urlopen(url, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
        data = response.read(MAX_DOWNLOAD_BYTES + 1)
    if len(data) > MAX_DOWNLOAD_BYTES:
        raise ValueError(f"image exceeds {MAX_DOWNLOAD_BYTES // (1024 * 1024)} MB")
    destination.write_bytes(data)


def download_from_eml_files(
    target_dir: Path, output_dir: Path, skip_existing: bool = False
) -> tuple[int, int]:
    downloaded = 0
    failures = 0
    destinations: dict[str, Path] = {}

    for eml_path in eml_files(target_dir):
        try:
            with eml_path.open("rb") as eml_file:
                message = BytesParser(policy=policy.default).parse(eml_file)
            urls = image_urls_from_message(message)
        except (OSError, ValueError, UnicodeError) as error:
            print(f"Error reading {eml_path}: {error}", file=sys.stderr)
            failures += 1
            continue

        for url in urls:
            if url in destinations:
                continue
            filename = image_filename(url)
            if skip_existing and filename.casefold() in {
                item.name.casefold() for item in output_dir.iterdir()
            }:
                print(f"Skipped {filename} (already exists)")
                continue
            destination = (
                output_dir / filename
                if skip_existing
                else unique_destination(output_dir, filename)
            )
            try:
                download_image(url, destination)
            except (HTTPError, URLError, TimeoutError, OSError, ValueError) as error:
                reason = error.reason if isinstance(error, URLError) else error
                print(
                    f"Error downloading image referenced by {eml_path}: {reason}",
                    file=sys.stderr,
                )
                failures += 1
                continue
            destinations[url] = destination
            downloaded += 1
            print(f"Downloaded {destination.name}")

    return downloaded, failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="mailimg",
        description="Download HTTP(S) images referenced by HTML in .eml files.",
    )
    parser.add_argument("--target", required=True, help="directory containing .eml files")
    parser.add_argument("--output", required=True, help="directory for downloaded images")
    parser.add_argument(
        "--skip",
        action="store_true",
        help="skip images when a file with the same name already exists",
    )
    args = parser.parse_args(argv)

    target_dir = Path(args.target)
    if not target_dir.is_dir():
        parser.error(f"--target is not a directory: {target_dir}")

    output_dir = Path(args.output)
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        parser.error(f"cannot create --output directory: {error}")

    downloaded, failures = download_from_eml_files(
        target_dir, output_dir, skip_existing=args.skip
    )
    print(f"Finished: {downloaded} image(s) downloaded, {failures} error(s).")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
