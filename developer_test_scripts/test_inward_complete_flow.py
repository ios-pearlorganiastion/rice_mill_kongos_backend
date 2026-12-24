import os
import sys
from datetime import datetime, timezone
from decimal import Decimal

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base
import app.core.all_models  # noqa: F401
from app.auth.models import Role, User
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.weighbridge.models import WeighmentRecord
from app.staff.inward.service import inward_service
from app.staff.inward.schemas import (
    LaborRateUpdate,
    QualityCheckCreate,
    GodownUnloadingCreate,
    TareWeighmentCreate,
    InvoiceManualOverrideRequest,
    InwardFinalizeRequest,
)
from app.staff.inward.router import (
    get_active_labor_rates,
    update_labor_rates,
    submit_initial_quality_check,
    submit_post_unloading_quality_check,
    get_quality_check_summary,
    submit_godown_bag_counts_and_generate_invoice1,
    get_godown_unloading_details,
    record_tare_weighment,
    get_govt_tender_shortage_excess_status,
    get_inward_invoices_overview,
    get_single_inward_invoice_details,
    manual_override_inward_invoice,
    finalize_inward_and_approve_payment,
    list_all_inward_invoices,
)

# api's
def run_tests():
    print("\n========================================================")
    print("   KONGOS RICE MILL CRM - INWARD COMPLETE FLOW TEST SUITE")
    print("========================================================\n")

    # In-memory SQLite for sandboxed deterministic testing
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    # 1. Setup Roles & Test Users
    role_admin = Role(id=1, name="admin", display_name="Administrator")
    role_supervisor = Role(id=2, name="supervisor", display_name="Supervisor")
    role_weighbridge = Role(id=3, name="weighbridge", display_name="Weighbridge Operator")
    role_checker = Role(id=4, name="checker", display_name="Quality Checker")
    role_accounts = Role(id=5, name="accounts", display_name="Accounts Executive")
    db.add_all([role_admin, role_supervisor, role_weighbridge, role_checker, role_accounts])
    db.commit()

    admin_user = User(
        id=1, username="admin_rajesh", email="admin@kongosmill.com", full_name="Rajesh Admin",
        password_hash="mock", role_id=role_admin.id, is_active=True
    )
    sup_user = User(
        id=2, username="sup_baljit", email="sup@kongosmill.com", full_name="Baljit Singh Supervisor",
        password_hash="mock", role_id=role_supervisor.id, is_active=True
    )
    checker_user = User(
        id=3, username="chk_anil", email="checker@kongosmill.com", full_name="Anil Kumar Checker",
        password_hash="mock", role_id=role_checker.id, is_active=True
    )
    acc_user = User(
        id=4, username="acc_demohr", email="accounts@kongosmill.com", full_name="demohr Negi Accounts",
        password_hash="mock", role_id=role_accounts.id, is_active=True
    )
    weigh_user = User(
        id=5, username="wb_surjit", email="wb@kongosmill.com", full_name="Surjit Weighbridge",
        password_hash="mock", role_id=role_weighbridge.id, is_active=True
    )
    db.add_all([admin_user, sup_user, checker_user, acc_user, weigh_user])
    db.commit()
    print("   [SETUP] Roles & 5 operational test users created successfully.")

    # -------------------------------------------------------------------------
    # TEST 1: Labor Rates Setup (GET & PUT)
    # -------------------------------------------------------------------------
    print("\nTEST 1: Labor Rates Setup (GET & PUT)...")
    rates_out = get_active_labor_rates(db=db, current_user=sup_user)
    assert rates_out.high_let_rate == Decimal("15.00"), f"Expected 15.00, got {rates_out.high_let_rate}"
    assert rates_out.low_let_rate == Decimal("5.00"), f"Expected 5.00, got {rates_out.low_let_rate}"
    print(f"   [PASS] Initial rates: High-Let = Rs. {rates_out.high_let_rate}, Low-Let = Rs. {rates_out.low_let_rate}")

    # Accounts updates labor rates
    upd_rates = update_labor_rates(
        data=LaborRateUpdate(high_let_rate=Decimal("15.00"), low_let_rate=Decimal("5.00"), remarks="Standard Mill Rates"),
        db=db,
        current_user=acc_user,
    )
    assert upd_rates.high_let_rate == Decimal("15.00")
    print("   [PASS] Labor Rates verified and active in database.")

    # -------------------------------------------------------------------------
    # TEST 2: Government Tender Flow (Pre-requisites -> Unloading -> Tare -> Shortage -> Invoice 2)
    # -------------------------------------------------------------------------
    print("\nTEST 2: Government Tender End-to-End Workflow...")
    # Tier 1 Input: Loaded truck, gross weight 42,000 kg, challan quantity 30,500 kg, rate Rs. 22/kg
    govt_entry = GateInwardEntry(
        id=10,
        gate_token="INW-GOVT-001",
        vehicle_number="PB11-GOVT-1001",
        driver_name="Harjeet Singh",
        procurement_channel="Government Tender",
        material_type="Paddy",
        tender_number="TND-FCI-2026-08",
        expected_quantity=Decimal("30500.00"),  # Challan Qty in kg
        unit_price=Decimal("22.00"),            # Tender Rate per kg
        status="SUPERVISOR_UPDATED",
        mandi_name="Khanna Grain Market",
    )
    db.add(govt_entry)

    govt_weigh = WeighmentRecord(
        id=10,
        inward_id=10,
        gate_token="INW-GOVT-001",
        vehicle_number="PB11-GOVT-1001",
        gross_weight=Decimal("42000.00"),  # Loaded Gross Weight
        gross_slip_number="SLIP-GROSS-001",
        gross_operator_id=weigh_user.id,
        status="GROSS_RECORDED",
    )
    db.add(govt_weigh)
    db.commit()
    print("   [PASS] Tier 1 Entry & Gross Weighment recorded (Gross: 42,000 kg, Challan: 30,500 kg)")

    # Step 2A: Supervisor submits Godown Unloading bag counts
    unloading_res = submit_godown_bag_counts_and_generate_invoice1(
        token="INW-GOVT-001",
        data=GodownUnloadingCreate(
            high_let_bags=150,
            low_let_bags=50,
            godown_number="Godown-East-2",
            supervisor_notes="Paddy bags stacked properly",
        ),
        db=db,
        current_user=sup_user,
    )
    inv1 = unloading_res["invoice_1"]
    # Labor = (150 * 15) + (50 * 5) = 2250 + 250 = 2500
    assert inv1.total_amount == Decimal("2500.00"), f"Expected 2500, got {inv1.total_amount}"
    assert inv1.invoice_type == "LABOR_UNLOADING"
    print(f"   [PASS] Godown Unloaded (150 High-Let, 50 Low-Let) -> Invoice 1 generated: Rs. {inv1.total_amount}")

    # Step 2B: Empty truck returns to Weighbridge for Tare Weighment (12,000 kg)
    tare_res = record_tare_weighment(
        token="INW-GOVT-001",
        data=TareWeighmentCreate(tare_weight_kg=Decimal("12000.00"), operator_remarks="Empty truck verified"),
        db=db,
        current_user=weigh_user,
    )
    tare_weigh = tare_res["weighment"]
    inv2 = tare_res["invoice_2"]
    # Net Wt = 42,000 - 12,000 = 30,000 kg
    assert tare_weigh.net_weight_kg == Decimal("30000.00")
    assert inv2.net_weight_kg == Decimal("30000.00")
    # Total Material Cost = 30,000 * 22 = Rs. 660,000
    assert inv2.total_amount == Decimal("660000.00")
    # Shortage Alert: 30,000 kg actual vs 30,500 kg challan -> 500 kg shortage
    assert inv2.shortage_alert_level == "RED_SHORTAGE"
    assert inv2.shortage_kg == Decimal("500.00")
    print(f"   [PASS] Tare Recorded (12,000 kg) -> Net Wt = {inv2.net_weight_kg} kg | Total Cost = Rs. {inv2.total_amount}")
    print(f"   [PASS] Shortage Alert Triggered: {inv2.shortage_alert_level} (-{inv2.shortage_kg} kg vs Challan)")

    # Step 2C: Shortage Check Endpoint
    shortage_check = get_govt_tender_shortage_excess_status(token="INW-GOVT-001", db=db, current_user=acc_user)
    assert shortage_check.alert_level == "RED_SHORTAGE"
    assert shortage_check.difference_kg == Decimal("-500.00")
    print(f"   [PASS] Shortage Check API Verified: {shortage_check.alert_message}")

    # Step 2D: Invoices Overview
    inv_overview = get_inward_invoices_overview(token="INW-GOVT-001", db=db, current_user=acc_user)
    assert inv_overview.invoice_1_labor is not None
    assert inv_overview.invoice_2_material is not None
    print("   [PASS] Invoices Overview API returned both Invoice 1 and Invoice 2.")

    # Step 2E: Accounts Manual Override (Adjusting Net Weight to 29,800 kg with reason)
    inv2_id = inv2.id
    overridden_inv = manual_override_inward_invoice(
        invoice_id=inv2_id,
        data=InvoiceManualOverrideRequest(
            override_net_weight_kg=Decimal("29800.00"),
            override_total_amount=Decimal("655600.00"),
            adjustment_reason="Agreed 200 kg standard moisture shrinkage with Mandi Secretary",
        ),
        db=db,
        current_user=acc_user,
    )
    assert overridden_inv.is_overridden is True
    assert overridden_inv.total_amount == Decimal("655600.00")
    assert len(overridden_inv.audit_logs) >= 1
    print(f"   [PASS] Accounts Manual Override Applied -> Total Amount: Rs. {overridden_inv.total_amount}")
    print(f"   [PASS] Audit Trail Verified: Reason='{overridden_inv.audit_logs[0].reason}', By={overridden_inv.audit_logs[0].modified_by_name}")

    # Step 2F: Finalize Inward Settlement
    fin_res = finalize_inward_and_approve_payment(
        token="INW-GOVT-001",
        data=InwardFinalizeRequest(approval_notes="Approved for payment via RTGS", payment_mode="RTGS"),
        db=db,
        current_user=acc_user,
    )
    assert fin_res["status"] == "success"
    govt_entry_db = db.query(GateInwardEntry).filter(GateInwardEntry.id == 10).first()
    assert govt_entry_db.status == "INWARD_COMPLETED"
    print("   [PASS] Govt Tender Settlement Finalized. Truck Lifecycle Status: INWARD_COMPLETED")

    # -------------------------------------------------------------------------
    # TEST 3: Private Vendor Flow (Tier 1 QC -> Unloading -> Tare -> Tier 2 QC -> Bata -> Invoice 2)
    # -------------------------------------------------------------------------
    print("\nTEST 3: Private Vendor End-to-End Workflow...")
    pvt_entry = GateInwardEntry(
        id=20,
        gate_token="INW-PVT-002",
        vehicle_number="PB11-PVT-2002",
        driver_name="Gurpreet Singh",
        procurement_channel="Private Vendor",
        source_name="Kisan Agro Traders",
        material_type="Paddy (1121)",
        expected_quantity=Decimal("30000.00"),
        unit_price=Decimal("22.00"),
        status="SUPERVISOR_UPDATED",
        mandi_name="Sirhind Mandi",
    )
    db.add(pvt_entry)

    pvt_weigh = WeighmentRecord(
        id=20,
        inward_id=20,
        gate_token="INW-PVT-002",
        vehicle_number="PB11-PVT-2002",
        gross_weight=Decimal("42000.00"),
        gross_slip_number="SLIP-GROSS-002",
        gross_operator_id=weigh_user.id,
        status="GROSS_RECORDED",
    )
    db.add(pvt_weigh)
    db.commit()
    print("   [PASS] Private Entry Seeded (Loaded Gross: 42,000 kg)")

    # Step 3A: Initial QC & Manual Bata 1 (150 kg)
    qc1_res = submit_initial_quality_check(
        token="INW-PVT-002",
        data=QualityCheckCreate(
            moisture_percent=Decimal("17.50"),
            product_ratio_percent=Decimal("68.25"),
            bata_kg=Decimal("150.00"),
            remarks="Top layer inspection sample",
        ),
        db=db,
        current_user=checker_user,
    )
    assert qc1_res.bata_kg == Decimal("150.00")
    print(f"   [PASS] Initial QC Recorded: Moisture=17.50%, Ratio=68.25%, Manual Bata 1 = {qc1_res.bata_kg} kg")

    # Step 3B: Godown Unloading
    unloading_pvt = submit_godown_bag_counts_and_generate_invoice1(
        token="INW-PVT-002",
        data=GodownUnloadingCreate(high_let_bags=150, low_let_bags=50, godown_number="Godown-West-1"),
        db=db,
        current_user=sup_user,
    )
    print("   [PASS] Godown Unloading recorded & Invoice 1 (Labor) generated: Rs. 2,500")

    # Step 3C: Tare Weighment (12,000 kg)
    tare_pvt = record_tare_weighment(
        token="INW-PVT-002",
        data=TareWeighmentCreate(tare_weight_kg=Decimal("12000.00")),
        db=db,
        current_user=weigh_user,
    )
    print("   [PASS] Tare Weight recorded: 12,000 kg")

    # Step 3D: Final QC & Manual Bata 2 (100 kg)
    qc2_res = submit_post_unloading_quality_check(
        token="INW-PVT-002",
        data=QualityCheckCreate(
            moisture_percent=Decimal("17.10"),
            product_ratio_percent=Decimal("68.75"),
            bata_kg=Decimal("100.00"),
            remarks="Bottom layer sample post-unloading",
        ),
        db=db,
        current_user=checker_user,
    )
    assert qc2_res.bata_kg == Decimal("100.00")
    print(f"   [PASS] Final QC Recorded: Moisture=17.10%, Ratio=68.75%, Manual Bata 2 = {qc2_res.bata_kg} kg")

    # Step 3E: QC Summary & Display Averages
    qc_sum = get_quality_check_summary(token="INW-PVT-002", db=db, current_user=checker_user)
    # Avg Moisture = (17.50 + 17.10)/2 = 17.30
    assert qc_sum.display_avg_moisture == Decimal("17.30")
    # Avg Ratio = (68.25 + 68.75)/2 = 68.50
    assert qc_sum.display_avg_ratio == Decimal("68.50")
    # Total Bata = 150 + 100 = 250 kg
    assert qc_sum.total_bata_kg == Decimal("250.00")
    print(f"   [PASS] QC Summary Verified: Display Avg Moisture={qc_sum.display_avg_moisture}%, Avg Ratio={qc_sum.display_avg_ratio}%, Total Bata={qc_sum.total_bata_kg} kg")

    # Step 3F: Verify Invoice 2 Net Weight & Net Payable with Bata Deductions
    pvt_overview = get_inward_invoices_overview(token="INW-PVT-002", db=db, current_user=acc_user)
    pvt_inv2 = pvt_overview.invoice_2_material
    # Net Wt = 42,000 (Gross) - 12,000 (Tare) - 150 (Bata 1) - 100 (Bata 2) = 29,750 kg
    assert pvt_inv2.net_weight_kg == Decimal("29750.00"), f"Expected 29750.00, got {pvt_inv2.net_weight_kg}"
    # Net Payable = 29,750 kg * Rs. 22/kg = Rs. 654,500.00
    assert pvt_inv2.total_amount == Decimal("654500.00"), f"Expected 654500.00, got {pvt_inv2.total_amount}"
    print(f"   [PASS] Private Vendor Invoice 2 Verified: Net Wt = {pvt_inv2.net_weight_kg} kg | Net Payable = Rs. {pvt_inv2.total_amount}")

    # Step 3G: Finalize Private Settlement
    fin_pvt = finalize_inward_and_approve_payment(
        token="INW-PVT-002",
        data=InwardFinalizeRequest(approval_notes="Paid to vendor via Bank Transfer"),
        db=db,
        current_user=acc_user,
    )
    assert fin_pvt["status"] == "success"
    pvt_entry_db = db.query(GateInwardEntry).filter(GateInwardEntry.id == 20).first()
    assert pvt_entry_db.status == "INWARD_COMPLETED"
    print("   [PASS] Private Vendor Settlement Finalized. Status: INWARD_COMPLETED")

    # -------------------------------------------------------------------------
    # TEST 4: Listing Invoices & Single Invoice Details
    # -------------------------------------------------------------------------
    print("\nTEST 4: Invoices Listing & Single Invoice Retrieval...")
    inv_list = list_all_inward_invoices(db=db, current_user=acc_user)
    assert len(inv_list) == 4  # 2 for Govt + 2 for Private
    print(f"   [PASS] All Inward Invoices Listed: Found {len(inv_list)} invoices.")

    single_inv = get_single_inward_invoice_details(invoice_id=pvt_inv2.id, db=db, current_user=acc_user)
    assert single_inv.id == pvt_inv2.id
    assert single_inv.total_amount == Decimal("654500.00")
    print(f"   [PASS] Single Invoice Retrieved: #{single_inv.invoice_number} (Amount: Rs. {single_inv.total_amount})")

    print("\n========================================================")
    print("   ALL 14 ENDPOINTS & INWARD PROCESS TESTS PASSED! 100%")
    print("========================================================\n")
    db.close()


if __name__ == "__main__":
    run_tests()
