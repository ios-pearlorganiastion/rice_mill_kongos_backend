import json

collection = {
    "info": {
        "_postman_id": "inward-settlement-collection-2026",
        "name": "Kongos Rice Mill - Inward Processing & Settlement API (14 Endpoints)",
        "description": "Production-ready Postman collection for the Inward Workflow (Government Tender & Private Vendor channels). Features labor rates, godown unloading labor invoice, tare weighment, quality check with manual bata, shortage alert, and Accounts manual invoice override.",
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"
    },
    "variable": [
        {"key": "base_url", "value": "http://localhost:8000", "type": "string"},
        {"key": "token_admin", "value": "{{access_token}}", "type": "string"},
        {"key": "token_supervisor", "value": "{{access_token}}", "type": "string"},
        {"key": "token_weighbridge", "value": "{{access_token}}", "type": "string"},
        {"key": "token_checker", "value": "{{access_token}}", "type": "string"},
        {"key": "token_accounts", "value": "{{access_token}}", "type": "string"},
        {"key": "inward_token", "value": "INW-GOVT-001", "type": "string"},
        {"key": "invoice_id", "value": "1", "type": "string"}
    ],
    "item": [
        {
            "name": "1. Labor Rates Setup",
            "item": [
                {
                    "name": "GET Current Labor Rates",
                    "request": {
                        "method": "GET",
                        "header": [{"key": "Authorization", "value": "Bearer {{token_supervisor}}", "type": "text"}],
                        "url": {"raw": "{{base_url}}/inward/rates/labor", "host": ["{{base_url}}"], "path": ["inward", "rates", "labor"]}
                    }
                },
                {
                    "name": "PUT Update Labor Rates (Owner, Supervisor, Accounts)",
                    "request": {
                        "method": "PUT",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_accounts}}", "type": "text"},
                            {"key": "Content-Type", "value": "application/json", "type": "text"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({"high_let_rate": 15.00, "low_let_rate": 5.00, "remarks": "Standard seasonal rates"}, indent=2)
                        },
                        "url": {"raw": "{{base_url}}/inward/rates/labor", "host": ["{{base_url}}"], "path": ["inward", "rates", "labor"]}
                    }
                }
            ]
        },
        {
            "name": "2. Godown Unloading & Labor Invoice 1",
            "item": [
                {
                    "name": "POST Submit Bag Counts & Generate Invoice 1",
                    "request": {
                        "method": "POST",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_supervisor}}", "type": "text"},
                            {"key": "Content-Type", "value": "application/json", "type": "text"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({
                                "high_let_bags": 150,
                                "low_let_bags": 50,
                                "godown_number": "Godown-East-2",
                                "supervisor_notes": "Unloaded cleanly on pallets"
                            }, indent=2)
                        },
                        "url": {"raw": "{{base_url}}/inward/{{inward_token}}/godown-unloading", "host": ["{{base_url}}"], "path": ["inward", "{{inward_token}}", "godown-unloading"]}
                    }
                },
                {
                    "name": "GET Godown Unloading Details",
                    "request": {
                        "method": "GET",
                        "header": [{"key": "Authorization", "value": "Bearer {{token_supervisor}}", "type": "text"}],
                        "url": {"raw": "{{base_url}}/inward/{{inward_token}}/godown-unloading", "host": ["{{base_url}}"], "path": ["inward", "{{inward_token}}", "godown-unloading"]}
                    }
                }
            ]
        },
        {
            "name": "3. Quality Inspection & Bata Katauti (Private Vendor)",
            "item": [
                {
                    "name": "POST Initial QC & Bata 1 (Loaded Truck)",
                    "request": {
                        "method": "POST",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_checker}}", "type": "text"},
                            {"key": "Content-Type", "value": "application/json", "type": "text"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({
                                "moisture_percent": 17.50,
                                "product_ratio_percent": 68.25,
                                "bata_kg": 150.00,
                                "remarks": "Top layer sample"
                            }, indent=2)
                        },
                        "url": {"raw": "{{base_url}}/inward/{{inward_token}}/initial-qc", "host": ["{{base_url}}"], "path": ["inward", "{{inward_token}}", "initial-qc"]}
                    }
                },
                {
                    "name": "POST Final QC & Bata 2 (Post-Unloading)",
                    "request": {
                        "method": "POST",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_checker}}", "type": "text"},
                            {"key": "Content-Type", "value": "application/json", "type": "text"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({
                                "moisture_percent": 17.10,
                                "product_ratio_percent": 68.75,
                                "bata_kg": 100.00,
                                "remarks": "Bottom layer sample post-unloading"
                            }, indent=2)
                        },
                        "url": {"raw": "{{base_url}}/inward/{{inward_token}}/final-qc", "host": ["{{base_url}}"], "path": ["inward", "{{inward_token}}", "final-qc"]}
                    }
                },
                {
                    "name": "GET Quality Summary & Display Averages",
                    "request": {
                        "method": "GET",
                        "header": [{"key": "Authorization", "value": "Bearer {{token_checker}}", "type": "text"}],
                        "url": {"raw": "{{base_url}}/inward/{{inward_token}}/qc-summary", "host": ["{{base_url}}"], "path": ["inward", "{{inward_token}}", "qc-summary"]}
                    }
                }
            ]
        },
        {
            "name": "4. Weighbridge Tare Weighment",
            "item": [
                {
                    "name": "POST Record Empty Truck Tare Weight & Generate Invoice 2",
                    "request": {
                        "method": "POST",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_weighbridge}}", "type": "text"},
                            {"key": "Content-Type", "value": "application/json", "type": "text"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({
                                "tare_weight_kg": 12000.00,
                                "manual_override": False,
                                "operator_remarks": "Empty truck clean"
                            }, indent=2)
                        },
                        "url": {"raw": "{{base_url}}/inward/{{inward_token}}/tare-weighment", "host": ["{{base_url}}"], "path": ["inward", "{{inward_token}}", "tare-weighment"]}
                    }
                }
            ]
        },
        {
            "name": "5. Invoicing, Shortage Alerts & Accounts Override",
            "item": [
                {
                    "name": "GET Govt Tender Shortage Check (Visual Alert)",
                    "request": {
                        "method": "GET",
                        "header": [{"key": "Authorization", "value": "Bearer {{token_accounts}}", "type": "text"}],
                        "url": {"raw": "{{base_url}}/inward/{{inward_token}}/shortage-check", "host": ["{{base_url}}"], "path": ["inward", "{{inward_token}}", "shortage-check"]}
                    }
                },
                {
                    "name": "GET Inward Invoices Overview (Both Invoice 1 & 2)",
                    "request": {
                        "method": "GET",
                        "header": [{"key": "Authorization", "value": "Bearer {{token_accounts}}", "type": "text"}],
                        "url": {"raw": "{{base_url}}/inward/{{inward_token}}/invoices", "host": ["{{base_url}}"], "path": ["inward", "{{inward_token}}", "invoices"]}
                    }
                },
                {
                    "name": "GET Single Invoice Details by ID",
                    "request": {
                        "method": "GET",
                        "header": [{"key": "Authorization", "value": "Bearer {{token_accounts}}", "type": "text"}],
                        "url": {"raw": "{{base_url}}/inward/invoices/{{invoice_id}}", "host": ["{{base_url}}"], "path": ["inward", "invoices", "{{invoice_id}}"]}
                    }
                },
                {
                    "name": "PATCH Accounts Manual Invoice Override",
                    "request": {
                        "method": "PATCH",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_accounts}}", "type": "text"},
                            {"key": "Content-Type", "value": "application/json", "type": "text"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({
                                "override_net_weight_kg": 29800.00,
                                "override_total_amount": 655600.00,
                                "adjustment_reason": "Approved 200 kg standard shrinkage adjustment"
                            }, indent=2)
                        },
                        "url": {"raw": "{{base_url}}/inward/invoices/{{invoice_id}}/manual-override", "host": ["{{base_url}}"], "path": ["inward", "invoices", "{{invoice_id}}", "manual-override"]}
                    }
                },
                {
                    "name": "POST Finalize Inward Settlement & Approve Payment",
                    "request": {
                        "method": "POST",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_accounts}}", "type": "text"},
                            {"key": "Content-Type", "value": "application/json", "type": "text"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({
                                "approval_notes": "Payment released via NEFT/RTGS",
                                "payment_mode": "NEFT"
                            }, indent=2)
                        },
                        "url": {"raw": "{{base_url}}/inward/{{inward_token}}/finalize-settlement", "host": ["{{base_url}}"], "path": ["inward", "{{inward_token}}", "finalize-settlement"]}
                    }
                },
                {
                    "name": "GET List All Invoices (Search & Filters)",
                    "request": {
                        "method": "GET",
                        "header": [{"key": "Authorization", "value": "Bearer {{token_accounts}}", "type": "text"}],
                        "url": {
                            "raw": "{{base_url}}/inward/invoices/all?status=DRAFT_EDITABLE&limit=50",
                            "host": ["{{base_url}}"],
                            "path": ["inward", "invoices", "all"],
                            "query": [
                                {"key": "status", "value": "DRAFT_EDITABLE"},
                                {"key": "limit", "value": "50"}
                            ]
                        }
                    }
                }
            ]
        }
    ]
}

with open("postman_inward_collection.json", "w", encoding="utf-8") as f:
    json.dump(collection, f, indent=2)

print("Successfully generated postman_inward_collection.json with 14 endpoints!")
