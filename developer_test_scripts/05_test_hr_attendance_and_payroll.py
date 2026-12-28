"""Test 05: HR Departments, Designations, Dynamic Roles, Staff Listing & Attendance."""
import uuid
import httpx
from _client import BASE_URL, login_role


def main():
    tag = uuid.uuid4().hex[:6].lower()
    with httpx.Client() as client:
        h_hr = login_role(client, "hr")
        h_adm = login_role(client, "admin")

        # 1. List Departments, Designations & Roles
        for path in ["/staff/hr/departments", "/staff/hr/designations", "/staff/hr/roles", "/staff/hr/all"]:
            r = client.get(f"{BASE_URL}{path}", headers=h_hr)
            assert r.status_code == 200, f"{path} failed: {r.status_code} {r.text}"
            print(f"[OK] {path} -> 200 OK")

        # 2. Dynamic Role Creation by Admin/HR
        r_role = client.post(
            f"{BASE_URL}/staff/hr/roles",
            headers=h_adm,
            json={"name": f"qa_role_{tag}", "description": "Temporary QA test role"},
        )
        assert r_role.status_code == 201, r_role.text
        role_id = r_role.json()["id"]
        r_del = client.delete(f"{BASE_URL}/staff/hr/roles/{role_id}", headers=h_adm)
        assert r_del.status_code == 200, r_del.text
        print("[OK] Dynamic Role create & cleanup verified")

        # 3. Attendance Dashboards, Shifts & Locations
        for path in [
            "/attendance/dashboard",
            "/attendance/hr/dashboard",
            "/attendance/hr/shifts",
            "/attendance/hr/qr-locations",
            "/attendance/hr/records",
            "/attendance/accounts/statements",
        ]:
            r = client.get(f"{BASE_URL}{path}", headers=h_hr)
            assert r.status_code == 200, f"{path} failed: {r.status_code} {r.text}"
            print(f"[OK] {path} -> 200 OK")

    print("\nALL STEP 05 HR & ATTENDANCE CHECKS PASSED.")


if __name__ == "__main__":
    main()
