from pathlib import Path

import pytest

from promotion_agent.approved_release_storage import store_approved_release


def test_store_approved_release_copies_and_verifies_pair(tmp_path):
    review = tmp_path / "review.mp4"
    telegram = tmp_path / "telegram.mp4"
    review.write_bytes(b"review-export")
    telegram.write_bytes(b"telegram-export")

    stored = store_approved_release(3, review, telegram, tmp_path / "ready")

    assert stored.review_path.name == "03_просмотр.mp4"
    assert stored.telegram_path.name == "03_Telegram.mp4"
    assert stored.review_path.read_bytes() == review.read_bytes()
    assert stored.telegram_path.read_bytes() == telegram.read_bytes()
    assert len(stored.review_hash) == len(stored.telegram_hash) == 64


def test_store_approved_release_refuses_to_overwrite_different_file(tmp_path):
    review = tmp_path / "review.mp4"
    telegram = tmp_path / "telegram.mp4"
    review.write_bytes(b"review-export")
    telegram.write_bytes(b"telegram-export")
    ready = tmp_path / "ready"
    store_approved_release(1, review, telegram, ready)
    (ready / "01_Telegram.mp4").write_bytes(b"another-export")

    with pytest.raises(FileExistsError):
        store_approved_release(1, review, telegram, ready)
