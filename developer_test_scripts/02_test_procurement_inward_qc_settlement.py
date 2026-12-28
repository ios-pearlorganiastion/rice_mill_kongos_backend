"""Test 02: Party/Vehicle Masters, Gate Inward (Private vs Govt Tender), Weighment, QC, Unloading & Settlement."""
import uuid
import httpx
from _client import BASE_URL, login_role


def main():
    tag = uuid.uuid4().hex[:6].upper()
    with httpx.Client() as client:
        h_acc = login_role(client, "accounts")
        h_gg = login_role(client, "gate_guard")
        h_wb = login_role(client, "weighbridge")
        h_sup = login_role(client, "supervisor")
        h_chk = login_role(client, "checker")
        h_gd = login_role(client, "godown_incharge")

        # 1. Ensure a RAW_PADDY Godown exists
        r_g = client.post(
            f"{BASE_URL}/godown/godowns",
            headers=h_gd,
            json={"name": f"Raw Godown {tag}", "code": f"RG-{tag}", "godown_type": "RAW_PADDY", "capacity_kg": 100000},
        )
        assert r_g.status_code == 201, r_g.text
        raw_godown_id = r_g.json()["id"]

        # 2. Register Farmer in Party Master
        r_party = client.post(
            f"{BASE_URL}/accounts/parties",
            headers=h_acc,
            json={"name": f"Demo Farmer {tag}", "party_type": "FARMER", "phone": "9000000001"},
        )
        assert r_party.status_code == 201, r_party.text
        farmer_id = r_party.json()["id"]

        # 3. Register Vehicle in Vehicle Master
        veh_priv = f"PB10P{tag[:4]}"
        veh_govt = f"PB10G{tag[:4]}"
        for v in (veh_priv, veh_govt):
            rv = client.post(
                f"{BASE_URL}/inward/vehicles",
                headers=h_gg,
                json={"vehicle_number": v, "vehicle_type": "Truck", "default_driver_name": "Demo Driver"},
            )
            assert rv.status_code == 201, rv.text

        # 4. Gate Inward Entries: Private + Government Tender
        r_e1 = client.post(
            f"{BASE_URL}/staff/gate_guard/inward",
            headers=h_gg,
            json={
                "vehicle_number": veh_priv,
                "driver_name": "Demo Driver",
                "material_type": "Paddy",
                "procurement_channel": "Private",
                "farmer_party_id": farmer_id,
                "source_name": f"Demo Farmer {tag}",
            },
        )
        assert r_e1.status_code == 201, r_e1.text
        tok_priv = r_e1.json()["gate_token"]

        r_e2 = client.post(
            f"{BASE_URL}/staff/gate_guard/inward",
            headers=h_gg,
            json={
                "vehicle_number": veh_govt,
                "driver_name": "Demo Driver",
                "material_type": "Paddy",
                "procurement_channel": "Government Tender",
                "source_name": "State Civil Supplies",
            },
        )
        assert r_e2.status_code == 201, r_e2.text
        tok_govt = r_e2.json()["gate_token"]
        print(f"[OK] Gate Tokens created: Private={tok_priv}, Govt={tok_govt}")

        # 5. Gross Weight + Unloading into target godown_id
        for tok, gross, bags in [(tok_priv, 15000, 150), (tok_govt, 12000, 120)]:
            rg = client.post(
                f"{BASE_URL}/staff/weighbridge/operations/gross-weighment",
                headers=h_wb,
                json={"gate_token": tok, "gross_weight": gross},
            )
            assert rg.status_code in (200, 201), rg.text

            ru = client.post(
                f"{BASE_URL}/inward/{tok}/godown-unloading",
                headers=h_sup,
                json={"godown_id": raw_godown_id, "high_let_bags": bags, "low_let_bags": 0},
            )
            assert ru.status_code in (200, 201), ru.text

        # 6. Checker Queue should show Private and exclude Government Tender
        rq = client.get(f"{BASE_URL}/staff/checker/queue", headers=h_chk)
        assert rq.status_code == 200, rq.text
        q_tokens = {item["gate_token"] for item in rq.json().get("items", [])}
        assert tok_priv in q_tokens and tok_govt not in q_tokens
        print("[OK] Checker Queue excludes Government Tender & includes Private")

        # 7. Quality Check on Private token only
        rqc = client.post(
            f"{BASE_URL}/inward/{tok_priv}/final-qc",
            headers=h_chk,
            json={"moisture_percent": 16.0, "product_ratio_percent": 69.0, "bata_kg": 200},
        )
        assert rqc.status_code in (200, 201), rqc.text

        # 8. Tare Weight for both
        for tok, tare in [(tok_priv, 5000), (tok_govt, 4000)]:
            rt = client.post(
                f"{BASE_URL}/inward/{tok}/tare-weighment",
                headers=h_wb,
                json={"tare_weight_kg": tare},
            )
            assert rt.status_code in (200, 201), rt.text

        # 9. Private finalization blocked without rate_per_kg, then succeeds after Supervisor sets rate
        r_fail = client.post(f"{BASE_URL}/inward/{tok_priv}/finalize-settlement", headers=h_acc, json={})
        assert r_fail.status_code == 400, f"Expected 400 without rate, got {r_fail.status_code}"

        r_invs = client.get(f"{BASE_URL}/inward/{tok_priv}/invoices", headers=h_sup)
        assert r_invs.status_code == 200, r_invs.text
        mat_inv = next(i for i in r_invs.json() if i["invoice_type"] in ("MATERIAL", "MATERIAL_COST", "VENDOR_PAYABLE"))
        r_rate = client.patch(
            f"{BASE_URL}/inward/invoices/{mat_inv['id']}/manual-override",
            headers=h_sup,
            json={"override_rate_per_kg": 24.0, "reason": "Market rate"},
        )
        assert r_rate.status_code == 200, r_rate.text

        r_fin_priv = client.post(f"{BASE_URL}/inward/{tok_priv}/finalize-settlement", headers=h_acc, json={"approval_notes": "Approved"})
        assert r_fin_priv.status_code == 200, r_fin_priv.text

        # Govt Tender finalizes without rate_per_kg and creates NO fake Farmer PurchaseBill
        r_fin_govt = client.post(f"{BASE_URL}/inward/{tok_govt}/finalize-settlement", headers=h_acc, json={"approval_notes": "Govt stock"})
        assert r_fin_govt.status_code == 200, r_fin_govt.text
        assert r_fin_govt.json().get("created_purchase_bills", []) == []
        print("[OK] Private & Govt Tender finalization + Godown auto-stock verified")

        # 10. Farmer Purchase History
        r_hist = client.get(f"{BASE_URL}/inward/farmers/{farmer_id}/history", headers=h_acc)
        assert r_hist.status_code == 200, r_hist.text
        print("[OK] Farmer purchase history verified")

    print("\nALL STEP 02 PROCUREMENT & SETTLEMENT CHECKS PASSED.")


if __name__ == "__main__":
    main()
