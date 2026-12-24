import sys
import os
from decimal import Decimal
from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import Base
from app.auth.models import User, Role
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.weighbridge.models import WeighmentRecord
from app.staff.weighbridge.schemas import (
    SupervisorMandiUpdate,
    TareWeighmentCreate,
    WeighbridgeInwardRegisterCreate,
    WeighbridgeInwardUpdate,
)
from app.staff.gate_guard.schemas import GateGuardVehicleEntryCreate
from app.staff.weighbridge.service import weighment_service
from app.staff.gate_guard.service import gate_inward_service
from app.staff.inward_workflow_router import (
    weighbridge_register_inward,
    gate_guard_complete_entry,
    supervisor_update_mandi,
    weighbridge_list_inward,
    weighbridge_get_inward_truck,
    weighbridge_update_inward_truck,
    weighbridge_delete_inward_truck,
)
from fastapi import HTTPException

def run_tests():
    print("=== STARTING REVISED TRUCK INWARD WORKFLOW INTEGRATION TESTS ===")
    
    # 1. Setup in-memory SQLite database
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSessionLocal()
    
    try:
        # Create roles and test users
        wb_role = Role(name="weighbridge", display_name="Weighbridge Operator")
        gg_role = Role(name="gate_guard", display_name="Gate Guard")
        sp_role = Role(name="supervisor", display_name="Supervisor")
        db.add_all([wb_role, gg_role, sp_role])
        db.commit()

        wb_user = User(
            full_name="Ramesh Weighbridge",
            username="ramesh_wb",
            mobile="9876543210",
            email="wb@example.com",
            password_hash="hash",
            is_active=True,
            role_id=wb_role.id
        )
        gg_user = User(
            full_name="Bahadur Guard",
            username="bahadur_gg",
            mobile="9876543211",
            email="gg@example.com",
            password_hash="hash",
            is_active=True,
            role_id=gg_role.id
        )
        sp_user = User(
            full_name="Suresh Supervisor",
            username="suresh_sp",
            mobile="9876543220",
            email="sp@example.com",
            password_hash="hash",
            is_active=True,
            role_id=sp_role.id
        )
        db.add_all([wb_user, gg_user, sp_user])
        db.commit()
        db.refresh(wb_user)
        db.refresh(gg_user)
        db.refresh(sp_user)

        print("[OK] Test database and user roles initialized.")

        # =========================================================================
        # TEST STEP 1: Weighbridge Operator - Initial Registration & Gross Weighment
        # =========================================================================
        print("\n--- Testing Step 1: Weighbridge Operator Registration ---")
        reg_data = WeighbridgeInwardRegisterCreate(
            vehicle_number="UP 32 AB 1234",
            driver_name="Rajesh Kumar",
            material_type="Basmati 1121 Paddy",  # Open string
            expected_quantity_unit="Metric Tons", # Open string
            arrival_date_time=datetime.now(timezone.utc),
            transporter_name="Jai Hind Logistics",
            procurement_channel="Government",
            gross_weight=Decimal("35450.00"),
            remarks="Loaded with paddy, clean tarp cover",
            challan_number="GOV-CH-887711",
        )

        reg_out = weighment_service.register_inward_truck(db, reg_data, wb_user.id)
        assert reg_out.gate_token.startswith("GIN-"), f"Invalid token format: {reg_out.gate_token}"
        assert reg_out.vehicle_number == "UP32AB1234", f"Vehicle number formatting error: {reg_out.vehicle_number}"
        assert reg_out.status == "WEIGHBRIDGE_REGISTERED", f"Unexpected status: {reg_out.status}"
        assert reg_out.gross_weight_kg == Decimal("35450.00"), "Gross weight mismatch"
        assert reg_out.gross_slip_number.startswith("WB-GR-"), f"Gross slip error: {reg_out.gross_slip_number}"
        assert reg_out.material_type == "Basmati 1121 Paddy"
        assert reg_out.challan_number == "GOV-CH-887711"
        print(f"[PASSED] Step 1: Registered truck '{reg_out.vehicle_number}' -> Token: '{reg_out.gate_token}', Slip: '{reg_out.gross_slip_number}', Status: '{reg_out.status}'")

        # Test duplicate active registration prevention
        try:
            weighment_service.register_inward_truck(db, reg_data, wb_user.id)
            assert False, "Duplicate active vehicle was NOT blocked!"
        except ValueError as dup_err:
            print(f"[PASSED] Duplicate registration correctly blocked: {dup_err}")

        # =========================================================================
        # TEST STEP 2: Gate Guard - Vehicle Verification and Entry Completion
        # =========================================================================
        print("\n--- Testing Step 2: Gate Guard Verification & Entry ---")
        
        # Test 2a: Unregistered vehicle rejection
        unreg_entry = GateGuardVehicleEntryCreate(vehicle_number="DL 01 AB 9999")
        try:
            gate_inward_service.verify_and_complete_gate_entry(db, unreg_entry, gg_user.id)
            assert False, "Unregistered vehicle was NOT rejected!"
        except LookupError as lookup_err:
            print(f"[PASSED] Unregistered vehicle correctly rejected: {lookup_err}")

        # Test 2b: Registered vehicle entry verification
        guard_entry = GateGuardVehicleEntryCreate(
            vehicle_number="UP-32-AB-1234", # Hyphenated variation test
            remarks="Physical check ok, seals intact"
        )
        guard_out = gate_inward_service.verify_and_complete_gate_entry(db, guard_entry, gg_user.id)
        assert guard_out.status == "GATE_ENTRY_COMPLETED", f"Status should be GATE_ENTRY_COMPLETED, got: {guard_out.status}"
        assert guard_out.gate_entry_date_time is not None, "Gate entry date time not set"
        assert guard_out.gross_weight_kg == Decimal("35450.00"), "Linked gross weight missing"
        assert guard_out.gate_verified_by_name == "Bahadur Guard", f"Guard name mismatch: {guard_out.gate_verified_by_name}"
        print(f"[PASSED] Step 2: Gate Guard verified vehicle -> Status: '{guard_out.status}', Guard: '{guard_out.gate_verified_by_name}'")

        # Test 2c: Repeat gate entry attempt prevention
        try:
            gate_inward_service.verify_and_complete_gate_entry(db, guard_entry, gg_user.id)
            assert False, "Repeat gate entry was NOT blocked!"
        except ValueError as repeat_err:
            print(f"[PASSED] Repeat gate entry correctly blocked: {repeat_err}")

        # =========================================================================
        # TEST STEP 3: Supervisor - Mandi Name Update
        # =========================================================================
        print("\n--- Testing Step 3: Supervisor Mandi Details Entry ---")
        mandi_update = SupervisorMandiUpdate(
            mandi_name="Karnal Grain Mandi Yard No. 4",
            remarks="Procured under MSP Lot 24A"
        )
        supervisor_out = weighment_service.update_mandi_name(db, reg_out.gate_token, mandi_update, sp_user.id)
        assert supervisor_out.status == "SUPERVISOR_UPDATED", f"Status should be SUPERVISOR_UPDATED, got: {supervisor_out.status}"
        assert supervisor_out.mandi_name == "Karnal Grain Mandi Yard No. 4"
        assert supervisor_out.mandi_updated_at is not None
        print(f"[PASSED] Step 3: Supervisor updated Mandi -> Mandi: '{supervisor_out.mandi_name}', Status: '{supervisor_out.status}'")

        # =========================================================================
        # DOWNSTREAM CHECK: Tare Weighment after Unloading
        # =========================================================================
        print("\n--- Testing Downstream: Empty Truck Tare Weighment ---")
        tare_data = TareWeighmentCreate(
            gate_token=reg_out.gate_token,
            tare_weight=Decimal("10450.00"),
            tare_remarks="Unloaded completely at Silo 2",
        )
        tare_rec = weighment_service.record_tare_weighment(db, tare_data, wb_user.id)
        assert tare_rec.tare_weight == Decimal("10450.00")
        assert tare_rec.net_weight_kg == Decimal("25000.00"), f"Expected 25000 kg, got: {tare_rec.net_weight_kg}"
        assert tare_rec.net_weight_quintals == Decimal("250.00"), f"Expected 250 qtl, got: {tare_rec.net_weight_quintals}"
        assert tare_rec.net_weight_mt == Decimal("25.00"), f"Expected 25 MT, got: {tare_rec.net_weight_mt}"
        print(f"[PASSED] Tare weighment recorded: Tare={tare_rec.tare_weight} kg, Net={tare_rec.net_weight_kg} kg ({tare_rec.net_weight_mt} MT)")

        # Verify database record integrity: still exactly 1 GateInwardEntry and 1 WeighmentRecord
        entry_in_db = db.query(GateInwardEntry).filter(GateInwardEntry.gate_token == reg_out.gate_token).one()
        assert entry_in_db.status == "WEIGHMENT_TARE_DONE"
        assert entry_in_db.mandi_name == "Karnal Grain Mandi Yard No. 4"
        assert entry_in_db.mandi_updated_by == sp_user.id
        assert entry_in_db.gate_verified_by == gg_user.id
        weigh_count = db.query(WeighmentRecord).filter(WeighmentRecord.inward_id == entry_in_db.id).count()
        assert weigh_count == 1, f"Expected exactly 1 WeighmentRecord, got {weigh_count}"
        print("[PASSED] Database record integrity verified (Single record updated across all 3 stages).")

        # =========================================================================
        # TEST STEP 4: Private Procurement Flow & Listing
        # =========================================================================
        print("\n--- Testing Private Procurement Details & Listing ---")
        priv_data = WeighbridgeInwardRegisterCreate(
            vehicle_number="HR 26 BC 5678",
            driver_name="Sanjay Yadav",
            material_type="Sugandha Paddy",
            expected_quantity_unit="Bags",
            procurement_channel="Private",
            gross_weight=Decimal("28900.00"),
            private_procurement_details="Direct mill purchase from farmer Shri Balwant Singh, Rate Rs 2350/qtl",
        )
        priv_out = weighment_service.register_inward_truck(db, priv_data, wb_user.id)
        assert priv_out.private_procurement_details == "Direct mill purchase from farmer Shri Balwant Singh, Rate Rs 2350/qtl"
        assert priv_out.challan_number is None
        print(f"[PASSED] Private procurement entry registered -> Token: '{priv_out.gate_token}', Details: '{priv_out.private_procurement_details}'")

        # List test
        entries, count = weighment_service.list_inward_trucks(db, limit=10)
        assert count == 2, f"Expected 2 entries, found {count}"
        print(f"[PASSED] Inward listing returned {count} entries successfully.")

        # Lookup test
        lookup_res = weighment_service.find_inward_entry(db, priv_out.gate_token)
        assert lookup_res.vehicle_number == "HR26BC5678"
        print(f"[PASSED] Inward lookup by token succeeded for '{lookup_res.gate_token}'.")

        # =========================================================================
        # TEST STEP 5: Router Functions Direct Invocation Tests
        # =========================================================================
        print("\n--- Testing Inward Workflow Router Handlers Directly ---")
        router_reg_data = WeighbridgeInwardRegisterCreate(
            vehicle_number="UK 07 CD 3456",
            driver_name="Harish Rawat",
            material_type="Govt Paddy Grade A",
            expected_quantity_unit="Quintals",
            procurement_channel="Government",
            gross_weight=Decimal("38200.00"),
            challan_number="UK-CH-112233",
            remarks="Direct router test",
        )
        r_step1 = weighbridge_register_inward(router_reg_data, db, wb_user)
        assert r_step1.status == "WEIGHBRIDGE_REGISTERED"
        assert r_step1.gate_token.startswith("GIN-")
        print(f"[PASSED] weighbridge_register_inward -> {r_step1.gate_token}")

        # Test Edit while status == WEIGHBRIDGE_REGISTERED
        edited = weighbridge_update_inward_truck(
            r_step1.gate_token,
            WeighbridgeInwardUpdate(
                vehicle_number="UK 07 CD 9999",
                driver_name="Harish Singh Rawat",
                gross_weight=Decimal("39500.00"),
                remarks="Edited weight before gate check",
            ),
            db,
            wb_user,
        )
        assert edited["vehicle_number"] == "UK07CD9999"
        assert edited["driver_name"] == "Harish Singh Rawat"
        assert edited["gross_weight_kg"] == Decimal("39500.00")
        assert edited["slip"]["vehicle_number"] == "UK07CD9999"
        assert edited["slip"]["gross_weight_kg"] == Decimal("39500.00")
        assert edited["status"] == "WEIGHBRIDGE_REGISTERED"
        print(f"[PASSED] weighbridge_update_inward_truck while WEIGHBRIDGE_REGISTERED -> {edited['vehicle_number']}, {edited['gross_weight_kg']} kg")

        # Duplicate active vehicle rejection on edit
        try:
            weighbridge_update_inward_truck(
                r_step1.gate_token,
                WeighbridgeInwardUpdate(vehicle_number="HR26BC5678"),
                db,
                wb_user,
            )
            assert False, "Duplicate active vehicle edit should fail"
        except HTTPException as exc:
            assert exc.status_code == 400
            print(f"[PASSED] Edit blocked duplicate active vehicle: {exc.detail}")

        # Change vehicle back for downstream gate test
        weighbridge_update_inward_truck(
            r_step1.gate_token,
            WeighbridgeInwardUpdate(vehicle_number="UK07CD3456"),
            db,
            wb_user,
        )

        r_step2 = gate_guard_complete_entry(
            GateGuardVehicleEntryCreate(vehicle_number="UK07CD3456"),
            db,
            gg_user,
        )
        assert r_step2.status == "GATE_ENTRY_COMPLETED"
        assert r_step2.gate_verified_by_name == "Bahadur Guard"
        print(f"[PASSED] gate_guard_complete_entry -> {r_step2.status}")

        # Test Edit BLOCKED after status changes from WEIGHBRIDGE_REGISTERED
        try:
            weighbridge_update_inward_truck(
                r_step1.gate_token,
                WeighbridgeInwardUpdate(driver_name="Unauthorized Late Edit"),
                db,
                wb_user,
            )
            assert False, "Edit should be blocked once status is GATE_ENTRY_COMPLETED!"
        except HTTPException as exc:
            assert exc.status_code == 400
            assert "WEIGHBRIDGE_REGISTERED" in exc.detail
            print(f"[PASSED] Edit correctly blocked when status={r_step2.status}: {exc.detail}")

        r_step3 = supervisor_update_mandi(
            r_step1.gate_token,
            SupervisorMandiUpdate(mandi_name="Kashipur Mandi"),
            db,
            sp_user,
        )
        assert r_step3.status == "SUPERVISOR_UPDATED"
        assert r_step3.mandi_name == "Kashipur Mandi"
        print(f"[PASSED] supervisor_update_mandi -> {r_step3.mandi_name}")

        list_res = weighbridge_list_inward(db=db, current_user=wb_user)
        assert list_res["total"] == 3
        first_item = list_res["items"][0]
        assert first_item["barcode_data"] == first_item["gate_token"]
        assert first_item["barcode_image"].startswith("data:image/svg+xml;base64,")
        assert first_item["slip"]["slip_number"] == first_item["gross_slip_number"]
        assert first_item["slip"]["barcode_image"] == first_item["barcode_image"]
        assert first_item["slip"]["gross_operator_name"] == "Ramesh Weighbridge"
        print(f"[PASSED] weighbridge_list_inward -> Total: {list_res['total']}, Slip & Barcode present")

        get_res = weighbridge_get_inward_truck(token=r_step1.gate_token, db=db, current_user=wb_user)
        assert get_res["vehicle_number"] == "UK07CD3456"
        assert get_res["status"] == "SUPERVISOR_UPDATED"
        assert get_res["slip"]["slip_title"] == "Weighbridge Gross Weighment Slip"
        assert get_res["mandi_updated_at"] is not None
        print(f"[PASSED] weighbridge_get_inward_truck -> {get_res['vehicle_number']} with printable slip")

        # Test Delete BLOCKED when status is NOT WEIGHBRIDGE_REGISTERED
        try:
            weighbridge_delete_inward_truck(r_step1.gate_token, db=db, current_user=wb_user)
            assert False, "Delete should be blocked when status is SUPERVISOR_UPDATED!"
        except HTTPException as exc:
            assert exc.status_code == 400
            assert "WEIGHBRIDGE_REGISTERED" in exc.detail
            print(f"[PASSED] Delete correctly blocked when status=SUPERVISOR_UPDATED: {exc.detail}")

        # Test Delete ALLOWED when status == WEIGHBRIDGE_REGISTERED (priv_out)
        del_res = weighbridge_delete_inward_truck(priv_out.gate_token, db=db, current_user=wb_user)
        assert del_res["status"] == "success"
        assert del_res["gate_token"] == priv_out.gate_token

        # Verify soft-deleted from both tables and removed from list
        list_after_del = weighbridge_list_inward(db=db, current_user=wb_user)
        assert list_after_del["total"] == 2, f"Expected 2 after delete, got {list_after_del['total']}"
        deleted_rec = db.query(WeighmentRecord).filter(WeighmentRecord.gate_token == priv_out.gate_token).one()
        assert deleted_rec.is_deleted is True

        # Verify same vehicle can be re-registered cleanly after delete
        re_reg = weighbridge_register_inward(priv_data, db, wb_user)
        assert re_reg.vehicle_number == "HR26BC5678"
        assert re_reg.status == "WEIGHBRIDGE_REGISTERED"
        print(f"[PASSED] Delete succeeded for WEIGHBRIDGE_REGISTERED and allowed clean re-registration -> {re_reg.gate_token}")

        print("\n=== ALL TESTS PASSED SUCCESSFULLY! ===")

    finally:
        db.close()

if __name__ == "__main__":
    run_tests()
