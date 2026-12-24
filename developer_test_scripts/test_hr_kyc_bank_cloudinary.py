import base64
import io
import os
import sys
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
from app.staff.hr.router import (
    get_one,
    hire_employee,
    hire_employee_json,
    list_all_employees,
    update_staff_json,
)
from app.staff.hr.schemas import StaffHireCreate, StaffUpdateJson


def make_b64_jpeg_data_uri() -> str:
    buf = io.BytesIO()
    Image.new("RGB", (6, 6), color=(40, 120, 220)).save(buf, format="JPEG")
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def make_upload_jpeg(filename: str = "doc.jpg") -> UploadFile:
    buf = io.BytesIO()
    Image.new("RGB", (6, 6), color=(100, 180, 60)).save(buf, format="JPEG")
    buf.seek(0)
    return UploadFile(
        file=buf,
        filename=filename,
        headers=Headers({"content-type": "image/jpeg"}),
    )


def run_tests():
    print("\n========================================================")
    print("  TESTING HR HIRE-JSON & FORM KYC + BANK + CLOUDINARY")
    print("========================================================\n")

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    upload_calls = []

    def fake_cloudinary_post(url, data=None, files=None, timeout=20.0):
        resp = MagicMock()
        resp.status_code = 200
        if url.endswith("/image/destroy"):
            resp.json.return_value = {"result": "ok"}
            return resp
        upload_calls.append({"url": url, "folder": data["folder"], "public_id": data["public_id"]})
        resp.json.return_value = {
            "secure_url": f"https://res.cloudinary.com/test_cloud/image/upload/v1/{data['folder']}/{data['public_id']}.jpg"
        }
        return resp

    try:
        role_hr = Role(name="hr", display_name="HR")
        role_gg = Role(name="gate_guard", display_name="Gate Guard")
        db.add_all([role_hr, role_gg])
        db.commit()

        hr_user = User(
            username="hr_tester",
            full_name="Pooja HR",
            email="hr@kongos.com",
            password_hash=hash_password("123456789"),
            role_id=role_hr.id,
            is_active=True,
        )
        db.add(hr_user)
        db.commit()
        db.refresh(hr_user)

        sample_b64 = make_b64_jpeg_data_uri()

        with patch("app.core.uploads.cloudinary_is_configured", return_value=True), patch(
            "app.core.uploads.httpx.post", side_effect=fake_cloudinary_post
        ):
            # 1. Invalid IFSC rejected before uploading images
            try:
                hire_employee_json(
                    data=StaffHireCreate(
                        role="gate_guard",
                        name="Bad IFSC User",
                        mobile="9876500001",
                        address="Sitapur Road",
                        aadhar_image=sample_b64,
                        pan_card_image=sample_b64,
                        bank_name="State Bank of India",
                        account_number="12345678901",
                        ifsc_code="INVALID123",
                    ),
                    db=db,
                    current_user=hr_user,
                )
                assert False, "Invalid IFSC should fail"
            except HTTPException as exc:
                assert exc.status_code == 400
                assert "ifsc" in exc.detail.lower()
                assert len(upload_calls) == 0
                print(f"[PASS] Invalid IFSC rejected cleanly before Cloudinary upload: {exc.detail}")

            # 2. Valid POST /staff/hr/hire-json with Base64 KYC & Profile images + Bank details
            hired = hire_employee_json(
                data=StaffHireCreate(
                    role="gate_guard",
                    name="Raju Guard",
                    mobile="9876500002",
                    address="Mill Gate Colony",
                    email="raju.guard@kongos.com",
                    profile_pic=sample_b64,
                    aadhar_image=sample_b64,
                    pan_card_image=sample_b64,
                    bank_name="State Bank of India",
                    account_number="30456789123",
                    ifsc_code="sbin0001234",  # lowercase normalized to uppercase
                ),
                db=db,
                current_user=hr_user,
            )
            assert hired.profile_pic_url.startswith("https://res.cloudinary.com/")
            assert hired.aadhar_image_url.startswith("https://res.cloudinary.com/")
            assert hired.pan_card_image_url.startswith("https://res.cloudinary.com/")
            assert hired.bank_name == "State Bank of India"
            assert hired.account_number == "30456789123"
            assert hired.ifsc_code == "SBIN0001234"
            assert len(upload_calls) == 3
            print(f"[PASS] hire-json uploaded 3 images to Cloudinary & saved bank details (IFSC={hired.ifsc_code})")

            # 3. GET /staff/hr/all & GET /staff/hr/{user_id} expose KYC & bank fields
            all_res = list_all_employees(role="gate_guard", is_active=None, search="Raju", skip=0, limit=50, db=db, current_user=hr_user)
            assert all_res["total"] == 1
            item = all_res["items"][0]
            assert item.aadhar_image_url == hired.aadhar_image_url
            assert item.pan_card_image_url == hired.pan_card_image_url
            assert item.bank_name == "State Bank of India"

            detail = get_one(user_id=hired.id, db=db, current_user=hr_user)
            assert detail.account_number == "30456789123"
            assert detail.ifsc_code == "SBIN0001234"
            print("[PASS] GET /staff/hr/all and GET /staff/hr/{user_id} expose Cloudinary KYC & bank details")

            # 4. PATCH /staff/hr/{user_id} updates bank & PAN image on Cloudinary
            updated = update_staff_json(
                user_id=hired.id,
                data=StaffUpdateJson(
                    bank_name="HDFC Bank",
                    ifsc_code="HDFC0000123",
                    pan_card_image=sample_b64,
                ),
                db=db,
                current_user=hr_user,
            )
            assert updated.bank_name == "HDFC Bank"
            assert updated.ifsc_code == "HDFC0000123"
            assert updated.pan_card_image_url != hired.pan_card_image_url
            print("[PASS] PATCH /staff/hr/{user_id} updated bank details & PAN image on Cloudinary")

            # 5. Multipart /staff/hr/hire also supports UploadFile aadhar/pan + bank fields
            hired_form = hire_employee(
                role="gate_guard",
                name="Mohan Guard",
                mobile="9876500003",
                address="East Gate",
                email="mohan.guard@kongos.com",
                password=None,
                bank_name="Punjab National Bank",
                account_number="998877665544",
                ifsc_code="PUNB0123400",
                profile_pic=make_upload_jpeg("p.jpg"),
                aadhar_image=make_upload_jpeg("a.jpg"),
                pan_card_image=make_upload_jpeg("pan.jpg"),
                db=db,
                current_user=hr_user,
            )
            assert hired_form.aadhar_image_url.startswith("https://res.cloudinary.com/")
            assert hired_form.pan_card_image_url.startswith("https://res.cloudinary.com/")
            assert hired_form.ifsc_code == "PUNB0123400"
            print("[PASS] Multipart POST /staff/hr/hire also uploads KYC images to Cloudinary")

        print("\nALL HR KYC & BANK CLOUDINARY TESTS PASSED (100%)\n")
    finally:
        db.close()


if __name__ == "__main__":
    run_tests()
