"""Test 04: Accounts Reports & Firebase Notification / FCM Token APIs."""
import httpx
from _client import BASE_URL, login_role


def main():
    with httpx.Client() as client:
        h_acc = login_role(client, "accounts")
        h_own = login_role(client, "owner")

        # 1. Accounts Reports & Listings
        for path in [
            "/accounts/purchase/pending-payables",
            "/accounts/sales/receivables",
            "/accounts/reports/stock-summary",
            "/accounts/reports/day-book",
            "/accounts/reports/trial-balance",
            "/accounts/reports/profit-and-loss",
        ]:
            r = client.get(f"{BASE_URL}{path}", headers=h_acc)
            assert r.status_code == 200, f"{path} failed: {r.status_code} {r.text}"
            print(f"[OK] {path} -> 200 OK")

        # 2. FCM Token Save, List Notifications, Mark Read & Deactivate
        dummy_fcm = "demo-fcm-token-for-api-verification-1234567890"
        r_tok = client.post(
            f"{BASE_URL}/notifications/fcm-token",
            headers=h_own,
            json={"fcm_token": dummy_fcm, "device_type": "web"},
        )
        assert r_tok.status_code == 200, r_tok.text
        assert r_tok.json()["is_active"] is True

        r_list = client.get(f"{BASE_URL}/notifications", headers=h_own)
        assert r_list.status_code == 200, r_list.text

        r_cnt = client.get(f"{BASE_URL}/notifications/unread-count", headers=h_own)
        assert r_cnt.status_code == 200, r_cnt.text

        r_del = client.delete(f"{BASE_URL}/notifications/fcm-token", headers=h_own, params={"fcm_token": dummy_fcm})
        assert r_del.status_code == 200, r_del.text
        assert r_del.json()["deactivated"] is True
        print("[OK] FCM Token update, notifications list, unread count & logout deactivation verified")

    print("\nALL STEP 04 ACCOUNTS & NOTIFICATIONS CHECKS PASSED.")


if __name__ == "__main__":
    main()
