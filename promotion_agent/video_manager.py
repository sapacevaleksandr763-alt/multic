"""Video versioning and storage management"""

import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict, field

logger = logging.getLogger(__name__)


@dataclass
class VideoVersion:
    """Video version metadata"""
    video_id: str  # e.g., "vid_001"
    version: str  # e.g., "1", "1.1", "1.2"
    filename: str
    local_path: str
    size_bytes: int
    duration_seconds: Optional[int]
    file_hash: str
    status: str  # draft, approved, rejected, published
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    approved_at: Optional[str] = None
    rejected_at: Optional[str] = None
    rejection_reason: Optional[str] = None
    notes: str = ""


class VideoManager:
    """Manage video versions and metadata"""

    def __init__(self, base_path: str = r"C:\Users\Alex\Downloads\rutube-videos"):
        self.base_path = Path(base_path)
        self.storage_dir = self.base_path / ".local_storage"
        self.storage_dir.mkdir(exist_ok=True)

        self.versions_file = self.storage_dir / "video_versions.json"
        self.videos_file = self.storage_dir / "videos.json"

        self._versions = self._load_versions()
        self._videos = self._load_videos()

    def _load_versions(self) -> Dict[str, List[dict]]:
        """Load versions from storage"""
        if self.versions_file.exists():
            try:
                with open(self.versions_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Error loading versions: {e}")
        return {}

    def _load_videos(self) -> Dict[str, dict]:
        """Load videos from storage"""
        if self.videos_file.exists():
            try:
                with open(self.videos_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Error loading videos: {e}")
        return {}

    def _save_versions(self):
        """Save versions to storage"""
        try:
            with open(self.versions_file, 'w', encoding='utf-8') as f:
                json.dump(self._versions, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Error saving versions: {e}")

    def _save_videos(self):
        """Save videos to storage"""
        try:
            with open(self.videos_file, 'w', encoding='utf-8') as f:
                json.dump(self._videos, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Error saving videos: {e}")

    def _compute_file_hash(self, file_path: str) -> str:
        """Compute SHA256 hash of file"""
        import hashlib
        try:
            sha256_hash = hashlib.sha256()
            with open(file_path, "rb") as f:
                for byte_block in iter(lambda: f.read(4096), b""):
                    sha256_hash.update(byte_block)
            return sha256_hash.hexdigest()
        except Exception as e:
            logger.error(f"Error computing hash: {e}")
            return ""

    def add_video(self, video_id: str, filename: str, local_path: str,
                  size_bytes: int, duration_seconds: Optional[int]) -> bool:
        """Add original video (version 1)"""
        try:
            if video_id in self._videos:
                logger.warning(f"Video {video_id} already exists")
                return False

            file_hash = self._compute_file_hash(local_path)

            self._videos[video_id] = {
                "id": video_id,
                "filename": filename,
                "local_path": local_path,
                "size_bytes": size_bytes,
                "duration_seconds": duration_seconds,
                "file_hash": file_hash,
                "created_at": datetime.now().isoformat(),
                "current_version": "1"
            }

            # Create version 1 (original)
            if video_id not in self._versions:
                self._versions[video_id] = []

            version_data = {
                "video_id": video_id,
                "version": "1",
                "filename": filename,
                "local_path": local_path,
                "size_bytes": size_bytes,
                "duration_seconds": duration_seconds,
                "file_hash": file_hash,
                "status": "draft",
                "created_at": datetime.now().isoformat(),
                "approved_at": None,
                "rejected_at": None,
                "rejection_reason": None,
                "notes": "Original video"
            }

            self._versions[video_id].append(version_data)
            self._save_versions()
            self._save_videos()

            logger.info(f"Added video {video_id} version 1")
            return True
        except Exception as e:
            logger.error(f"Error adding video: {e}")
            return False

    def create_version(self, video_id: str, edited_path: str,
                      size_bytes: int, duration_seconds: Optional[int]) -> Optional[str]:
        """Create new version (1.1, 1.2, etc.) for edited video"""
        try:
            if video_id not in self._videos:
                logger.error(f"Video {video_id} not found")
                return None

            versions_list = self._versions.get(video_id, [])

            # Find next version number
            max_version = "1"
            for v in versions_list:
                if v["version"] != "1":
                    max_version = v["version"]

            # Parse version number
            if "." in max_version:
                base, minor = max_version.split(".")
                next_minor = int(minor) + 1
                next_version = f"{base}.{next_minor}"
            else:
                next_version = "1.1"

            file_hash = self._compute_file_hash(edited_path)

            # Reset approval of previous version
            if versions_list:
                versions_list[-1]["approved_at"] = None

            version_data = {
                "video_id": video_id,
                "version": next_version,
                "filename": Path(edited_path).name,
                "local_path": edited_path,
                "size_bytes": size_bytes,
                "duration_seconds": duration_seconds,
                "file_hash": file_hash,
                "status": "draft",
                "created_at": datetime.now().isoformat(),
                "approved_at": None,
                "rejected_at": None,
                "rejection_reason": None,
                "notes": f"Edited version {next_version}"
            }

            self._versions[video_id].append(version_data)
            self._videos[video_id]["current_version"] = next_version

            self._save_versions()
            self._save_videos()

            logger.info(f"Created version {next_version} for video {video_id}")
            return next_version
        except Exception as e:
            logger.error(f"Error creating version: {e}")
            return None

    def approve_version(self, video_id: str, version: str) -> bool:
        """Approve specific version"""
        try:
            versions_list = self._versions.get(video_id, [])
            for v in versions_list:
                if v["version"] == version:
                    v["status"] = "approved"
                    v["approved_at"] = datetime.now().isoformat()
                    self._save_versions()
                    logger.info(f"Approved version {version} of video {video_id}")
                    return True

            logger.error(f"Version {version} not found for video {video_id}")
            return False
        except Exception as e:
            logger.error(f"Error approving version: {e}")
            return False

    def reject_version(self, video_id: str, version: str, reason: str = "") -> bool:
        """Reject specific version"""
        try:
            versions_list = self._versions.get(video_id, [])
            for v in versions_list:
                if v["version"] == version:
                    v["status"] = "rejected"
                    v["rejected_at"] = datetime.now().isoformat()
                    v["rejection_reason"] = reason
                    self._save_versions()
                    logger.info(f"Rejected version {version} of video {video_id}")
                    return True

            logger.error(f"Version {version} not found for video {video_id}")
            return False
        except Exception as e:
            logger.error(f"Error rejecting version: {e}")
            return False

    def reset_approval_if_changed(self, video_id: str, version: str) -> bool:
        """Reset approval if file has changed (hash mismatch)"""
        try:
            versions_list = self._versions.get(video_id, [])
            for v in versions_list:
                if v["version"] == version:
                    if Path(v["local_path"]).exists():
                        new_hash = self._compute_file_hash(v["local_path"])
                        if new_hash != v["file_hash"]:
                            v["approved_at"] = None
                            v["status"] = "draft"
                            v["file_hash"] = new_hash
                            self._save_versions()
                            logger.info(f"Reset approval for version {version}: file changed")
                            return True
                    return False

            logger.error(f"Version {version} not found for video {video_id}")
            return False
        except Exception as e:
            logger.error(f"Error resetting approval: {e}")
            return False

    def get_version(self, video_id: str, version: str) -> Optional[dict]:
        """Get version metadata"""
        versions_list = self._versions.get(video_id, [])
        for v in versions_list:
            if v["version"] == version:
                return v
        return None

    def get_versions(self, video_id: str) -> List[dict]:
        """Get all versions of video"""
        return self._versions.get(video_id, [])

    def get_video(self, video_id: str) -> Optional[dict]:
        """Get video metadata"""
        return self._videos.get(video_id)
