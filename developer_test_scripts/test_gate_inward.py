import sys
from decimal import Decimal
from pathlib import Path

# Add project root directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.auth.models import Role, User
from app.core.database import SessionLocal
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.gate_guard.schemas import (
    GateInwardCreate,
    GateInwardUpdate,
    MaterialType,
    QuantityUnit,
    SourceType,
)
from app.staff.gate_guard.service import gate_inward_service


def run_tests():
    db = SessionLocal()
    try:
        # 1. Fetch active operator user
        user = db.query(User).filter(User.is_active.is_(True)).first()
        if not user:
            print("No active user found in database. Seed user first.")
            return

        role = db.query(Role).filter_by(id=user.role_id).first()
        print(f"Testing as user: {user.username} (Role: {role.name if role else 'None'})")

        # 2. Cleanup leftover test entries if any
        test_vnum = "TEST99AA1111"
        db.query(GateInwardEntry).filter(GateInwardEntry.vehicle_number == test_vnum).delete()
        db.commit()

        # 3. Test Create Inward Entry
        inward_data = GateInwardCreate(
            vehicle_number="test 99 aa 1111",
            driver_name="Ramesh Kumar",
            driver_mobile="9876543210",
            transporter_name="Kisan Transport Co.",
            material_type=MaterialType.PADDY,
            source_type=SourceType.FARMER,
            source_name="Suresh Patel",
            source_location="Bara Banki, UP",
            reference_number="PO-2026-0089",
            challan_number="CH-9921",
            expected_quantity=Decimal("250.50"),
            expected_quantity_unit=QuantityUnit.QUINTALS,
            expected_bags=500,
            remarks="Arrived on schedule, physical documents checked",
        )

        entry = gate_inward_service.create_inward(db, inward_data, user.id)
        assert entry.id is not None
        assert entry.gate_token.startswith("GIN-")
        assert entry.vehicle_number == test_vnum
        assert entry.status == "REGISTERED"
        assert entry.expected_quantity == Decimal("250.50")
        assert entry.expected_bags == 500
        print(f"PASS: Vehicle registered successfully. Token: {entry.gate_token}, ID: {entry.id}")

        # 4. Test Duplicate Active Vehicle check
        try:
            gate_inward_service.create_inward(db, inward_data, user.id)
            assert False, "Should have raised ValueError for duplicate active vehicle"
        except ValueError as e:
            print(f"PASS: Duplicate active vehicle blocked correctly -> {e}")

        # 5. Test Get by ID and Get by Token
        found_by_id = gate_inward_service.get_by_id(db, entry.id)
        assert found_by_id.gate_token == entry.gate_token
        print("PASS: get_by_id verified.")

        found_by_token = gate_inward_service.get_by_token(db, entry.gate_token)
        assert found_by_token.id == entry.id
        print("PASS: get_by_token verified.")

        # 6. Test Printable Gate Pass generation
        gate_pass = gate_inward_service.get_gate_pass(db, entry.gate_token)
        assert gate_pass.gate_token == entry.gate_token
        assert gate_pass.mill_name == "Kongos Rice Mill"
        assert gate_pass.vehicle_number == test_vnum
        assert gate_pass.barcode_data == entry.gate_token
        assert gate_pass.barcode_image is not None
        assert gate_pass.barcode_image.startswith("data:image/svg+xml;base64,")
        assert len(gate_pass.instructions) > 0
        print(f"PASS: Gate pass formatted successfully (Base64 barcode length: {len(gate_pass.barcode_image)} chars)")

        # 6b. Test Direct Barcode SVG generation
        svg_bytes = gate_inward_service.get_barcode_svg(db, entry.gate_token)
        assert len(svg_bytes) > 0
        assert b"<svg" in svg_bytes
        print(f"PASS: Direct Barcode SVG generated successfully ({len(svg_bytes)} bytes)")


        # 7. Test List & Search
        entries, total = gate_inward_service.list_inwards(db, search="Ramesh")
        assert total >= 1
        assert any(e.id == entry.id for e in entries)
        print(f"PASS: list_inwards with search returned {total} entries.")

        # 8. Test Update Inward (before weighment)
        update_data = GateInwardUpdate(
            driver_mobile="9988776655",
            expected_bags=520,
            remarks="Corrected bag count per physically counted bags",
        )
        updated = gate_inward_service.update_inward(db, entry.id, update_data, user.id)
        assert updated.driver_mobile == "9988776655"
        assert updated.expected_bags == 520
        assert updated.remarks == "Corrected bag count per physically counted bags"
        print("PASS: update_inward verified.")

        # 9. Test Cancel Inward
        cancelled = gate_inward_service.cancel_inward(
            db, entry.id, reason="Driver rejected quality terms before weighment", user_id=user.id
        )
        assert cancelled.status == "CANCELLED"
        assert cancelled.cancellation_reason == "Driver rejected quality terms before weighment"
        assert cancelled.cancelled_at is not None
        print("PASS: cancel_inward verified.")

        # 10. Test Delete Inward (Soft Delete)
        deleted = gate_inward_service.delete_inward(db, cancelled.id, user.id)
        assert deleted.is_deleted is True
        # Verify get_by_id raises LookupError now
        try:
            gate_inward_service.get_by_id(db, cancelled.id)
            assert False, "Should raise LookupError for soft-deleted entry"
        except LookupError:
            print("PASS: delete_inward soft-delete verified (hidden from queries).")

        # Clean up database test record
        db.delete(deleted)
        db.commit()
        print("PASS: Test cleanup complete.")

        print("\n=======================================================")
        print("ALL STEP 1 (GATE INWARD) BUSINESS LOGIC TESTS PASSED OK!")
        print("=======================================================")

    finally:
        db.close()


if __name__ == "__main__":
    run_tests()
