import json
import os

collection = {
    "info": {
        "_postman_id": "a90b6510-189f-4318-a621-e37452d9a101",
        "name": "Kongos Rice Mill CRM - Appointments & Meetings Module (12 Endpoints)",
        "description": "Production Postman collection for the Appointments & Meetings Module in Kongos Rice Mill CRM. Features 24-hour dynamic slot booking (Phone Call, Video Call, In-Person), 1-Click Reschedule with Two-Way Admin Confirmation, Admin busy slot blocking, and meeting status lifecycle management.",
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"
    },
    "item": [
        {
            "name": "0. Authentication Helpers",
            "item": [
                {
                    "name": "1. Login as Staff (Gate Guard / Supervisor)",
                    "event": [
                        {
                            "listen": "test",
                            "script": {
                                "exec": [
                                    "var jsonData = pm.response.json();",
                                    "if (jsonData.access_token) {",
                                    "    pm.collectionVariables.set('token_staff', jsonData.access_token);",
                                    "    console.log('Staff token saved to token_staff');",
                                    "}"
                                ],
                                "type": "text/javascript"
                            }
                        }
                    ],
                    "request": {
                        "method": "POST",
                        "header": [
                            {"key": "Content-Type", "value": "application/json"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({
                                "email": "gaurav-saini@pearlorganisation.com",
                                "password": "123456789"
                            }, indent=2)
                        },
                        "url": {
                            "raw": "{{base_url}}/auth/login",
                            "host": ["{{base_url}}"],
                            "path": ["auth", "login"]
                        }
                    }
                },
                {
                    "name": "2. Login as Admin / Owner",
                    "event": [
                        {
                            "listen": "test",
                            "script": {
                                "exec": [
                                    "var jsonData = pm.response.json();",
                                    "if (jsonData.access_token) {",
                                    "    pm.collectionVariables.set('token_admin', jsonData.access_token);",
                                    "    console.log('Admin token saved to token_admin');",
                                    "}"
                                ],
                                "type": "text/javascript"
                            }
                        }
                    ],
                    "request": {
                        "method": "POST",
                        "header": [
                            {"key": "Content-Type", "value": "application/json"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({
                                "email": "admin@kongosrice.com",
                                "password": "Admin@123"
                            }, indent=2)
                        },
                        "url": {
                            "raw": "{{base_url}}/auth/login",
                            "host": ["{{base_url}}"],
                            "path": ["auth", "login"]
                        }
                    }
                }
            ]
        },
        {
            "name": "1. Staff Appointments & Slot Availability",
            "item": [
                {
                    "name": "1. GET Available Slots (24 Hours)",
                    "request": {
                        "method": "GET",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_staff}}"}
                        ],
                        "url": {
                            "raw": "{{base_url}}/appointments/available-slots?date={{meeting_date}}&slot_minutes=30",
                            "host": ["{{base_url}}"],
                            "path": ["appointments", "available-slots"],
                            "query": [
                                {"key": "date", "value": "{{meeting_date}}", "description": "Date to check slots (YYYY-MM-DD)"},
                                {"key": "slot_minutes", "value": "30", "description": "Slot interval in minutes (default: 30)"}
                            ]
                        }
                    }
                },
                {
                    "name": "2. POST Book an Appointment (Staff)",
                    "event": [
                        {
                            "listen": "test",
                            "script": {
                                "exec": [
                                    "var jsonData = pm.response.json();",
                                    "if (jsonData.id) {",
                                    "    pm.collectionVariables.set('appointment_id', jsonData.id);",
                                    "    console.log('Booked appointment ID saved:', jsonData.id);",
                                    "}"
                                ],
                                "type": "text/javascript"
                            }
                        }
                    ],
                    "request": {
                        "method": "POST",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_staff}}"},
                            {"key": "Content-Type", "value": "application/json"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({
                                "meeting_date": "2026-11-30",
                                "start_time": "10:00:00",
                                "end_time": "10:30:00",
                                "appointment_type": "in_person",
                                "purpose": "Discussion regarding new gate inward barcode scanners"
                            }, indent=2)
                        },
                        "url": {
                            "raw": "{{base_url}}/appointments/book",
                            "host": ["{{base_url}}"],
                            "path": ["appointments", "book"]
                        }
                    }
                },
                {
                    "name": "3. GET My Booked Appointments",
                    "request": {
                        "method": "GET",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_staff}}"}
                        ],
                        "url": {
                            "raw": "{{base_url}}/appointments/my-appointments",
                            "host": ["{{base_url}}"],
                            "path": ["appointments", "my-appointments"]
                        }
                    }
                },
                {
                    "name": "4. POST 1-Click Reschedule Request (Staff)",
                    "request": {
                        "method": "POST",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_staff}}"},
                            {"key": "Content-Type", "value": "application/json"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({
                                "new_meeting_date": "2026-12-01",
                                "new_start_time": "14:00:00",
                                "new_end_time": "14:30:00",
                                "reason": "Gate shift handover running late, requesting afternoon slot"
                            }, indent=2)
                        },
                        "url": {
                            "raw": "{{base_url}}/appointments/{{appointment_id}}/reschedule",
                            "host": ["{{base_url}}"],
                            "path": ["appointments", "{{appointment_id}}", "reschedule"]
                        }
                    }
                },
                {
                    "name": "5. PATCH Cancel My Appointment (Staff)",
                    "request": {
                        "method": "PATCH",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_staff}}"},
                            {"key": "Content-Type", "value": "application/json"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({
                                "reason": "Issue resolved with supervisor, cancellation requested"
                            }, indent=2)
                        },
                        "url": {
                            "raw": "{{base_url}}/appointments/{{appointment_id}}/cancel",
                            "host": ["{{base_url}}"],
                            "path": ["appointments", "{{appointment_id}}", "cancel"]
                        }
                    }
                }
            ]
        },
        {
            "name": "2. Admin Controls & Reschedule Approval",
            "item": [
                {
                    "name": "1. GET Admin View Pending Reschedule Requests",
                    "request": {
                        "method": "GET",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_admin}}"}
                        ],
                        "url": {
                            "raw": "{{base_url}}/appointments/admin/pending-reschedules",
                            "host": ["{{base_url}}"],
                            "path": ["appointments", "admin", "pending-reschedules"]
                        }
                    }
                },
                {
                    "name": "2. POST Admin Review Reschedule Request (Approve or Reject)",
                    "request": {
                        "method": "POST",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_admin}}"},
                            {"key": "Content-Type", "value": "application/json"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({
                                "action": "APPROVE",
                                "notes": "Approved by Owner. Meeting moved to new afternoon slot."
                            }, indent=2)
                        },
                        "url": {
                            "raw": "{{base_url}}/appointments/admin/{{appointment_id}}/review-reschedule",
                            "host": ["{{base_url}}"],
                            "path": ["appointments", "admin", "{{appointment_id}}", "review-reschedule"]
                        }
                    }
                },
                {
                    "name": "3. POST Admin Direct 1-Click Reschedule (Instant Move)",
                    "request": {
                        "method": "POST",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_admin}}"},
                            {"key": "Content-Type", "value": "application/json"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({
                                "new_meeting_date": "2026-12-01",
                                "new_start_time": "16:00:00",
                                "new_end_time": "16:30:00",
                                "reason": "Direct administrative move by Mill Owner"
                            }, indent=2)
                        },
                        "url": {
                            "raw": "{{base_url}}/appointments/{{appointment_id}}/reschedule",
                            "host": ["{{base_url}}"],
                            "path": ["appointments", "{{appointment_id}}", "reschedule"]
                        }
                    }
                },
                {
                    "name": "4. GET Admin List All Staff Appointments (Master Roster)",
                    "request": {
                        "method": "GET",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_admin}}"}
                        ],
                        "url": {
                            "raw": "{{base_url}}/appointments/admin/all?from_date=2026-11-28&to_date=2026-12-05",
                            "host": ["{{base_url}}"],
                            "path": ["appointments", "admin", "all"],
                            "query": [
                                {"key": "from_date", "value": "2026-11-28"},
                                {"key": "to_date", "value": "2026-12-05"},
                                {"key": "status", "value": "SCHEDULED", "disabled": True},
                                {"key": "staff_role", "value": "gate_guard", "disabled": True}
                            ]
                        }
                    }
                },
                {
                    "name": "5. POST Admin Block Time Window (Mark Busy)",
                    "request": {
                        "method": "POST",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_admin}}"},
                            {"key": "Content-Type", "value": "application/json"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({
                                "meeting_date": "2026-12-01",
                                "start_time": "11:00:00",
                                "end_time": "13:00:00",
                                "reason": "Mandi Association Board Meeting"
                            }, indent=2)
                        },
                        "url": {
                            "raw": "{{base_url}}/appointments/admin/block-slot",
                            "host": ["{{base_url}}"],
                            "path": ["appointments", "admin", "block-slot"]
                        }
                    }
                },
                {
                    "name": "6. PATCH Admin Cancel Staff Appointment",
                    "request": {
                        "method": "PATCH",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_admin}}"},
                            {"key": "Content-Type", "value": "application/json"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({
                                "reason": "Cancelled due to emergency plant maintenance"
                            }, indent=2)
                        },
                        "url": {
                            "raw": "{{base_url}}/appointments/admin/{{appointment_id}}/cancel",
                            "host": ["{{base_url}}"],
                            "path": ["appointments", "admin", "{{appointment_id}}", "cancel"]
                        }
                    }
                },
                {
                    "name": "7. PATCH Admin Update Status (Mark Completed)",
                    "request": {
                        "method": "PATCH",
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{token_admin}}"},
                            {"key": "Content-Type", "value": "application/json"}
                        ],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps({
                                "status": "COMPLETED"
                            }, indent=2)
                        },
                        "url": {
                            "raw": "{{base_url}}/appointments/admin/{{appointment_id}}/status",
                            "host": ["{{base_url}}"],
                            "path": ["appointments", "admin", "{{appointment_id}}", "status"]
                        }
                    }
                }
            ]
        }
    ],
    "variable": [
        {"key": "base_url", "value": "http://localhost:8000"},
        {"key": "token_staff", "value": ""},
        {"key": "token_admin", "value": ""},
        {"key": "meeting_date", "value": "2026-11-30"},
        {"key": "appointment_id", "value": "1"}
    ]
}

output_path = os.path.join(os.path.dirname(__file__), "..", "Kongos_Rice_Mill_CRM_-_Appointments_&_Meetings_Module.postman_collection.json")
with open(output_path, "w", encoding="utf-8") as f:
    json.dump(collection, f, indent=2)

print(f"Collection successfully created at: {os.path.abspath(output_path)}")
