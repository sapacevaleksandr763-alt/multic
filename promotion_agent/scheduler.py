"""Workflow scheduler with timezone support and state persistence"""

import logging
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Callable
from pytz import timezone
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.job import Job

logger = logging.getLogger(__name__)

MOSCOW_TZ = timezone('Europe/Moscow')


class WorkflowScheduler:
    """Manages scheduled tasks for content discovery, reporting, and publishing"""

    def __init__(self, state_dir: str = None):
        self.scheduler = BackgroundScheduler(timezone=MOSCOW_TZ)
        self.state_file = Path(state_dir or ".") / "scheduler_state.json"
        self.jobs_registry: Dict[str, Dict] = {}

        self._load_state()
        logger.info(f"WorkflowScheduler initialized with timezone {MOSCOW_TZ}")

    def _load_state(self) -> None:
        """Load persisted job state from disk"""
        if self.state_file.exists():
            try:
                with open(self.state_file, 'r', encoding='utf-8') as f:
                    self.jobs_registry = json.load(f)
                logger.info(f"Loaded scheduler state: {len(self.jobs_registry)} jobs")
            except Exception as e:
                logger.warning(f"Failed to load scheduler state: {e}")
                self.jobs_registry = {}
        else:
            self.jobs_registry = {}

    def _save_state(self) -> None:
        """Persist job state to disk"""
        try:
            self.state_file.write_text(
                json.dumps(self.jobs_registry, indent=2, default=str, ensure_ascii=False),
                encoding='utf-8'
            )
        except Exception as e:
            logger.error(f"Failed to save scheduler state: {e}")

    def add_weekly_task(
        self,
        job_id: str,
        task_name: str,
        callback: Callable,
        day_of_week: str,
        hour: int = 10,
        minute: int = 0,
        description: str = "",
    ) -> Job:
        """
        Add a weekly scheduled task

        Args:
            job_id: Unique identifier for the job
            task_name: Human-readable task name
            callback: Function to execute
            day_of_week: 'mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'
            hour: Hour in Moscow timezone (0-23)
            minute: Minute (0-59)
            description: Task description
        """
        trigger = CronTrigger(
            day_of_week=day_of_week,
            hour=hour,
            minute=minute,
            timezone=MOSCOW_TZ
        )

        job = self.scheduler.add_job(
            self._execute_with_tracking,
            trigger=trigger,
            args=(job_id, task_name, callback),
            id=job_id,
            name=task_name,
            replace_existing=True,
            misfire_grace_time=300,  # 5 min grace for missed jobs
        )

        self.jobs_registry[job_id] = {
            "id": job_id,
            "name": task_name,
            "day": day_of_week,
            "time": f"{hour:02d}:{minute:02d}",
            "description": description,
            "status": "active",
            "last_run": None,
            "next_run": None,  # Will be set when scheduler starts
            "error_count": 0,
            "created_at": datetime.now(MOSCOW_TZ).isoformat(),
        }
        self._save_state()

        logger.info(f"Added task '{task_name}' for {day_of_week} {hour:02d}:{minute:02d} MSK")
        return job

    def _execute_with_tracking(
        self,
        job_id: str,
        task_name: str,
        callback: Callable
    ) -> None:
        """Execute callback with state tracking and error handling"""
        now = datetime.now(MOSCOW_TZ)
        logger.info(f"[{now.isoformat()}] Executing task: {task_name}")

        try:
            callback()

            # Update success tracking
            if job_id in self.jobs_registry:
                self.jobs_registry[job_id]["last_run"] = now.isoformat()
                self.jobs_registry[job_id]["error_count"] = 0
                self.jobs_registry[job_id]["status"] = "active"
                # next_run will be calculated by get_status()
                self._save_state()

            logger.info(f"Task '{task_name}' completed successfully")

        except Exception as e:
            logger.error(f"Task '{task_name}' failed: {e}", exc_info=True)

            # Track error
            if job_id in self.jobs_registry:
                self.jobs_registry[job_id]["error_count"] += 1
                self.jobs_registry[job_id]["status"] = "error"
                self.jobs_registry[job_id]["last_error"] = str(e)
                self.jobs_registry[job_id]["last_error_time"] = now.isoformat()
                self._save_state()

    def start(self) -> None:
        """Start the scheduler"""
        if not self.scheduler.running:
            self.scheduler.start()
            logger.info("Scheduler started")

    def stop(self) -> None:
        """Stop the scheduler gracefully"""
        if self.scheduler.running:
            self.scheduler.shutdown(wait=True)
            logger.info("Scheduler stopped")

    def get_status(self) -> Dict:
        """Get current scheduler status and all jobs"""
        jobs_list = []

        for job in self.scheduler.get_jobs():
            job_data = self.jobs_registry.get(job.id, {}).copy()
            job_data.update({
                "is_running": job is not None,
            })
            jobs_list.append(job_data)

        return {
            "scheduler_running": self.scheduler.running,
            "timezone": str(MOSCOW_TZ),
            "total_jobs": len(jobs_list),
            "jobs": jobs_list,
            "last_check": datetime.now(MOSCOW_TZ).isoformat(),
        }

    def pause_job(self, job_id: str) -> bool:
        """Pause a specific job"""
        if self.scheduler.get_job(job_id):
            self.scheduler.pause_job(job_id)
            if job_id in self.jobs_registry:
                self.jobs_registry[job_id]["status"] = "paused"
                self._save_state()
            logger.info(f"Job '{job_id}' paused")
            return True
        return False

    def resume_job(self, job_id: str) -> bool:
        """Resume a paused job"""
        if self.scheduler.get_job(job_id):
            self.scheduler.resume_job(job_id)
            if job_id in self.jobs_registry:
                self.jobs_registry[job_id]["status"] = "active"
                self._save_state()
            logger.info(f"Job '{job_id}' resumed")
            return True
        return False

    def get_missed_tasks(self) -> list:
        """Report tasks that were missed due to downtime"""
        missed = []
        for job_id, job_data in self.jobs_registry.items():
            if job_data.get("error_count", 0) > 0:
                missed.append({
                    "job_id": job_id,
                    "name": job_data.get("name"),
                    "error_count": job_data.get("error_count"),
                    "last_error": job_data.get("last_error"),
                    "last_error_time": job_data.get("last_error_time"),
                })
        return missed
