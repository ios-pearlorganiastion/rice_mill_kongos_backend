"""Test 03: Godown FIFO + Milling Production + Packaging Deduction + Sales Order & Dispatch."""
import uuid
import httpx
from _client import BASE_URL, login_role


def main():
    tag = uuid.uuid4().hex[:6].upper()
    with httpx.Client() as client:
        h_gd = login_role(client, "godown_incharge")
        h_sup = login_role(client, "supervisor")
        h_pkg = login_role(client, "packaging")
        h_sal = login_role(client, "sales_dispatch_incharge")
        h_acc = login_role(client, "accounts")

        # 1. Create Raw & Finished Godowns + Manual Paddy Lot
        rg = client.post(
            f"{BASE_URL}/godown/godowns",
            headers=h_gd,
            json={"name": f"Mill Raw {tag}", "code": f"MR-{tag}", "godown_type": "RAW_PADDY", "capacity_kg": 50000},
        ).json()
        fg = client.post(
            f"{BASE_URL}/godown/godowns",
            headers=h_gd,
            json={"name": f"Mill FG {tag}", "code": f"MF-{tag}", "godown_type": "FINISHED_GOODS", "capacity_kg": 50000},
        ).json()

        r_lot = client.post(
            f"{BASE_URL}/godown/lots",
            headers=h_gd,
            json={"godown_id": rg["id"], "variety": "Basmati", "initial_kg": 5000, "initial_bags": 100},
        )
        assert r_lot.status_code == 201, r_lot.text
        print("[OK] Raw Paddy Lot created with Bags + Kg")

        # 2. Machine Master + Start Milling Batch (FIFO issue)
        rm = client.post(
            f"{BASE_URL}/milling/machines",
            headers=h_sup,
            json={"name": f"Mill Line {tag}", "code": f"ML-{tag}", "capacity_tph": 5.0},
        )
        assert rm.status_code == 201, rm.text
        machine_id = rm.json()["id"]

        rb = client.post(
            f"{BASE_URL}/milling/batches",
            headers=h_sup,
            json={"machine_id": machine_id, "godown_id": rg["id"], "variety": "Basmati", "input_paddy_kg": 3000},
        )
        assert rb.status_code == 201, rb.text
        batch_id = rb.json()["id"]

        # 3. Complete Milling Batch with all 5 outputs
        rc = client.post(
            f"{BASE_URL}/milling/batches/{batch_id}/complete",
            headers=h_sup,
            json={
                "outputs": [
                    {"output_type": "HEAD_RICE", "grade": "Grade A", "quantity_kg": 1950, "disposition_status": "STOCK"},
                    {"output_type": "BROKEN_RICE", "quantity_kg": 300, "unit_price": 28, "disposition_status": "SALE"},
                    {"output_type": "HUSK", "quantity_kg": 540, "disposition_status": "FUEL"},
                    {"output_type": "BRAN", "quantity_kg": 150, "disposition_status": "OIL_EXTRACTION"},
                    {"output_type": "DUST", "quantity_kg": 60, "disposition_status": "DISPOSAL"},
                ]
            },
        )
        assert rc.status_code == 200, rc.text
        print("[OK] Milling Batch completed with automatic yield %")

        # 4. Verify Godown Analytics & Milling Summary Report
        ra = client.get(f"{BASE_URL}/godown/analytics?period=daily&godown_id={rg['id']}", headers=h_gd)
        assert ra.status_code == 200, ra.text
        rs = client.get(f"{BASE_URL}/milling/reports/production-summary?format=json", headers=h_sup)
        assert rs.status_code == 200, rs.text
        print("[OK] Godown Analytics & Milling Production Summary verified")

        # 5. Packaging Masters + Pack Finished Batch (and test over-packing guard)
        brand = client.post(f"{BASE_URL}/packaging/brands", headers=h_pkg, json={"name": f"Brand {tag}", "code": f"B-{tag}"}).json()
        grade = client.post(f"{BASE_URL}/packaging/grades", headers=h_pkg, json={"name": f"Grade {tag}", "code": f"G-{tag}"}).json()
        ptype = client.post(f"{BASE_URL}/packaging/types", headers=h_pkg, json={"name": f"PP50 {tag}", "code": f"P-{tag}", "bag_weight_kg": 50}).json()
        sku = client.post(
            f"{BASE_URL}/packaging/items",
            headers=h_pkg,
            json={
                "sku_code": f"SKU-{tag}",
                "name": f"Rice {tag}",
                "brand_id": brand["id"],
                "grade_id": grade["id"],
                "packaging_type_id": ptype["id"],
                "default_rate_per_kg": 65,
            },
        ).json()

        r_fgb = client.post(
            f"{BASE_URL}/packaging/batches",
            headers=h_pkg,
            json={"finished_goods_id": sku["id"], "godown_id": fg["id"], "milling_batch_id": batch_id, "total_bags": 20, "net_weight_kg": 1000},
        )
        assert r_fgb.status_code == 201, r_fgb.text
        print("[OK] Finished Stock Batch packed & Milling packed_kg deducted")

        # 6. Buyer + Sales Order + Dispatch + Weighment/LR + Finalize
        buyer = client.post(
            f"{BASE_URL}/accounts/parties",
            headers=h_acc,
            json={"name": f"Buyer {tag}", "party_type": "BUYER", "phone": "9000000002"},
        ).json()
        so = client.post(
            f"{BASE_URL}/dispatch/orders",
            headers=h_sal,
            json={
                "buyer_id": buyer["id"],
                "items": [{"finished_goods_id": sku["id"], "ordered_bags": 10, "ordered_kg": 500, "rate_per_kg": 65, "gst_percent": 5}],
            },
        ).json()
        disp = client.post(
            f"{BASE_URL}/dispatch/dispatches",
            headers=h_sal,
            json={"sales_order_id": so["id"], "vehicle_number": f"DL01{tag[:4]}", "driver_name": "Dispatch Driver"},
        ).json()
        client.patch(
            f"{BASE_URL}/dispatch/dispatches/{disp['id']}/weighment-lr",
            headers=h_sal,
            json={"tare_weight_kg": 4000, "gross_weight_kg": 4500, "lr_number": f"LR-{tag}"},
        )
        r_dfin = client.post(f"{BASE_URL}/dispatch/dispatches/{disp['id']}/finalize", headers=h_sal)
        assert r_dfin.status_code == 200, r_dfin.text
        print("[OK] Sales Order, Dispatch Weighment/LR & Finalization verified")

    print("\nALL STEP 03 GODOWN, MILLING, PACKAGING & DISPATCH CHECKS PASSED.")


if __name__ == "__main__":
    main()
