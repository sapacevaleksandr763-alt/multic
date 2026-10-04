"""Tests for RightsChecker"""

import pytest
from datetime import datetime
from promotion_agent.rights_checker import (
    RightsChecker,
    MaterialSource,
    RightsStatus,
    MaterialRights
)


class TestRightsCheckerInitialization:
    """Test initialization"""

    def test_rights_checker_init(self):
        """Verify RightsChecker initializes correctly"""
        checker = RightsChecker()

        assert checker.rights_database == {}


class TestMaterialSource:
    """Test material source enum"""

    def test_material_sources_exist(self):
        """Verify all material sources are defined"""
        assert MaterialSource.OWN.value == "own"
        assert MaterialSource.LICENSED.value == "licensed"
        assert MaterialSource.THIRD_PARTY.value == "third_party"
        assert MaterialSource.UNKNOWN.value == "unknown"


class TestRightsStatus:
    """Test rights status enum"""

    def test_rights_statuses_exist(self):
        """Verify all rights statuses are defined"""
        assert RightsStatus.CONFIRMED.value == "confirmed"
        assert RightsStatus.PENDING.value == "pending"
        assert RightsStatus.DENIED.value == "denied"
        assert RightsStatus.UNKNOWN.value == "unknown"


class TestCheckMaterial:
    """Test material rights checking"""

    def test_check_own_material_auto_approved(self):
        """Verify OWN material is automatically approved"""
        checker = RightsChecker()

        rights = checker.check_material("video_001", MaterialSource.OWN)

        assert rights.material_id == "video_001"
        assert rights.source == MaterialSource.OWN
        assert rights.status == RightsStatus.CONFIRMED
        assert rights.can_download == True
        assert rights.can_modify == True
        assert rights.can_publish == True

    def test_check_licensed_material_auto_approved(self):
        """Verify LICENSED material is automatically approved"""
        checker = RightsChecker()

        rights = checker.check_material("video_002", MaterialSource.LICENSED)

        assert rights.source == MaterialSource.LICENSED
        assert rights.status == RightsStatus.CONFIRMED
        assert rights.can_download == True
        assert rights.can_publish == True

    def test_check_third_party_material_pending(self):
        """Verify THIRD_PARTY material requires confirmation"""
        checker = RightsChecker()

        rights = checker.check_material("video_003", MaterialSource.THIRD_PARTY)

        assert rights.source == MaterialSource.THIRD_PARTY
        assert rights.status == RightsStatus.PENDING
        assert rights.can_download == False
        assert rights.can_publish == False

    def test_check_unknown_material_pending(self):
        """Verify UNKNOWN material is marked as pending"""
        checker = RightsChecker()

        rights = checker.check_material("video_004", MaterialSource.UNKNOWN)

        assert rights.source == MaterialSource.UNKNOWN
        assert rights.status == RightsStatus.PENDING

    def test_check_material_returns_cached(self):
        """Verify checking same material twice returns cached result"""
        checker = RightsChecker()

        # First check
        rights1 = checker.check_material("video_005", MaterialSource.OWN)

        # Second check - should be same object
        rights2 = checker.check_material("video_005", MaterialSource.OWN)

        assert rights1.material_id == rights2.material_id
        assert rights1.status == rights2.status


