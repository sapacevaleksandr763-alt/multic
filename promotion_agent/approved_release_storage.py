"""Local delivery folder for an explicitly approved pair of video exports.

This module never uploads or sends media.  It copies an already approved
review/Telegram pair and verifies that the copies are byte-identical.
"""

from __future__ import annotations

import hashlib
import argparse
import shutil
from dataclasses import dataclass
from pathlib import Path


DEFAULT_APPROVED_RELEASES_DIR = Path(
    r"C:\Users\Alex\Downloads\rutube-videos\Готовые Riels для Telegram"
)


@dataclass(frozen=True)
class StoredRelease:
    review_path: Path
    telegram_path: Path
    review_hash: str
    telegram_hash: str


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _validated_mp4(path: str | Path) -> Path:
    resolved = Path(path).resolve()
    if resolved.suffix.casefold() != ".mp4" or not resolved.is_file():
        raise ValueError(f"Expected an existing MP4: {resolved}")
    return resolved


def _copy_or_verify(source: Path, destination: Path) -> str:
    source_hash = sha256(source)
    if destination.exists():
        if sha256(destination) != source_hash:
            raise FileExistsError(f"Destination differs and will not be overwritten: {destination}")
        return source_hash
    shutil.copy2(source, destination)
    if sha256(destination) != source_hash:
        raise OSError(f"Copy verification failed: {destination}")
    return source_hash


def store_approved_release(
    release_number: int,
    review_mp4: str | Path,
    telegram_mp4: str | Path,
    destination_dir: str | Path = DEFAULT_APPROVED_RELEASES_DIR,
) -> StoredRelease:
    """Store a review/Telegram pair after an explicit human approval command.

    Existing identical files make the operation idempotent; different files are
    refused rather than overwritten.  No network or publication capability is
    present here.
    """
    if release_number < 1:
        raise ValueError("release_number must be positive")
    review = _validated_mp4(review_mp4)
    telegram = _validated_mp4(telegram_mp4)
    destination = Path(destination_dir).resolve()
    destination.mkdir(parents=True, exist_ok=True)

    review_target = destination / f"{release_number:02d}_просмотр.mp4"
    telegram_target = destination / f"{release_number:02d}_Telegram.mp4"
    return StoredRelease(
        review_path=review_target,
        telegram_path=telegram_target,
        review_hash=_copy_or_verify(review, review_target),
        telegram_hash=_copy_or_verify(telegram, telegram_target),
    )


def main() -> None:
    """Run the explicit local approval handoff from a terminal."""
    parser = argparse.ArgumentParser(description="Copy an approved MP4 pair locally; never publish it.")
    parser.add_argument("release_number", type=int)
    parser.add_argument("review_mp4")
    parser.add_argument("telegram_mp4")
    args = parser.parse_args()
    stored = store_approved_release(args.release_number, args.review_mp4, args.telegram_mp4)
    print(f"review: {stored.review_path}")
    print(f"telegram: {stored.telegram_path}")
    print("Local copies verified by SHA-256. No publication was performed.")


if __name__ == "__main__":
    main()
