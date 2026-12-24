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
    MaterialType,
    QuantityUnit,
    SourceType,
)
from app.staff.gate_guard.service import gate_inward_service
from app.staff.weighbridge.models import WeighmentRecord
from app.staff.weighbridge.schemas import (
    GrossWeighmentCreate,
    TareWeighmentCreate,
)
from app.staff.weighbridge.service import weighment_service


def run_tests():
    db = SessionLocal()
    try:
        # 1. Fetch active operator user
        user = db.query(User).filter(User.is_active.is_(True)).first()
        if not user:
            print("No active user found in database.")
            return

        role = db.query(Role).filter_by(id=user.role_id).first()
        print(f"Testing as user: {user.username} (Role: {role.name if role else 'None'})")

        # 2. Cleanup leftover test entries if any
        test_vnum = "WBTEST99AA"
        old_entries = db.query(GateInwardEntry).filter(GateInwardEntry.vehicle_number == test_vnum).all()
        for oe in old_entries:
            db.query(WeighmentRecord).filter(WeighmentRecord.inward_id == oe.id).delete()
            db.delete(oe)
        db.commit()

        # 3. Create Gate Inward entry (Step 1)
        # Expected quantity: 150 Quintals (15,000 kg)
        inward_data = GateInwardCreate(
            vehicle_number="wb test 99 aa",
            driver_name="Harish Verma",
            driver_mobile="9876500000",
            transporter_name="Awadh Transport Line",
            material_type=MaterialType.PADDY,
            source_type=SourceType.FARMER,
            source_name="Kisan Rajesh",
            source_location="Sitapur Mandi",
            reference_number="PO-2026-WB01",
            challan_number="CH-WB-881",
            expected_quantity=Decimal("150.00"),
            expected_quantity_unit=QuantityUnit.QUINTALS,  
            expected_bags=300,
            remarks="Arrived for weighment testing",
        )

        gate_entry = gate_inward_service.create_inward(db, inward_data, user.id)
        assert gate_entry.id is not None
        print(f"PASS: Gate entry created. Token: {gate_entry.gate_token}, Vehicle: {gate_entry.vehicle_number}")

        # 4. Test Step 2 Lookup (Operator scans barcode / token)
        lookup = weighment_service.lookup_for_weighment(db, gate_entry.gate_token)
        assert lookup.gate_token == gate_entry.gate_token
        assert lookup.weighment_stage == "READY_FOR_GROSS"
        assert lookup.expected_weight_kg == Decimal("15000.00")  # 150 Quintals * 100 = 15,000 kg
        assert lookup.existing_gross_weight is None
        print(f"PASS: Lookup by barcode/token successful (Stage: {lookup.weighment_stage}, Expected: {lookup.expected_weight_kg} kg)")

        # 5. Test Pending Gross Queue
        gross_queue = weighment_service.get_pending_gross_queue(db)
        assert any(item.gate_token == gate_entry.gate_token for item in gross_queue)
        print(f"PASS: Vehicle appears in Pending Gross Queue (Total waiting: {len(gross_queue)})")

        # 6. Test Record Gross Weighment (Loaded vehicle = 25,000 kg)
        gross_input = GrossWeighmentCreate(
            gate_token=gate_entry.gate_token,
            gross_weight=Decimal("25000.00"),
            is_manual_override=False,
            remarks="Loaded paddy truck on scale 1",
        )
        gross_rec = weighment_service.record_gross_weighment(db, gross_input, user.id)
        assert gross_rec.id is not None
        assert gross_rec.gross_weight == Decimal("25000.00")
        assert gross_rec.gross_slip_number.startswith("WB-GR-")
        assert gross_rec.status == "GROSS_RECORDED"
        db.refresh(gate_entry)
        assert gate_entry.status == "WEIGHMENT_GROSS_DONE"
        print(f"PASS: Gross weighment recorded! Slip: {gross_rec.gross_slip_number}, Inward Status: {gate_entry.status}")

        # 7. Test Duplicate Gross Block
        try:
            weighment_service.record_gross_weighment(db, gross_input, user.id)
            assert False, "Should have blocked duplicate gross weighment"
        except ValueError as e:
            print(f"PASS: Duplicate gross blocked correctly -> {e}")

        # 8. Test Step 2 Lookup for Tare stage
        lookup_tare = weighment_service.lookup_for_weighment(db, gate_entry.gate_token)
        assert lookup_tare.weighment_stage == "READY_FOR_TARE"
        assert lookup_tare.existing_gross_weight == Decimal("25000.00")
        print(f"PASS: Second scan shows Stage: {lookup_tare.weighment_stage}")

        # 9. Test Pending Tare Queue
        tare_queue = weighment_service.get_pending_tare_queue(db)
        assert any(item.gate_token == gate_entry.gate_token for item in tare_queue)
        print(f"PASS: Vehicle appears in Pending Tare Queue (Total waiting: {len(tare_queue)})")

        # 10. Test Tare Validation (Tare >= Gross must fail)
        invalid_tare = TareWeighmentCreate(
            gate_token=gate_entry.gate_token,
            tare_weight=Decimal("26000.00"),  # More than gross!
            remarks="Invalid test",
        )
        try:
            weighment_service.record_tare_weighment(db, invalid_tare, user.id)
            assert False, "Should have blocked Tare >= Gross"
        except ValueError as e:
            print(f"PASS: Invalid Tare >= Gross blocked correctly -> {e}")

        # 11. Test Record Tare Weighment (Empty vehicle = 10,000 kg)
        # Net will be 25,000 - 10,000 = 15,000 kg (150 Quintals)
        valid_tare = TareWeighmentCreate(
            gate_token=gate_entry.gate_token,
            tare_weight=Decimal("10000.00"),
            is_manual_override=False,
            remarks="Empty vehicle after unloading at Godown A",
        )
        tare_rec = weighment_service.record_tare_weighment(db, valid_tare, user.id)
        assert tare_rec.tare_weight == Decimal("10000.00")
        assert tare_rec.tare_slip_number.startswith("WB-TR-")
        assert tare_rec.net_weight_kg == Decimal("15000.00")
        assert tare_rec.net_weight_quintals == Decimal("150.00")
        assert tare_rec.net_weight_mt == Decimal("15.000")
        assert tare_rec.has_discrepancy is False  # Perfect match with 150 Qtl
        assert tare_rec.discrepancy_status == "NONE"
        db.refresh(gate_entry)
        assert gate_entry.status == "WEIGHMENT_TARE_DONE"
        print(f"PASS: Tare weighment recorded! Net Weight: {tare_rec.net_weight_kg} kg ({tare_rec.net_weight_quintals} Quintals, {tare_rec.net_weight_mt} MT)")

        # 12. Test Printable Weighbridge Slip
        slip = weighment_service.get_slip(db, gate_entry.gate_token)
        assert slip.mill_name == "Kongos Rice Mill"
        assert slip.slip_title == "Weighbridge Final Weighment Certificate"
        assert slip.gross_weight_kg == Decimal("25000.00")
        assert slip.tare_weight_kg == Decimal("10000.00")
        assert slip.net_weight_kg == Decimal("15000.00")
        assert slip.barcode_data == gate_entry.gate_token
        assert slip.barcode_image is not None
        assert slip.barcode_image.startswith("data:image/svg+xml;base64,")
        print(f"PASS: Printable Weighbridge Certificate formatted with Barcode (Slip: {slip.slip_number})")

        # 13. Test Discrepancy Flagging Scenario
        # Let's test a second vehicle with discrepancy (>1% difference)
        test_vnum2 = "WBTEST99BB"
        inward_data2 = GateInwardCreate(
            vehicle_number=test_vnum2,
            driver_name="Sanjay Singh",
            driver_mobile="9876511111",
            transporter_name="Awadh Transport Line",
            material_type=MaterialType.PADDY,
            source_type=SourceType.SUPPLIER,
            source_name="Kisan Supplier Corp",
            source_location="Lakhimpur",
            expected_quantity=Decimal("200.00"),  # Declared 200 Quintals (20,000 kg)
            expected_quantity_unit=QuantityUnit.QUINTALS,
        )
        gate_entry2 = gate_inward_service.create_inward(db, inward_data2, user.id)

        # Gross: 30,000 kg
        weighment_service.record_gross_weighment(
            db,
            GrossWeighmentCreate(gate_token=gate_entry2.gate_token, gross_weight=Decimal("30000.00")),
            user.id,
        )
        # Tare: 12,000 kg -> Net: 18,000 kg (180 Quintals)
        # Difference = 18,000 - 20,000 = -2,000 kg (-10.00% shortage!)
        tare_rec2 = weighment_service.record_tare_weighment(
            db,
            TareWeighmentCreate(gate_token=gate_entry2.gate_token, tare_weight=Decimal("12000.00")),
            user.id,
        )
        assert tare_rec2.net_weight_kg == Decimal("18000.00")
        assert tare_rec2.has_discrepancy is True
        assert tare_rec2.discrepancy_status == "FLAGGED"
        assert tare_rec2.discrepancy_percentage == Decimal("-10.00")
        assert tare_rec2.weight_difference_kg == Decimal("-2000.00")
        print(f"PASS: Discrepancy auto-flagged correctly! Shortage: {tare_rec2.weight_difference_kg} kg ({tare_rec2.discrepancy_percentage}%)")

        # 14. Test Admin Discrepancy Review
        reviewed = weighment_service.review_discrepancy(
            db,
            record_id=tare_rec2.id,
            action="APPROVE",
            notes="Shortage verified with supplier challan deduction agreed",
            user_id=user.id,
        )
        assert reviewed.discrepancy_status == "APPROVED_BY_ADMIN"
        assert reviewed.discrepancy_review_notes == "Shortage verified with supplier challan deduction agreed"
        print("PASS: Admin discrepancy review (Approve) verified.")

        # 15. Test List & Search
        records, total = weighment_service.list_records(db, search=test_vnum)
        assert total >= 1
        print(f"PASS: list_records returned {total} records.")

        # 16. Cleanup test records
        db.delete(gross_rec)
        db.delete(tare_rec2)
        db.delete(gate_entry)
        db.delete(gate_entry2)
        db.commit()
        print("PASS: Test cleanup complete.")

        print("\n=======================================================")
        print("ALL STEP 2 (WEIGHMENT) BUSINESS LOGIC TESTS PASSED OK!")
        print("=======================================================")

    finally:
        db.close()


if __name__ == "__main__":
    run_tests()
