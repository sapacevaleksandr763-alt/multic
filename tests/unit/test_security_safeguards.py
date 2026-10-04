"""Tests for security safeguards - verify protections work when disabled"""

import pytest
from unittest.mock import Mock, patch
from pathlib import Path

from promotion_agent.workflow import PromotionWorkflow
from promotion_agent.config import PromotionConfig
from promotion_agent.types import PublishedVideo, VideoStatus


@pytest.fixture
def config_disabled(tmp_path):
    """Config with all protections disabled (default)"""
    return PromotionConfig(
        base_download_path=str(tmp_path),
        found_videos_path=str(tmp_path / "found"),
        youtube_api_key="test_key",
        telegram_bot_token="test_token",
        claude_api_key="test_claude",
        enable_networking=False,
        enable_downloads=False,
        enable_publishing=False,
        enable_auto_schedule=False,
        require_confirmation=True
    )


@pytest.fixture
def workflow_disabled(config_disabled, tmp_path):
    """Workflow with protections disabled"""
    Path(config_disabled.found_videos_path).mkdir(parents=True, exist_ok=True)
    return PromotionWorkflow(config_disabled)


class TestNetworkingProtection:
    """Test that networking is disabled by default"""

    def test_discover_blocked_when_disabled(self, workflow_disabled):
        """Verify discover_videos returns empty list when networking disabled"""
        result = workflow_disabled.discover_videos()
        assert result == []
        assert not workflow_disabled.config.enable_networking

    def test_default_config_has_networking_disabled(self, tmp_path):
        """Verify default config has networking disabled"""
        config = PromotionConfig(
            base_download_path=str(tmp_path),
            found_videos_path=str(tmp_path / "found"),
            youtube_api_key="test",
            telegram_bot_token="test",
            claude_api_key="test"
        )
        assert config.enable_networking == False


class TestDownloadProtection:
    """Test that downloads are disabled by default"""

    def test_download_blocked_when_disabled(self, workflow_disabled):
        """Verify download returns None when downloads disabled"""
        result = workflow_disabled.download_and_process("video_id", "https://example.com/video")
        assert result is None
        assert not workflow_disabled.config.enable_downloads


class TestPublishingProtection:
    """Test that publishing is disabled by default"""

    def test_publish_blocked_when_disabled(self, workflow_disabled):
        """Verify publish returns empty dict when publishing disabled"""
        video = Mock(spec=PublishedVideo)
        video.title = "Test Video"
        video.video_id = "test_123"

        result = workflow_disabled.publish_to_all_platforms(video)
        assert result == {}
        assert not workflow_disabled.config.enable_publishing

    def test_publish_requires_confirmation_by_default(self, tmp_path):
        """Verify publish requires confirmation by default"""
        config = PromotionConfig(
            base_download_path=str(tmp_path),
            found_videos_path=str(tmp_path / "found"),
            youtube_api_key="test",
            telegram_bot_token="test",
            claude_api_key="test"
        )
        assert config.require_confirmation == True


class TestSchedulerProtection:
    """Test that scheduler is disabled by default"""

    def test_discovery_task_skipped_when_auto_schedule_disabled(self, workflow_disabled):
        """Verify discovery task returns early when auto_schedule disabled"""
        with patch.object(workflow_disabled, 'discover_videos') as mock_discover:
            workflow_disabled._execute_discovery_task()
            mock_discover.assert_not_called()
            assert not workflow_disabled.config.enable_auto_schedule

    def test_report_task_skipped_when_auto_schedule_disabled(self, workflow_disabled):
        """Verify report task returns early when auto_schedule disabled"""
        with patch.object(workflow_disabled.db, 'get_all_videos') as mock_get:
            workflow_disabled._execute_weekly_report_task()
            mock_get.assert_not_called()


class TestDefaultSecurity:
    """Test that defaults are secure (disabled)"""

    def test_all_protections_disabled_by_default(self, tmp_path):
        """Verify all protections are disabled by default"""
        config = PromotionConfig(
            base_download_path=str(tmp_path),
            found_videos_path=str(tmp_path / "found"),
            youtube_api_key="test",
            telegram_bot_token="test",
            claude_api_key="test"
        )

        assert config.enable_networking == False
        assert config.enable_downloads == False
        assert config.enable_publishing == False
        assert config.enable_auto_schedule == False
        assert config.require_confirmation == True
