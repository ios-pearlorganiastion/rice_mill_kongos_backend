import io
import os
import sys
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import HTTPException, UploadFile
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.datastructures import Headers

import app.core.all_models  # noqa: F401
from app.auth.models import Role, User
from app.core.database import Base
from app.core.security import hash_password
from app.staff.checker.router import (
    admin_get_qc_analytics,
    admin_get_qc_audit_logs,
    admin_list_flagged_qc,
    admin_list_qc_standards,
    admin_override_qc,
    admin_review_qc,
    admin_upsert_qc_standard,
    get_checker_dashboard,
    get_checker_qc_history,
    list_qc_inward_queue,
)
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.inward.router import (
    delete_quality_check,
    edit_quality_check,
    get_quality_check_summary,
    submit_initial_quality_check,
    submit_qc_decision,
    upload_qc_sample_photo,
)
from app.staff.inward.schemas import (
    AdminQCOverrideRequest,
    AdminQCReviewRequest,
    QCDecisionRequest,
    QCStandardUpsertRequest,
    QualityCheckCreate,
    QualityCheckUpdate,
)


def make_jpeg_upload(filename: str = "sample.jpg") -> UploadFile:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color=(200, 180, 90)).save(buf, format="JPEG")
    buf.seek(0)
    return UploadFile(
        file=buf,
        filename=filename,
        headers=Headers({"content-type": "image/jpeg"}),
    )