class TestConfirmRights:
    """Test rights confirmation by user"""

    def test_confirm_rights_for_third_party(self):
        """Verify confirming rights for third-party material"""
        checker = RightsChecker()

        # Start with pending
        rights = checker.check_material("video_006", MaterialSource.THIRD_PARTY)
        assert rights.status == RightsStatus.PENDING

        # Confirm rights (can download and publish)
        confirmed = checker.confirm_rights(
            "video_006",
            can_download=True,
            can_modify=True,
            can_publish=True
        )

        assert confirmed.status == RightsStatus.CONFIRMED
        assert confirmed.can_download == True
        assert confirmed.can_publish == True
        assert confirmed.checked_by == "user"
        assert confirmed.checked_at is not None

    def test_confirm_rights_updates_cache(self):
        """Verify confirming rights updates cached record"""
        checker = RightsChecker()

        checker.check_material("video_007", MaterialSource.THIRD_PARTY)
        checker.confirm_rights(
            "video_007",
            can_download=True,
            can_modify=True,
            can_publish=True
        )

        # Get again - should be confirmed now
        rights = checker.get_rights("video_007")
        assert rights.status == RightsStatus.CONFIRMED

    def test_confirm_rights_partial(self):
        """Verify partial rights confirmation"""
        checker = RightsChecker()

        checker.check_material("video_008", MaterialSource.THIRD_PARTY)
        confirmed = checker.confirm_rights(
            "video_008",
            can_download=True,
            can_modify=False,
            can_publish=False
        )

        assert confirmed.status == RightsStatus.CONFIRMED
        assert confirmed.can_download == True
        assert confirmed.can_modify == False

    def test_confirm_with_no_permissions_denies(self):
        """Verify confirming with no permissions denies material"""
        checker = RightsChecker()

        checker.check_material("video_009", MaterialSource.THIRD_PARTY)
        result = checker.confirm_rights(
            "video_009",
            can_download=False,
            can_modify=False,
            can_publish=False
        )

        assert result.status == RightsStatus.DENIED


class TestDenyRights:
    """Test rights denial"""

    def test_deny_rights_for_material(self):
        """Verify denying rights for material"""
        checker = RightsChecker()

        rights = checker.check_material("video_010", MaterialSource.THIRD_PARTY)
        assert rights.status == RightsStatus.PENDING

        denied = checker.deny_material("video_010", reason="Copyright claim")

        assert denied.status == RightsStatus.DENIED
        assert denied.can_download == False
        assert denied.can_publish == False
        assert "Copyright claim" in denied.notes

    def test_deny_nonexistent_material(self):
        """Verify denying material not in database"""
        checker = RightsChecker()

        denied = checker.deny_material("video_011", reason="Unknown source")

        assert denied.status == RightsStatus.DENIED
        assert denied.material_id == "video_011"


class TestCanProcessMaterial:
    """Test material processing permission check"""

    def test_can_process_own_material(self):
        """Verify OWN material can be processed"""
        checker = RightsChecker()
        checker.check_material("video_012", MaterialSource.OWN)

        can_process, reason = checker.can_process_material("video_012")

        assert can_process == True
        assert reason == "Material cleared for processing"

    def test_can_process_licensed_material(self):
        """Verify LICENSED material can be processed"""
        checker = RightsChecker()
        checker.check_material("video_013", MaterialSource.LICENSED)

        can_process, reason = checker.can_process_material("video_013")

        assert can_process == True

    def test_cannot_process_pending_material(self):
        """Verify PENDING material cannot be processed"""
        checker = RightsChecker()
        checker.check_material("video_014", MaterialSource.THIRD_PARTY)

        can_process, reason = checker.can_process_material("video_014")

        assert can_process == False
        assert "Awaiting user confirmation" in reason

    def test_cannot_process_denied_material(self):
        """Verify DENIED material cannot be processed"""
        checker = RightsChecker()
        checker.check_material("video_015", MaterialSource.THIRD_PARTY)
        checker.deny_material("video_015")

        can_process, reason = checker.can_process_material("video_015")

        assert can_process == False
        assert "denied" in reason.lower()

    def test_cannot_process_nonexistent_material(self):
        """Verify nonexistent material cannot be processed"""
        checker = RightsChecker()

        can_process, reason = checker.can_process_material("nonexistent")

        assert can_process == False
        assert "not in rights database" in reason


