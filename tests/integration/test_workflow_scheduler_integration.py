"""Integration tests for Workflow with Scheduler"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path
from promotion_agent.workflow import PromotionWorkflow
from promotion_agent.config import PromotionConfig


@pytest.fixture
def config(tmp_path):
    """Create test config"""
    return PromotionConfig(
        base_download_path=str(tmp_path / "downloads"),
        found_videos_path=str(tmp_path / "found"),
        youtube_api_key="test_key",
        telegram_bot_token="test_token",
        claude_api_key="test_claude_key"
    )


@pytest.fixture
def workflow(config, tmp_path):
    """Create workflow with temporary paths"""
    # Create directories
    Path(config.base_download_path).mkdir(parents=True, exist_ok=True)
    Path(config.found_videos_path).mkdir(parents=True, exist_ok=True)

    return PromotionWorkflow(config)


class TestWorkflowSchedulerIntegration:
    """Test workflow with scheduler integration"""

    def test_workflow_initializes_with_scheduler(self, workflow):
        """Verify workflow initializes scheduler"""
        assert workflow.scheduler is not None
        assert not workflow.scheduler.scheduler.running

    def test_workflow_has_rights_checker(self, workflow):
        """Verify workflow has rights checker"""
        assert workflow.rights_checker is not None

    def test_workflow_has_analytics(self, workflow):
        """Verify workflow has analytics"""
        assert workflow.analytics is not None

    def test_workflow_has_reporters(self, workflow):
        """Verify workflow has discovery and weekly reporters"""
        assert workflow.discovery_reporter is not None
        assert workflow.weekly_reporter is not None

    def test_setup_recurring_schedule(self, workflow):
        """Verify schedule setup creates all tasks"""
        workflow.setup_recurring_schedule()

        status = workflow.scheduler.get_status()

        assert status["total_jobs"] == 3
        job_names = [j["name"] for j in status["jobs"]]
        assert "Tuesday Video Discovery" in job_names
        assert "Friday Video Discovery" in job_names
        assert "Saturday Weekly Report" in job_names

    def test_scheduler_start_stop(self, workflow):
        """Verify scheduler can start and stop"""
        workflow.setup_recurring_schedule()

        # Start
        workflow.start_scheduler()
        assert workflow.scheduler.scheduler.running

        # Stop
        workflow.stop_scheduler()
        assert not workflow.scheduler.scheduler.running

    def test_get_scheduler_status(self, workflow):
        """Verify getting scheduler status"""
        workflow.setup_recurring_schedule()

        status = workflow.get_scheduler_status()

        assert "scheduler_running" in status
        assert "timezone" in status
        assert "total_jobs" in status
        assert status["total_jobs"] == 3

    def test_discovery_task_with_no_videos(self, workflow):
        """Verify discovery task handles no videos"""
        workflow.setup_recurring_schedule()

        # Mock discover_videos to return empty
        with patch.object(workflow, 'discover_videos', return_value=[]):
            workflow._execute_discovery_task()
            # Should not raise

    def test_weekly_report_task_with_no_videos(self, workflow):
        """Verify weekly report task handles no published videos"""
        workflow.setup_recurring_schedule()

        # Mock database to return empty
        with patch.object(workflow.db, 'get_all_videos', return_value=[]):
            workflow._execute_weekly_report_task()
            # Should not raise

    def test_scheduler_state_persistence(self, workflow, tmp_path):
        """Verify scheduler state persists"""
        workflow.setup_recurring_schedule()

        # Check state file was created
        state_file = tmp_path / "downloads" / "scheduler_state.json"
        assert state_file.exists()

    def test_rights_checker_integration_in_workflow(self, workflow):
        """Verify rights checker is accessible from workflow"""
        from promotion_agent.rights_checker import MaterialSource

        # Use rights checker through workflow
        rights = workflow.rights_checker.check_material("test_001", MaterialSource.OWN)

        assert rights.material_id == "test_001"
        assert rights.status.value == "confirmed"