def run_tests():
    print("\n========================================================")
    print("  TESTING QUALITY CHECKER & ADMIN QC API SUITE")
    print("========================================================\n")

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    try:
        role_chk = Role(name="checker", display_name="Quality Checker")
        role_adm = Role(name="admin", display_name="Admin")
        db.add_all([role_chk, role_adm])
        db.commit()

        checker_user = User(
            username="chk_demouser",
            full_name="demouser Saini (Checker)",
            email="admin@kongosrice.com",
            password_hash=hash_password("987654321"),
            role_id=role_chk.id,
            is_active=True,
        )
        admin_user = User(
            username="admin_demoadmin3",
            full_name="demoadmin3 (Admin)",
            email="admin@kongos.com",
            password_hash=hash_password("123456789"),
            role_id=role_adm.id,
            is_active=True,
        )
        db.add_all([checker_user, admin_user])
        db.commit()
        db.refresh(checker_user)
        db.refresh(admin_user)

        entry = GateInwardEntry(
            gate_token="GIN-20261203-0001",
            vehicle_number="UP32QC1001",
            driver_name="Ramesh Kumar",
            material_type="Paddy",
            procurement_channel="Private",
            mandi_name="Sitapur Mandi",
            status="GATE_ENTRY_COMPLETED",
            arrival_date_time=datetime.now(timezone.utc),
            created_by=admin_user.id,
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)

        # 1. Admin configures QC standard for Paddy
        std = admin_upsert_qc_standard(
            data=QCStandardUpsertRequest(
                material_type="Paddy",
                max_moisture_percent=Decimal("16.50"),
                min_product_ratio_percent=Decimal("65.00"),
                max_bata_kg=Decimal("400.00"),
                is_active=True,
            ),
            db=db,
            current_user=admin_user,
        )
        assert std.material_type == "Paddy"
        stds = admin_list_qc_standards(db=db, current_user=admin_user)
        assert any(s.material_type == "Paddy" for s in stds)
        print("[PASS] Admin QC standard configured for Paddy (max moisture 16.50%)")

        # 2. Checker dashboard & queue before inspection
        dash_before = get_checker_dashboard(target_date=None, db=db, current_user=checker_user)
        assert dash_before.pending_initial_qc_count == 1
        queue = list_qc_inward_queue(stage="INITIAL_PENDING", search="UP32QC", skip=0, limit=20, db=db, current_user=checker_user)
        assert queue.total == 1
        assert queue.items[0].qc_stage_needed == "INITIAL_QC"
        print("[PASS] Checker dashboard & queue show pending Initial QC truck")

        # 3. Initial QC exceeding moisture standard -> auto-flagged for Admin
        qc1 = submit_initial_quality_check(
            token="GIN-20261203-0001",
            data=QualityCheckCreate(
                moisture_percent=Decimal("18.25"),
                product_ratio_percent=Decimal("66.00"),
                bata_kg=Decimal("150.00"),
                remarks="High moisture top sample",
            ),
            db=db,
            current_user=checker_user,
        )
        assert qc1.is_flagged is True
        assert qc1.admin_review_status == "PENDING_ADMIN_REVIEW"
        assert "Moisture" in (qc1.flag_reason or "")
        print(f"[PASS] High moisture QC auto-flagged for Admin: {qc1.flag_reason}")

        # 4. Upload sample photo to Cloudinary (mocked HTTP)
        def fake_post(url, data=None, files=None, timeout=20.0):
            resp = MagicMock()
            resp.status_code = 200
            resp.json.return_value = {
                "secure_url": f"https://res.cloudinary.com/test/image/upload/v1/{data['folder']}/{data['public_id']}.jpg"
            }
            return resp

        with patch("app.core.uploads.cloudinary_is_configured", return_value=True), patch(
            "app.core.uploads.httpx.post", side_effect=fake_post
        ):
            qc_with_photo = upload_qc_sample_photo(
                token="GIN-20261203-0001",
                qc_stage="INITIAL_QC",
                photo=make_jpeg_upload(),
                db=db,
                current_user=checker_user,
            )
        assert qc_with_photo.sample_photo_url is not None
        assert qc_with_photo.sample_photo_url.startswith("https://res.cloudinary.com/")
        print(f"[PASS] QC sample photo uploaded to Cloudinary: {qc_with_photo.sample_photo_url}")

        # 5. Checker edits QC & puts truck ON_HOLD
        qc_edited = edit_quality_check(
            token="GIN-20261203-0001",
            qc_id=qc1.id,
            data=QualityCheckUpdate(bata_kg=Decimal("180.00"), reason="Recounted wet bags"),
            db=db,
            current_user=checker_user,
        )
        assert qc_edited.bata_kg == Decimal("180.00")

        qc_held = submit_qc_decision(
            token="GIN-20261203-0001",
            data=QCDecisionRequest(qc_stage="INITIAL_QC", decision="ON_HOLD", reason="Drying required before unloading"),
            db=db,
            current_user=checker_user,
        )
        assert qc_held.decision == "ON_HOLD"
        db.refresh(entry)
        assert entry.status == "QC_ON_HOLD"
        print("[PASS] Checker edit & ON_HOLD decision recorded with audit log")

        # 6. Admin flagged queue, review, override, analytics & audit logs
        flagged = admin_list_flagged_qc(review_status="PENDING_ADMIN_REVIEW", skip=0, limit=20, db=db, current_user=admin_user)
        assert flagged["total"] == 1

        reviewed = admin_review_qc(
            qc_id=qc1.id,
            data=AdminQCReviewRequest(action="ADMIN_APPROVED", notes="Approved with 180kg bata deduction"),
            db=db,
            current_user=admin_user,
        )
        assert reviewed.decision == "APPROVED"
        assert reviewed.admin_review_status == "ADMIN_APPROVED"
        db.refresh(entry)
        assert entry.status == "TIER1_QC_DONE"

        overridden = admin_override_qc(
            qc_id=qc1.id,
            data=AdminQCOverrideRequest(bata_kg=Decimal("200.00"), reason="Final settlement agreement with vendor"),
            db=db,
            current_user=admin_user,
        )
        assert overridden.bata_kg == Decimal("200.00")

        analytics = admin_get_qc_analytics(target_date=None, db=db, current_user=admin_user)
        assert analytics.total_checks == 1
        assert len(analytics.inspector_breakdown) == 1
        assert len(analytics.mandi_breakdown) == 1

        logs = admin_get_qc_audit_logs(qc_id=qc1.id, skip=0, limit=20, db=db, current_user=admin_user)
        assert len(logs) >= 4
        print(f"[PASS] Admin review, override, analytics & {len(logs)} audit log entries verified")

        # 7. Checker history & summary
        hist = get_checker_qc_history(inspector_id=None, skip=0, limit=20, db=db, current_user=checker_user)
        assert hist["total"] == 1
        summary = get_quality_check_summary(token="GIN-20261203-0001", db=db, current_user=checker_user)
        assert summary.total_bata_kg == Decimal("200.00")
        print("[PASS] Checker personal history & QC summary verified")

        # 8. Soft-delete QC record cleanly
        del_res = delete_quality_check(token="GIN-20261203-0001", qc_id=qc1.id, reason="Test cleanup", db=db, current_user=checker_user)
        assert del_res["status"] == "success"
        dash_after = get_checker_dashboard(target_date=None, db=db, current_user=checker_user)
        assert dash_after.total_qc_checks == 0
        print("[PASS] QC soft-delete & audit logging verified")

        print("\nALL QUALITY CHECKER & ADMIN QC TESTS PASSED (100%)\n")
    finally:
        db.close()


if __name__ == "__main__":
    run_tests()
