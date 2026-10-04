"""Tests for WorkflowScheduler"""

import pytest
import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
from pytz import timezone

from promotion_agent.scheduler import WorkflowScheduler, MOSCOW_TZ


class TestSchedulerInitialization:
    """Test scheduler initialization and state management"""

    def test_scheduler_init_with_timezone(self, tmp_path):
        """Verify scheduler initializes with Moscow timezone"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))

        assert scheduler.scheduler is not None
        assert scheduler.jobs_registry is not None
        assert str(MOSCOW_TZ) == "Europe/Moscow"

    def test_scheduler_state_file_created(self, tmp_path):
        """Verify state file path is set correctly"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))

        assert scheduler.state_file == tmp_path / "scheduler_state.json"

    def test_scheduler_loads_existing_state(self, tmp_path):
        """Verify scheduler loads persisted state from disk"""
        # Create initial state file
        state_data = {
            "task_1": {
                "id": "task_1",
                "name": "Test Task",
                "status": "active",
                "error_count": 0
            }
        }
        state_file = tmp_path / "scheduler_state.json"
        state_file.write_text(json.dumps(state_data, ensure_ascii=False), encoding='utf-8')

        # Load scheduler - should load existing state
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))

        assert "task_1" in scheduler.jobs_registry
        assert scheduler.jobs_registry["task_1"]["name"] == "Test Task"

    def test_scheduler_handles_corrupt_state_file(self, tmp_path):
        """Verify scheduler handles corrupt state file gracefully"""
        # Create corrupt state file
        state_file = tmp_path / "scheduler_state.json"
        state_file.write_text("{ invalid json", encoding='utf-8')

        # Should not crash - initialize empty
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))

        assert scheduler.jobs_registry == {}


class TestSchedulerTasks:
    """Test task scheduling functionality"""

    def test_add_weekly_task_tuesday(self, tmp_path):
        """Verify adding a weekly task for Tuesday"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))
        callback = Mock()

        job = scheduler.add_weekly_task(
            job_id="test_task_tue",
            task_name="Tuesday Discovery",
            callback=callback,
            day_of_week="tue",
            hour=10,
            minute=0,
            description="Weekly video discovery"
        )

        assert job is not None
        assert "test_task_tue" in scheduler.jobs_registry

        task_data = scheduler.jobs_registry["test_task_tue"]
        assert task_data["day"] == "tue"
        assert task_data["time"] == "10:00"
        assert task_data["status"] == "active"

    def test_add_weekly_task_saturday(self, tmp_path):
        """Verify adding a weekly task for Saturday"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))
        callback = Mock()

        job = scheduler.add_weekly_task(
            job_id="weekly_report_sat",
            task_name="Weekly Report",
            callback=callback,
            day_of_week="sat",
            hour=10,
            minute=0,
            description="Generate weekly statistics"
        )

        assert job is not None
        task_data = scheduler.jobs_registry["weekly_report_sat"]
        assert task_data["name"] == "Weekly Report"
        assert task_data["day"] == "sat"

    def test_add_task_saves_state_to_disk(self, tmp_path):
        """Verify adding a task persists state to disk"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))
        callback = Mock()

        scheduler.add_weekly_task(
            job_id="persist_test",
            task_name="Persistence Test",
            callback=callback,
            day_of_week="mon",
            hour=14,
            minute=30
        )

        # Verify state file exists and contains task
        state_file = tmp_path / "scheduler_state.json"
        assert state_file.exists()

        state_data = json.loads(state_file.read_text(encoding='utf-8'))
        assert "persist_test" in state_data

    def test_replace_existing_task(self, tmp_path):
        """Verify replacing existing task with same ID"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))
        callback1 = Mock()
        callback2 = Mock()

        # Add first task
        scheduler.add_weekly_task(
            job_id="replace_me",
            task_name="First Version",
            callback=callback1,
            day_of_week="mon"
        )

        # Replace with second task
        scheduler.add_weekly_task(
            job_id="replace_me",
            task_name="Second Version",
            callback=callback2,
            day_of_week="tue"
        )

        task_data = scheduler.jobs_registry["replace_me"]
        assert task_data["name"] == "Second Version"
        assert task_data["day"] == "tue"


class TestSchedulerLifecycle:
    """Test scheduler start/stop/pause/resume"""

    def test_scheduler_start_stop(self, tmp_path):
        """Verify scheduler can start and stop"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))

        assert not scheduler.scheduler.running

        scheduler.start()
        assert scheduler.scheduler.running

        scheduler.stop()
        assert not scheduler.scheduler.running

    def test_pause_resume_job(self, tmp_path):
        """Verify pausing and resuming individual jobs"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))
        callback = Mock()

        scheduler.add_weekly_task(
            job_id="pause_test",
            task_name="Pause Test",
            callback=callback,
            day_of_week="mon"
        )

        # Pause job
        assert scheduler.pause_job("pause_test")
        assert scheduler.jobs_registry["pause_test"]["status"] == "paused"

        # Resume job
        assert scheduler.resume_job("pause_test")
        assert scheduler.jobs_registry["pause_test"]["status"] == "active"

    def test_pause_nonexistent_job(self, tmp_path):
        """Verify pausing nonexistent job returns False"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))

        assert not scheduler.pause_job("nonexistent")

    def test_no_duplicate_jobs(self, tmp_path):
        """Verify no duplicate jobs with same ID"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))
        callback = Mock()

        scheduler.add_weekly_task(
            job_id="unique_job",
            task_name="Task One",
            callback=callback,
            day_of_week="mon"
        )

        # Add second task with same ID - should replace
        scheduler.add_weekly_task(
            job_id="unique_job",
            task_name="Task Two",
            callback=callback,
            day_of_week="tue"
        )

        # Only one job in registry
        assert len([j for j in scheduler.jobs_registry if j == "unique_job"]) == 1


