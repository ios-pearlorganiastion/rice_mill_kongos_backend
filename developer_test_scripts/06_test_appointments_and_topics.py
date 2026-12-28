"""Test 06: System Health, Appointments & Topics/Help Endpoints."""
import httpx
from _client import BASE_URL, login_role


def main():
    with httpx.Client() as client:
        # 1. Health & Root
        for path in ["/", "/health"]:
            r = client.get(f"{BASE_URL}{path}")
            assert r.status_code == 200, f"{path} failed: {r.status_code} {r.text}"
            print(f"[OK] {path} -> {r.json()}")

        h_adm = login_role(client, "admin")

        # 2. Appointments & Topics listings
        for path in ["/appointments/admin/all", "/admin/topics"]:
            r = client.get(f"{BASE_URL}{path}", headers=h_adm)
            assert r.status_code == 200, f"{path} failed: {r.status_code} {r.text}"
            print(f"[OK] {path} -> 200 OK")

    print("\nALL STEP 06 HEALTH, APPOINTMENTS & TOPICS CHECKS PASSED.")


if __name__ == "__main__":
    main()
