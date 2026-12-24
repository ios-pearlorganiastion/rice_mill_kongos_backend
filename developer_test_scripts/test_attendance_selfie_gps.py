import io
import os
import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import HTTPException, UploadFile
from PIL import Image
from starlette.datastructures import Headers
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.core.uploads import _extract_cloudinary_public_id
import app.core.all_models  # noqa: F401
from app.auth.models import Role, User
from app.core.security import hash_password
from app.attendance.router import (
    employee_selfie_punch_in,
    employee_selfie_punch_out,
    get_my_attendance_dashboard,
    get_my_history,
)


def make_fake_jpeg_upload(filename: str = "selfie.jpg") -> UploadFile:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), color=(12, 120, 200)).save(buf, format="JPEG")
    buf.seek(0)
    return UploadFile(
        file=buf,
        filename=filename,
        headers=Headers({"content-type": "image/jpeg"}),
    )


def make_bad_upload(filename: str = "bad.txt") -> UploadFile:
    return UploadFile(
        file=io.BytesIO(b"not-an-image"),
        filename=filename,
        headers=Headers({"content-type": "text/plain"}),
    )


def run_tests():
    print("\n========================================================")
    print("  TESTING CLOUDINARY SELFIE & GPS ATTENDANCE FLOW")
    print("========================================================\n")

    # Verify Cloudinary public_id parser
    sample_url = "https://res.cloudinary.com/demo/image/upload/v1733123456/kognos_crm/attendance_selfies/abc123.jpg"
    assert _extract_cloudinary_public_id(sample_url) == "kognos_crm/attendance_selfies/abc123"
    print("[PASS] Cloudinary public_id extraction verified")

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    upload_calls = []

    def fake_cloudinary_post(url, data=None, files=None, timeout=20.0):
        upload_calls.append({"url": url, "data": data})
        resp = MagicMock()
        resp.status_code = 200
        public_id = data["public_id"]
        folder = data["folder"]
        resp.json.return_value = {
            "secure_url": f"https://res.cloudinary.com/test_cloud/image/upload/v1733123456/{folder}/{public_id}.jpg"
        }
        return resp

    try:
        role_gg = Role(name="gate_guard", display_name="Gate Guard")
        db.add(role_gg)
        db.commit()

        user = User(
            username="gg_selfie",
            full_name="demouser Saini (Gate Guard)",
            email="gg_selfie@kongos.com",
            password_hash=hash_password("123456789"),
            role_id=role_gg.id,
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        with patch("app.core.uploads.httpx.post", side_effect=fake_cloudinary_post):
            # 1. Invalid GPS rejected before calling Cloudinary
            try:
                employee_selfie_punch_in(
                    selfie=make_fake_jpeg_upload(),
                    latitude=125.0,
                    longitude=77.209021,
                    accuracy_meters=10.0,
                    location_address="Invalid",
                    device_meta=None,
                    user=user,
                    db=db,
                )
                assert False, "Out-of-range latitude should fail"
            except HTTPException as exc:
                assert exc.status_code == 400
                assert "latitude" in exc.detail.lower()
                assert len(upload_calls) == 0
                print(f"[PASS] Invalid GPS rejected before Cloudinary upload: {exc.detail}")

            # 2. Invalid non-image file rejected before calling Cloudinary
            try:
                employee_selfie_punch_in(
                    selfie=make_bad_upload(),
                    latitude=28.613939,
                    longitude=77.209021,
                    accuracy_meters=10.0,
                    location_address="Main Gate",
                    device_meta=None,
                    user=user,
                    db=db,
                )
                assert False, "Non-image file should fail"
            except HTTPException as exc:
                assert exc.status_code == 400
                assert len(upload_calls) == 0
                print(f"[PASS] Non-image file rejected before Cloudinary upload: {exc.detail}")

            # 3. Valid Selfie + GPS Punch In uploads to Cloudinary
            rec_in = employee_selfie_punch_in(
                selfie=make_fake_jpeg_upload("entry.jpg"),
                latitude=28.613939,
                longitude=77.209021,
                accuracy_meters=14.2,
                location_address="Kongos Rice Mill Main Gate",
                device_meta="Chrome/Mobile",
                user=user,
                db=db,
            )
            assert rec_in.status == "ON_DUTY"
            assert rec_in.punch_in_method == "SELFIE_GPS"
            assert rec_in.punch_in_selfie_url is not None
            assert rec_in.punch_in_selfie_url.startswith("https://res.cloudinary.com/")
            assert rec_in.punch_in_location is not None
            assert rec_in.punch_in_location.latitude == 28.613939
            assert rec_in.punch_in_location.longitude == 77.209021
            assert rec_in.punch_in_location.google_maps_url == "https://maps.google.com/?q=28.613939,77.209021"
            assert rec_in.punch_out_display == "N/A"
            assert rec_in.punch_out_selfie_url is None
            assert len(upload_calls) == 1
            assert "signature" in upload_calls[0]["data"]
            print(f"[PASS] Cloudinary Selfie Punch-In -> Time: {rec_in.punch_in_display}, URL: {rec_in.punch_in_selfie_url}")

            # 4. Dashboard updates immediately with entry Cloudinary URL, location, N/A punch-out, and live timer
            dash_in = get_my_attendance_dashboard(user=user, db=db)
            assert dash_in.status == "ON_DUTY"
            assert dash_in.punch_in_selfie_url == rec_in.punch_in_selfie_url
            assert dash_in.punch_out_selfie_url is None
            assert dash_in.punch_in_location.address == "Kongos Rice Mill Main Gate"
            assert dash_in.punch_out_display == "N/A"
            assert dash_in.is_live_counting is True
            assert dash_in.can_punch_in is False
            assert dash_in.can_punch_out is True
            print("[PASS] Dashboard reflects Cloudinary entry selfie, GPS location & live timer")

            # 5. Valid Selfie + GPS Punch Out uploads exit selfie to Cloudinary
            rec_out = employee_selfie_punch_out(
                selfie=make_fake_jpeg_upload("exit.jpg"),
                latitude=28.61401,
                longitude=77.20915,
                accuracy_meters=11.0,
                location_address="Kongos Rice Mill Exit Gate",
                device_meta="Chrome/Mobile",
                user=user,
                db=db,
            )
            assert rec_out.punch_out_method == "SELFIE_GPS"
            assert rec_out.punch_out_time is not None
            assert rec_out.punch_out_selfie_url is not None
            assert rec_out.punch_out_selfie_url.startswith("https://res.cloudinary.com/")
            assert rec_out.punch_out_location is not None
            assert rec_out.punch_out_location.address == "Kongos Rice Mill Exit Gate"
            assert rec_out.punch_out_display != "N/A"
            assert len(upload_calls) == 2
            print(f"[PASS] Cloudinary Selfie Punch-Out -> Time: {rec_out.punch_out_display}, URL: {rec_out.punch_out_selfie_url}")

            # 6. Dashboard & History after Punch Out show both Cloudinary URLs & locations
            dash_out = get_my_attendance_dashboard(user=user, db=db)
            assert dash_out.is_live_counting is False
            assert dash_out.punch_in_selfie_url == rec_in.punch_in_selfie_url
            assert dash_out.punch_out_selfie_url == rec_out.punch_out_selfie_url
            assert dash_out.punch_out_location.google_maps_url == "https://maps.google.com/?q=28.61401,77.20915"

            hist = get_my_history(skip=0, limit=10, user=user, db=db)
            assert len(hist) == 1
            assert hist[0].punch_in_selfie_url == dash_out.punch_in_selfie_url
            assert hist[0].punch_out_selfie_url == dash_out.punch_out_selfie_url
            print("[PASS] Dashboard & History expose both Cloudinary URLs and GPS map URLs")

        print("\nALL CLOUDINARY SELFIE & GPS ATTENDANCE TESTS PASSED (100%)\n")
    finally:
        db.close()


if __name__ == "__main__":
    run_tests()
