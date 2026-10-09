"""Tests for video manager versioning"""

import pytest
import tempfile
import json
from pathlib import Path
from promotion_agent.video_manager import VideoManager


class TestVideoManager:
    """Test video versioning and storage"""

    @pytest.fixture
    def temp_storage(self):
        """Create temporary storage directory"""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    @pytest.fixture
    def temp_video(self):
        """Create temporary video file"""
        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as f:
            f.write(b'video' * 10000)
            yield f.name
        Path(f.name).unlink(missing_ok=True)

    @pytest.fixture
    def manager(self, temp_storage):
        """Create VideoManager with temp storage"""
        return VideoManager(base_path=temp_storage)

    def test_add_original_video_version_1(self, manager, temp_video):
        """Test adding original video creates version 1"""
        result = manager.add_video(
            video_id="vid_001",
            filename="test_video.mp4",
            local_path=temp_video,
            size_bytes=50000,
            duration_seconds=10
        )

        assert result is True
        assert "vid_001" in manager._videos
        assert "vid_001" in manager._versions
        assert len(manager._versions["vid_001"]) == 1

        version = manager._versions["vid_001"][0]
        assert version["version"] == "1"
        assert version["status"] == "draft"
        assert version["approved_at"] is None

    def test_separate_file_for_each_version(self, manager, temp_video):
        """Test that versions use separate file paths"""
        manager.add_video("vid_001", "original.mp4", temp_video, 50000, 10)

        # Create version 1.1
        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as f:
            f.write(b'edited' * 10000)
            edited_path = f.name

        try:
            new_version = manager.create_version(
                "vid_001",
                edited_path,
                40000,
                10
            )

            assert new_version == "1.1"

            version_1 = manager.get_version("vid_001", "1")
            version_1_1 = manager.get_version("vid_001", "1.1")

            assert version_1["local_path"] == temp_video
            assert version_1_1["local_path"] == edited_path
            assert version_1["local_path"] != version_1_1["local_path"]
        finally:
            Path(edited_path).unlink(missing_ok=True)

    def test_original_never_modified(self, manager, temp_video):
        """Test that original video is never modified"""
        original_content = Path(temp_video).read_bytes()

        manager.add_video("vid_001", "test.mp4", temp_video, 50000, 10)

        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as f:
            f.write(b'edited' * 10000)
            edited_path = f.name

        try:
            manager.create_version("vid_001", edited_path, 40000, 10)

            # Check original is unchanged
            current_content = Path(temp_video).read_bytes()
            assert current_content == original_content
        finally:
            Path(edited_path).unlink(missing_ok=True)

    def test_version_numbers_increment(self, manager, temp_video):
        """Test version numbers increment correctly"""
        manager.add_video("vid_001", "test.mp4", temp_video, 50000, 10)

        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as f:
            f.write(b'v1' * 10000)
            path_1 = f.name

        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as f:
            f.write(b'v2' * 10000)
            path_2 = f.name

        try:
            v1_1 = manager.create_version("vid_001", path_1, 40000, 10)
            v1_2 = manager.create_version("vid_001", path_2, 40000, 10)

            assert v1_1 == "1.1"
            assert v1_2 == "1.2"

            versions = manager.get_versions("vid_001")
            assert len(versions) == 3
            assert [v["version"] for v in versions] == ["1", "1.1", "1.2"]
        finally:
            Path(path_1).unlink(missing_ok=True)
            Path(path_2).unlink(missing_ok=True)

    def test_no_auto_approval(self, manager, temp_video):
        """Test that versions are not approved automatically"""
        manager.add_video("vid_001", "test.mp4", temp_video, 50000, 10)

        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as f:
            f.write(b'edited' * 10000)
            edited_path = f.name

        try:
            new_version = manager.create_version("vid_001", edited_path, 40000, 10)

            version = manager.get_version("vid_001", new_version)
            assert version["status"] == "draft"
            assert version["approved_at"] is None
        finally:
            Path(edited_path).unlink(missing_ok=True)

    def test_approval_reset_on_file_change(self, manager, temp_video):
        """Test approval resets when file changes"""
        manager.add_video("vid_001", "test.mp4", temp_video, 50000, 10)

        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as f:
            f.write(b'edited' * 10000)
            edited_path = f.name

        try:
            new_version = manager.create_version("vid_001", edited_path, 40000, 10)

            # Approve version
            manager.approve_version("vid_001", new_version)
            version = manager.get_version("vid_001", new_version)
            assert version["status"] == "approved"
            assert version["approved_at"] is not None

            # Modify file
            Path(edited_path).write_bytes(b'modified' * 10000)

            # Reset approval if file changed
            manager.reset_approval_if_changed("vid_001", new_version)

            version = manager.get_version("vid_001", new_version)
            assert version["status"] == "draft"
            assert version["approved_at"] is None
        finally:
            Path(edited_path).unlink(missing_ok=True)

    def test_persistence_after_restart(self, temp_storage, temp_video):
        """Test data persists after creating new manager instance"""
        # First instance - add video
        manager1 = VideoManager(base_path=temp_storage)
        manager1.add_video("vid_001", "test.mp4", temp_video, 50000, 10)

        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as f:
            f.write(b'edited' * 10000)
            edited_path = f.name

        try:
            manager1.create_version("vid_001", edited_path, 40000, 10)
            manager1.approve_version("vid_001", "1")

            # Second instance - load data
            manager2 = VideoManager(base_path=temp_storage)

            assert "vid_001" in manager2._videos
            assert len(manager2._versions["vid_001"]) == 2

            version_1 = manager2.get_version("vid_001", "1")
            version_1_1 = manager2.get_version("vid_001", "1.1")

            assert version_1["status"] == "approved"
            assert version_1_1["status"] == "draft"
        finally:
            Path(edited_path).unlink(missing_ok=True)

    def test_file_hash_tracking(self, manager, temp_video):
        """Test file hash is tracked for change detection"""
        manager.add_video("vid_001", "test.mp4", temp_video, 50000, 10)

        version = manager.get_version("vid_001", "1")
        hash_1 = version["file_hash"]

        assert len(hash_1) == 64  # SHA256
        assert hash_1 != ""
