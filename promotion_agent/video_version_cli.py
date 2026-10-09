"""CLI commands for video version management"""

import logging
from pathlib import Path
from typing import Optional
from promotion_agent.video_manager import VideoManager

logger = logging.getLogger(__name__)


class VideoVersionCLI:
    """CLI interface for video versioning"""

    def __init__(self, base_path: str = r"C:\Users\Alex\Downloads\rutube-videos"):
        self.manager = VideoManager(base_path=base_path)

    def add_video(self, video_path: str, video_id: Optional[str] = None) -> bool:
        """Add original video to version manager"""
        path = Path(video_path)
        if not path.exists():
            logger.error(f"Video file not found: {video_path}")
            return False

        if video_id is None:
            video_id = f"vid_{path.stem}"

        size_bytes = path.stat().st_size

        # Get duration if possible
        from promotion_agent.video_trimmer import VideoTrimmer
        duration = VideoTrimmer.get_video_duration(video_path)

        result = self.manager.add_video(
            video_id=video_id,
            filename=path.name,
            local_path=str(path),
            size_bytes=size_bytes,
            duration_seconds=duration
        )

        if result:
            print(f"✅ Added video: {video_id}")
            print(f"   File: {path.name}")
            print(f"   Size: {size_bytes / (1024*1024):.2f} MB")
            if duration:
                print(f"   Duration: {int(duration)}s")
        else:
            print(f"❌ Failed to add video: {video_id}")

        return result

    def create_version(self, video_id: str, edited_path: str) -> bool:
        """Create new version from edited video"""
        path = Path(edited_path)
        if not path.exists():
            logger.error(f"Edited video not found: {edited_path}")
            return False

        size_bytes = path.stat().st_size

        from promotion_agent.video_trimmer import VideoTrimmer
        duration = VideoTrimmer.get_video_duration(edited_path)

        new_version = self.manager.create_version(
            video_id=video_id,
            edited_path=str(path),
            size_bytes=size_bytes,
            duration_seconds=duration
        )

        if new_version:
            print(f"✅ Created version: {new_version}")
            print(f"   File: {path.name}")
            print(f"   Size: {size_bytes / (1024*1024):.2f} MB")
            if duration:
                print(f"   Duration: {int(duration)}s")
        else:
            print(f"❌ Failed to create version for {video_id}")

        return new_version is not None

    def approve_version(self, video_id: str, version: str) -> bool:
        """Approve specific version"""
        result = self.manager.approve_version(video_id, version)
        if result:
            print(f"✅ Approved: {video_id} version {version}")
        else:
            print(f"❌ Failed to approve: {video_id} version {version}")
        return result

    def reject_version(self, video_id: str, version: str, reason: str = "") -> bool:
        """Reject specific version"""
        result = self.manager.reject_version(video_id, version, reason)
        if result:
            print(f"✅ Rejected: {video_id} version {version}")
            if reason:
                print(f"   Reason: {reason}")
        else:
            print(f"❌ Failed to reject: {video_id} version {version}")
        return result

    def list_versions(self, video_id: str) -> None:
        """List all versions of a video"""
        versions = self.manager.get_versions(video_id)
        if not versions:
            print(f"No versions found for {video_id}")
            return

        print(f"\n📹 Video: {video_id}")
        print("-" * 70)
        for v in versions:
            status_icon = "✅" if v["status"] == "approved" else "❌" if v["status"] == "rejected" else "⏳"
            print(f"  {status_icon} Version {v['version']}: {v['status']}")
            print(f"     File: {v['filename']}")
            print(f"     Size: {v['size_bytes'] / (1024*1024):.2f} MB")
            if v['duration_seconds']:
                print(f"     Duration: {int(v['duration_seconds'])}s")
            print(f"     Created: {v['created_at'][:19]}")
            if v['approved_at']:
                print(f"     Approved: {v['approved_at'][:19]}")
            if v['rejected_at']:
                print(f"     Rejected: {v['rejected_at'][:19]}")
                if v['rejection_reason']:
                    print(f"     Reason: {v['rejection_reason']}")
            print()

    def list_all_videos(self) -> None:
        """List all videos"""
        videos = self.manager._videos
        if not videos:
            print("No videos found")
            return

        print("\n📹 Videos")
        print("-" * 70)
        for vid_id, video in videos.items():
            print(f"  {vid_id}")
            print(f"    File: {video['filename']}")
            print(f"    Size: {video['size_bytes'] / (1024*1024):.2f} MB")
            if video['duration_seconds']:
                print(f"    Duration: {int(video['duration_seconds'])}s")
            versions = self.manager.get_versions(vid_id)
            print(f"    Versions: {len(versions)}")
            for v in versions:
                print(f"      - {v['version']}: {v['status']}")
            print()

    def check_file_change(self, video_id: str, version: str) -> bool:
        """Check if file changed since approval"""
        result = self.manager.reset_approval_if_changed(video_id, version)
        if result:
            print(f"⚠️  File changed: {video_id} version {version}")
            print("   Approval reset to draft")
        else:
            print(f"✅ File unchanged: {video_id} version {version}")
        return result