class TestMaterialRights:
    """Test MaterialRights dataclass"""

    def test_material_rights_creation(self):
        """Verify MaterialRights can be created"""
        rights = MaterialRights(
            material_id="video_016",
            source=MaterialSource.OWN,
            status=RightsStatus.CONFIRMED,
            can_download=True,
            can_modify=True,
            can_publish=True,
            notes="Test material"
        )

        assert rights.material_id == "video_016"
        assert rights.can_download == True
        assert rights.notes == "Test material"

    def test_material_rights_timestamp(self):
        """Verify MaterialRights can include timestamp"""
        now = datetime.now()
        rights = MaterialRights(
            material_id="video_017",
            source=MaterialSource.LICENSED,
            status=RightsStatus.CONFIRMED,
            checked_by="user",
            checked_at=now
        )

        assert rights.checked_at == now
        assert rights.checked_by == "user"


class TestGetRights:
    """Test getting rights information"""

    def test_get_rights_existing(self):
        """Verify getting existing rights"""
        checker = RightsChecker()
        checker.check_material("video_018", MaterialSource.OWN)

        rights = checker.get_rights("video_018")

        assert rights is not None
        assert rights.material_id == "video_018"

    def test_get_rights_nonexistent(self):
        """Verify getting nonexistent rights returns None"""
        checker = RightsChecker()

        rights = checker.get_rights("nonexistent")

        assert rights is None


class TestRightsCheckerIntegration:
    """Integration tests"""

    def test_full_workflow_third_party_approval(self):
        """Test complete workflow for third-party material approval"""
        checker = RightsChecker()

        # 1. Check material - should be pending
        rights = checker.check_material("video_int_1", MaterialSource.THIRD_PARTY)
        assert rights.status == RightsStatus.PENDING
        can_process, _ = checker.can_process_material("video_int_1")
        assert can_process == False

        # 2. User approves
        confirmed = checker.confirm_rights(
            "video_int_1",
            can_download=True,
            can_modify=True,
            can_publish=True
        )
        assert confirmed.status == RightsStatus.CONFIRMED

        # 3. Now can process
        can_process, _ = checker.can_process_material("video_int_1")
        assert can_process == True

    def test_full_workflow_denied_material(self):
        """Test complete workflow for denied material"""
        checker = RightsChecker()

        # 1. Check unknown material
        rights = checker.check_material("video_int_2", MaterialSource.UNKNOWN)
        assert rights.status == RightsStatus.PENDING

        # 2. User denies
        denied = checker.deny_material("video_int_2", reason="Copyright issue")
        assert denied.status == RightsStatus.DENIED

        # 3. Cannot process
        can_process, _ = checker.can_process_material("video_int_2")
        assert can_process == False

    def test_multiple_materials_independent(self):
        """Verify multiple materials are tracked independently"""
        checker = RightsChecker()

        # Create three materials
        checker.check_material("video_a", MaterialSource.OWN)
        checker.check_material("video_b", MaterialSource.THIRD_PARTY)
        checker.check_material("video_c", MaterialSource.LICENSED)

        # Approve one third-party
        checker.confirm_rights(
            "video_b",
            can_download=True,
            can_modify=True,
            can_publish=True
        )

        # Check states independently
        can_a, _ = checker.can_process_material("video_a")
        can_b, _ = checker.can_process_material("video_b")
        can_c, _ = checker.can_process_material("video_c")

        assert can_a == True  # OWN
        assert can_b == True  # Confirmed
        assert can_c == True  # LICENSED

    def test_auto_approval_performance(self):
        """Verify automatic approval is immediate (no delays)"""
        checker = RightsChecker()

        import time
        start = time.time()

        # Check 100 OWN materials
        for i in range(100):
            checker.check_material(f"video_{i}", MaterialSource.OWN)

        elapsed = time.time() - start

        # Should be very fast (< 100ms for 100 materials)
        assert elapsed < 0.1

    def test_confirm_rights_nonexistent_raises(self):
        """Verify confirming nonexistent material raises error"""
        checker = RightsChecker()

        with pytest.raises(ValueError):
            checker.confirm_rights(
                "nonexistent",
                can_download=True,
                can_modify=True,
                can_publish=True
            )