class TestSchedulerStatus:
    """Test status reporting"""

    def test_get_status_empty_scheduler(self, tmp_path):
        """Verify status report for scheduler with no jobs"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))

        status = scheduler.get_status()

        assert status["timezone"] == "Europe/Moscow"
        assert status["total_jobs"] == 0
        assert isinstance(status["jobs"], list)

    def test_get_status_with_jobs(self, tmp_path):
        """Verify status report includes all scheduled jobs"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))
        callback = Mock()

        scheduler.add_weekly_task(
            job_id="job_1",
            task_name="Job One",
            callback=callback,
            day_of_week="mon"
        )

        scheduler.add_weekly_task(
            job_id="job_2",
            task_name="Job Two",
            callback=callback,
            day_of_week="fri"
        )

        status = scheduler.get_status()

        assert status["total_jobs"] == 2
        assert any(j["id"] == "job_1" for j in status["jobs"])
        assert any(j["id"] == "job_2" for j in status["jobs"])

    def test_status_contains_last_check_timestamp(self, tmp_path):
        """Verify status includes current timestamp"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))

        status = scheduler.get_status()

        assert "last_check" in status
        # Should be recent timestamp
        check_time = datetime.fromisoformat(status["last_check"])
        assert (datetime.now(MOSCOW_TZ) - check_time).total_seconds() < 5


class TestSchedulerErrorHandling:
    """Test error handling and tracking"""

    def test_task_execution_with_error(self, tmp_path):
        """Verify error is tracked when task fails"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))

        def failing_callback():
            raise ValueError("Test error")

        scheduler.add_weekly_task(
            job_id="error_task",
            task_name="Error Task",
            callback=failing_callback,
            day_of_week="mon"
        )

        # Manually execute with error tracking
        scheduler._execute_with_tracking("error_task", "Error Task", failing_callback)

        task_data = scheduler.jobs_registry["error_task"]
        assert task_data["error_count"] == 1
        assert task_data["status"] == "error"
        assert "Test error" in task_data.get("last_error", "")

    def test_get_missed_tasks(self, tmp_path):
        """Verify missed tasks are reported"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))

        # Manually set up a job with errors
        scheduler.jobs_registry["missed_task"] = {
            "id": "missed_task",
            "name": "Missed Task",
            "error_count": 3,
            "last_error": "Timeout",
            "last_error_time": datetime.now(MOSCOW_TZ).isoformat()
        }

        missed = scheduler.get_missed_tasks()

        assert len(missed) == 1
        assert missed[0]["job_id"] == "missed_task"
        assert missed[0]["error_count"] == 3

    def test_no_missed_tasks_when_healthy(self, tmp_path):
        """Verify no missed tasks when all jobs are healthy"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))
        callback = Mock()

        scheduler.add_weekly_task(
            job_id="healthy_task",
            task_name="Healthy",
            callback=callback,
            day_of_week="mon"
        )

        # Mark as successful
        scheduler._execute_with_tracking("healthy_task", "Healthy", callback)

        missed = scheduler.get_missed_tasks()
        assert len(missed) == 0


class TestSchedulerIntegration:
    """Integration tests for complete workflow"""

    def test_full_weekly_schedule_moscow_tz(self, tmp_path):
        """Verify complete weekly schedule with Moscow timezone"""
        scheduler = WorkflowScheduler(state_dir=str(tmp_path))
        callbacks = {
            "discovery_tue": Mock(),
            "discovery_fri": Mock(),
            "report_sat": Mock()
        }

        # Add full schedule
        scheduler.add_weekly_task(
            "discovery_tue", "Tuesday Discovery",
            callbacks["discovery_tue"], "tue", 10, 0
        )
        scheduler.add_weekly_task(
            "discovery_fri", "Friday Discovery",
            callbacks["discovery_fri"], "fri", 10, 0
        )
        scheduler.add_weekly_task(
            "report_sat", "Saturday Report",
            callbacks["report_sat"], "sat", 10, 0
        )

        status = scheduler.get_status()

        assert status["total_jobs"] == 3
        assert all(cb.call_count == 0 for cb in callbacks.values())

    def test_state_persistence_across_instances(self, tmp_path):
        """Verify state persists when scheduler is recreated"""
        # Create scheduler and add task
        scheduler1 = WorkflowScheduler(state_dir=str(tmp_path))
        scheduler1.add_weekly_task(
            "persistent_task",
            "Persistent Task",
            Mock(),
            "mon"
        )

        # Create new scheduler instance - should load state
        scheduler2 = WorkflowScheduler(state_dir=str(tmp_path))

        assert "persistent_task" in scheduler2.jobs_registry
        assert scheduler2.jobs_registry["persistent_task"]["name"] == "Persistent Task"
