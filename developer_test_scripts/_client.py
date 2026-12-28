import os
import httpx

BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:8000").rstrip("/")

DEMO_CREDENTIALS = {
    "owner": ("owner@kongosrice.com", "Owner@123"),
    "admin": ("admin@kongosrice.com", "Admin@123"),
    "gate_guard": ("gate@kongosrice.com", "Gate@123"),
    "weighbridge": ("weighbridge@kongosrice.com", "Weigh@123"),
    "checker": ("checker@kongosrice.com", "Check@123"),
    "godown_incharge": ("godown@kongosrice.com", "Godown@123"),
    "accounts": ("accounts@kongosrice.com", "Accounts@123"),
    "sales_dispatch_incharge": ("sales@kongosrice.com", "Sales@123"),
    "packaging": ("packaging@kongosrice.com", "Package@123"),
    "hr": ("hr@kongosrice.com", "Hr@123"),
    "supervisor": ("supervisor@kongosrice.com", "Super@123"),
}


def login_role(client: httpx.Client, role: str) -> dict:
    default_email, default_password = DEMO_CREDENTIALS[role]
    env_key = role.upper()
    email = os.getenv(f"TEST_EMAIL_{env_key}", default_email).strip()
    password = os.getenv(f"TEST_PASSWORD_{env_key}", default_password)

    resp = client.post(
        f"{BASE_URL}/auth/login",
        json={"email": email, "password": password},
        timeout=20.0,
    )
    assert resp.status_code == 200, f"[{role}] Login failed: {resp.status_code} {resp.text}"
    data = resp.json()

    token = data.get("access_token")
    if not token:
        otp = data.get("otp") or os.getenv("TEST_OTP")
        assert otp, (
            f"[{role}] /auth/login did not return access_token or otp; "
            "set TEST_OTP or ensure staging returns otp in /auth/login response"
        )
        otp_resp = client.post(
            f"{BASE_URL}/auth/verify-otp",
            json={"email": data.get("email") or email, "otp": str(otp)},
            timeout=20.0,
        )
        assert otp_resp.status_code == 200, f"[{role}] OTP verify failed: {otp_resp.status_code} {otp_resp.text}"
        token = otp_resp.json().get("access_token")

    assert token, f"[{role}] Missing access_token after login/verify-otp"
    return {"Authorization": f"Bearer {token}"}
