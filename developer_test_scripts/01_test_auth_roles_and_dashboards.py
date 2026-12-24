"""Test 01: Multi-role authentication, role-based dashboard masking & operational dashboards."""
import httpx
from _client import BASE_URL, DEMO_CREDENTIALS, login_role


def main():
    with httpx.Client() as client:
        tokens = {}
        for role in DEMO_CREDENTIALS:
            tokens[role] = login_role(client, role)
            print(f"[OK] Logged in: {role}")

        # 1. Unified Management Overview — Owner sees FULL financial KPIs
        r_owner = client.get(f"{BASE_URL}/dashboard/overview", headers=tokens["owner"])
        assert r_owner.status_code == 200, r_owner.text
        d_owner = r_owner.json()
        assert d_owner["visibility_scope"] == "FULL"
        assert d_owner["cash_and_bank_position"] is not None
        print("[OK] /dashboard/overview (owner): FULL scope verified")

        # 2. Unified Management Overview — Gate Guard has financial fields masked (null)
        r_gg_ov = client.get(f"{BASE_URL}/dashboard/overview", headers=tokens["gate_guard"])
        assert r_gg_ov.status_code == 200, r_gg_ov.text
        d_gg_ov = r_gg_ov.json()
        assert d_gg_ov["visibility_scope"] == "OPERATIONAL"
        assert d_gg_ov["cash_and_bank_position"] is None
        print("[OK] /dashboard/overview (gate_guard): OPERATIONAL masking verified")

        # 3. Role-specific dashboards (with godown, accounts & HR enhancements)
        role_endpoints = [
            ("gate_guard", "/staff/gate_guard/dashboard"),
            ("weighbridge", "/staff/weighbridge/dashboard"),
            ("supervisor", "/staff/supervisor/dashboard"),
            ("checker", "/staff/checker/dashboard"),
            ("accounts", "/accounts/dashboard"),
            ("hr", "/attendance/hr/dashboard"),
        ]
        for role, path in role_endpoints:
            r = client.get(f"{BASE_URL}{path}", headers=tokens[role])
            assert r.status_code == 200, f"{path} failed: {r.status_code} {r.text}"
            print(f"[OK] {path} ({role}) -> 200 OK")

    print("\nALL STEP 01 AUTH & DASHBOARD CHECKS PASSED.")


if __name__ == "__main__":
    main()
