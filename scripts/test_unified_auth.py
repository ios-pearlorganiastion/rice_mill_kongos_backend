import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def run_tests():
    print("========================================")
    print("STARTING UNIFIED AUTHENTICATION TESTS")
    print("========================================")

    # 1. Send OTP - Auto-detect role for Owner (Confirm NO access_token returned)
    resp = client.post("/auth/send-otp", json={"mobile": "9876543210"})
    print("Test 1 (Send OTP - Owner auto-detect):", resp.status_code, resp.json())
    assert resp.status_code == 200
    assert resp.json()["role"] == "owner"
    assert "detail" in resp.json()
    assert resp.json()["otp"] == "123456"
    assert "access_token" not in resp.json(), "access_token must NOT be in send-otp response"

    # 2. Send OTP - Auto-detect role for Gate Guard (Confirm NO access_token returned)
    resp = client.post("/auth/send-otp", json={"mobile": "9123456780"})
    print("Test 2 (Send OTP - Gate Guard auto-detect):", resp.status_code, resp.json())
    assert resp.status_code == 200
    assert resp.json()["role"] == "gate_guard"
    assert resp.json()["role_display"] == "Gate Guard"
    assert "access_token" not in resp.json(), "access_token must NOT be in send-otp response"

    # 3. Send OTP - Gate Guard trying to access Weighbridge dashboard (Role Mismatch)
    resp = client.post("/auth/send-otp", json={"mobile": "9123456780", "role": "weighbridge"})
    print("Test 3 (Send OTP - Gate Guard accessing Weighbridge):", resp.status_code, resp.json())
    assert resp.status_code == 403
    assert "Access denied" in resp.json()["detail"]
    assert "weighbridge" in resp.json()["detail"]

    # 4. Verify OTP - Gate Guard trying to verify on Weighbridge dashboard (Role Mismatch)
    resp = client.post("/auth/verify-otp", json={"mobile": "9123456780", "otp": "123456", "role": "weighbridge"})
    print("Test 4 (Verify OTP - Role Mismatch on Weighbridge):", resp.status_code, resp.json())
    assert resp.status_code == 403
    assert "Access denied" in resp.json()["detail"]

    # 5. Verify OTP - Invalid OTP
    resp = client.post("/auth/verify-otp", json={"mobile": "9123456780", "otp": "000000", "role": "gate_guard"})
    print("Test 5 (Verify OTP - Invalid OTP):", resp.status_code, resp.json())
    assert resp.status_code == 401

    # 6. Verify OTP - Gate Guard successful login
    resp = client.post("/auth/verify-otp", json={"mobile": "9123456780", "otp": "123456", "role": "gate_guard"})
    print("Test 6 (Verify OTP - Gate Guard Success):", resp.status_code)
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert data["role"] == "gate_guard"
    assert data["user"]["role"] == "gate_guard"
    assert data["profile"] is not None
    assert data["profile"]["mobile"] == "9123456780"
    gg_token = data["access_token"]

    # 7. Confirm redundant role-specific auth endpoints are REMOVED (return 404 or 405)
    resp = client.post("/staff/weighbridge/send-otp", json={"mobile": "9876500001"})
    print("Test 7 (Confirm /staff/weighbridge/send-otp is REMOVED):", resp.status_code)
    assert resp.status_code in (404, 405)

    resp = client.post("/staff/gate-guard/login", json={"mobile": "9123456780", "otp": "123456"})
    print("Test 8 (Confirm /staff/gate-guard/login is REMOVED):", resp.status_code)
    assert resp.status_code in (404, 405)

    resp = client.post("/staff/accounts/send-otp", json={"mobile": "9898878798"})
    print("Test 9 (Confirm /staff/accounts/send-otp is REMOVED):", resp.status_code)
    assert resp.status_code in (404, 405)

    # 10. Cross-Dashboard Token Access: Gate Guard token trying to access Weighbridge me endpoint
    resp = client.get("/staff/weighbridge/me", headers={"Authorization": f"Bearer {gg_token}"})
    print("Test 10 (Gate Guard token calling Weighbridge endpoint):", resp.status_code, resp.json())
    assert resp.status_code == 403
    assert "Access denied" in resp.json()["detail"]

    # 11. Gate Guard calling /auth/me
    resp = client.get("/auth/me", headers={"Authorization": f"Bearer {gg_token}"})
    print("Test 11 (Gate Guard token calling /auth/me):", resp.status_code, resp.json())
    assert resp.status_code == 200
    assert resp.json()["role"] == "gate_guard"

    # 12. Non-existent number
    resp = client.post("/auth/send-otp", json={"mobile": "9999999999"})
    print("Test 12 (Non-existent mobile):", resp.status_code, resp.json())
    assert resp.status_code == 404

    print("========================================")
    print("ALL 12 TESTS PASSED SUCCESSFULLY!")
    print("========================================")

if __name__ == "__main__":
    run_tests()
