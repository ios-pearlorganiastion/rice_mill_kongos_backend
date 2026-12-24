import sys
from decimal import Decimal
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.database import Base
from app.auth.models import Role, User
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.gate_guard.schemas import GateInwardCreate, MaterialType, QuantityUnit, SourceType, ProcurementChannel
from app.staff.gate_guard.service import gate_inward_service
from app.staff.weighbridge.models import WeighmentRecord
from app.staff.weighbridge.schemas import GrossWeighmentCreate, TareWeighmentCreate
from app.staff.weighbridge.service import weighment_service

def test_supervisor_workflow():
    # Use in-memory SQLite engine
    engine = create_engine("sqlite:///:memory:")
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    try:
        # Create Supervisor and Operator Roles & Users
        sup_role = Role(name="supervisor", display_name="Supervisor")
        db.add(sup_role)
        db.commit()

        sup_user = User(
            username="test_supervisor",
            email="sup@test.com",
            mobile="9999999999",
            full_name="Vikram Supervisor",
            password_hash="hash",
            role_id=sup_role.id,
            is_active=True,
        )
        db.add(sup_user)
        db.commit()

        # Step 1: Gate Guard creates Inward Entry
        inward_data = GateInwardCreate(
            vehicle_number="UP 32 AB 9999",
            procurement_channel=ProcurementChannel.GOVERNMENT_TENDER,
            mandi_name="Karnal Mandi",
            driver_name="Harish Verma",
            material_type=MaterialType.PADDY,
            source_type=SourceType.FARMER,
            source_name="Kisan Rajesh",
            source_location="Sitapur Mandi",
            expected_quantity=Decimal("200.00"),
            expected_quantity_unit=QuantityUnit.QUINTALS,
            expected_bags=400,
        )
        entry = gate_inward_service.create_inward(db, inward_data, sup_user.id)
        assert entry.id is not None
        print(f"PASS: Gate entry created: Token={entry.gate_token}, Vehicle={entry.vehicle_number}")

        # Step 2: Lookup via vehicle number with spaces
        lookup_vnum_spaces = weighment_service.lookup_for_weighment(db, "UP 32 AB 9999")
        assert lookup_vnum_spaces.gate_token == entry.gate_token
        print("PASS: Lookup by vehicle number with spaces succeeded!")

        # Step 3: Lookup via vehicle number with hyphens
        lookup_vnum_hyphen = weighment_service.lookup_for_weighment(db, "UP-32-AB-9999")
        assert lookup_vnum_hyphen.gate_token == entry.gate_token
        print("PASS: Lookup by vehicle number with hyphens succeeded!")

        # Step 4: Lookup via raw vehicle number
        lookup_vnum_raw = weighment_service.lookup_for_weighment(db, "UP32AB9999")
        assert lookup_vnum_raw.gate_token == entry.gate_token
        print("PASS: Lookup by raw vehicle number succeeded!")

        # Step 5: Lookup via gate_token
        lookup_token = weighment_service.lookup_for_weighment(db, entry.gate_token)
        assert lookup_token.vehicle_number == "UP32AB9999"
        print("PASS: Lookup by gate token succeeded!")

        # Step 6: Record Gross Weighment using vehicle_number ONLY (without gate_token)
        gross_vnum = GrossWeighmentCreate(
            vehicle_number="UP-32-AB-9999",
            gross_weight=Decimal("35000.00"),
            mandi_name="Karnal Mandi",
            remarks="Recorded by supervisor using vehicle number",
        )
        gross_rec = weighment_service.record_gross_weighment(db, gross_vnum, sup_user.id)
        assert gross_rec.gross_weight == Decimal("35000.00")
        assert gross_rec.status == "GROSS_RECORDED"
        db.refresh(entry)
        assert entry.status == "WEIGHMENT_GROSS_DONE"
        print(f"PASS: Gross weighment recorded using vehicle_number! Slip: {gross_rec.gross_slip_number}")

        # Step 7: Print Slip using vehicle number
        slip = weighment_service.get_slip(db, "UP32AB9999")
        assert slip.slip_number == gross_rec.gross_slip_number
        assert slip.supervisor_name == "Vikram Supervisor"
        print(f"PASS: Slip retrieved using vehicle number! Supervisor: {slip.supervisor_name}")

        # Step 8: Record Tare Weighment using vehicle_number ONLY
        tare_vnum = TareWeighmentCreate(
            vehicle_number="UP 32 AB 9999",
            tare_weight=Decimal("15000.00"),
            remarks="Empty vehicle recorded by supervisor",
        )
        tare_rec = weighment_service.record_tare_weighment(db, tare_vnum, sup_user.id)
        assert tare_rec.tare_weight == Decimal("15000.00")
        assert tare_rec.net_weight_kg == Decimal("20000.00")
        assert tare_rec.net_weight_quintals == Decimal("200.00")
        assert tare_rec.net_weight_mt == Decimal("20.000")
        print(f"PASS: Tare weighment recorded using vehicle_number! Net weight: {tare_rec.net_weight_kg} kg")

        # Step 9: Verify Weighbridge role is NOT in SUPERVISOR_OPERATOR_ROLES
        from app.staff.weighbridge.router import SUPERVISOR_OPERATOR_ROLES, OPERATIONAL_ROLES
        assert "supervisor" in SUPERVISOR_OPERATOR_ROLES
        assert "weighbridge" not in SUPERVISOR_OPERATOR_ROLES
        assert "weighbridge" not in OPERATIONAL_ROLES
        print("PASS: Verified 'weighbridge' role is strictly removed from supervisor weighment roles!")

        print("\nALL SUPERVISOR WEIGHMENT & VEHICLE LOOKUP TESTS PASSED!")

    finally:
        db.close()

if __name__ == "__main__":
    test_supervisor_workflow()
