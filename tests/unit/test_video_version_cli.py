"""Tests for video version CLI"""

import pytest
import tempfile
from pathlib import Path
from promotion_agent.video_version_cli import VideoVersionCLI


class TestVideoVersionCLI:
    """Test video version CLI interface"""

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
    def cli(self, temp_storage):
        """Create VideoVersionCLI with temp storage"""
        return VideoVersionCLI(base_path=temp_storage)

    def test_add_video_via_cli(self, cli, temp_video, capsys):
        """Test adding video via CLI"""
        result = cli.add_video(temp_video, video_id="test_vid")

        assert result is True
        captured = capsys.readouterr()
        assert "✅ Added video: test_vid" in captured.out
        assert "test" in captured.out  # Check filename shown

    def test_create_version_via_cli(self, cli, temp_video, capsys):
        """Test creating version via CLI"""
        cli.add_video(temp_video, video_id="test_vid")

        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as f:
            f.write(b'edited' * 10000)
            edited_path = f.name

        try:
            result = cli.create_version("test_vid", edited_path)
            assert result is True

            captured = capsys.readouterr()
            assert "✅ Created version: 1.1" in captured.out
        finally:
            Path(edited_path).unlink(missing_ok=True)

    def test_approve_version_via_cli(self, cli, temp_video, capsys):
        """Test approving version via CLI"""
        cli.add_video(temp_video, video_id="test_vid")

        result = cli.approve_version("test_vid", "1")
        assert result is True

        captured = capsys.readouterr()
        assert "✅ Approved: test_vid version 1" in captured.out

    def test_reject_version_via_cli(self, cli, temp_video, capsys):
        """Test rejecting version via CLI"""
        cli.add_video(temp_video, video_id="test_vid")

        result = cli.reject_version("test_vid", "1", reason="Low quality")
        assert result is True

        captured = capsys.readouterr()
        assert "✅ Rejected: test_vid version 1" in captured.out
        assert "Low quality" in captured.out

    def test_list_versions_via_cli(self, cli, temp_video, capsys):
        """Test listing versions via CLI"""
        cli.add_video(temp_video, video_id="test_vid")
        cli.approve_version("test_vid", "1")

        cli.list_versions("test_vid")

        captured = capsys.readouterr()
        assert "📹 Video: test_vid" in captured.out
        assert "Version 1" in captured.out
        assert "approved" in captured.out.lower()

    def test_list_all_videos_via_cli(self, cli, temp_video, capsys):
        """Test listing all videos via CLI"""
        cli.add_video(temp_video, video_id="vid_1")

        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as f:
            f.write(b'video2' * 10000)
            path2 = f.name

        try:
            cli.add_video(path2, video_id="vid_2")
            cli.list_all_videos()

            captured = capsys.readouterr()
            assert "vid_1" in captured.out
            assert "vid_2" in captured.out
        finally:
            Path(path2).unlink(missing_ok=True)

    def test_check_file_change_via_cli(self, cli, temp_video, capsys):
        """Test checking file changes via CLI"""
        cli.add_video(temp_video, video_id="test_vid")
        cli.approve_version("test_vid", "1")

        # File is unchanged
        cli.check_file_change("test_vid", "1")
        captured = capsys.readouterr()
        assert "✅ File unchanged" in captured.out
