import json
import os


def url_obj(path_parts, query=None):
    raw_path = "/".join(path_parts)
    raw = f"{{{{base_url}}}}/{raw_path}"
    obj = {
        "raw": raw,
        "host": ["{{base_url}}"],
        "path": path_parts,
    }
    if query:
        active_qs = "&".join(f"{q['key']}={q['value']}" for q in query if not q.get("disabled"))
        if active_qs:
            obj["raw"] = f"{raw}?{active_qs}"
        obj["query"] = query
    return obj


def json_request(name, method, path_parts, body=None, query=None, description=""):
    headers = [{"key": "Authorization", "value": "Bearer {{access_token}}", "type": "text"}]
    req = {
        "method": method,
        "header": headers,
        "url": url_obj(path_parts, query=query),
        "description": description,
    }
    if body is not None:
        headers.append({"key": "Content-Type", "value": "application/json", "type": "text"})
        req["body"] = {
            "mode": "raw",
            "raw": json.dumps(body, indent=2),
            "options": {"raw": {"language": "json"}},
        }
    return {"name": name, "request": req}


def formdata_request(name, method, path_parts, formdata, description=""):
    return {
        "name": name,
        "request": {
            "method": method,
            "header": [{"key": "Authorization", "value": "Bearer {{access_token}}", "type": "text"}],
            "body": {
                "mode": "formdata",
                "formdata": formdata,
            },
            "url": url_obj(path_parts),
            "description": description,
        },
    }


collection = {
    "info": {
        "_postman_id": "kongos-crm-post-gateguard-and-attendance-2026",
        "name": "Kongos Rice Mill CRM - Post-GateGuard & Today Attendance APIs",
        "description": (
            "Focused Postman Collection covering ONLY the APIs built after Gate Guard CRUD (Dec 1 afternoon) "
            "through Today's Attendance & Cloudinary Selfie/GPS Upgrade (Dec 2, 2026):\n"
            "1. Supervisor Operational Dashboard\n"
            "2. Inward Settlement & Godown Unloading Token Dropdowns\n"
            "3. Attendance: 12 AM IST Cycle, Shift-Free Mode, Live Selfie & GPS (Cloudinary)"
        ),
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
    },
    "variable": [
        {"key": "base_url", "value": "http://localhost:8000", "type": "string"},
        {"key": "access_token", "value": "", "type": "string"},
        {"key": "target_date", "value": "2026-12-02", "type": "string"},
        {"key": "latitude", "value": "28.613939", "type": "string"},
        {"key": "longitude", "value": "77.209021", "type": "string"},
    ],
    "item": [
        {
            "name": "1. Supervisor Dashboard (Dec 1 - After Gate Guard CRUD)",
            "item": [
                json_request(
                    "GET Supervisor Operational Dashboard",
                    "GET",
                    ["staff", "supervisor", "dashboard"],
                    query=[{"key": "date", "value": "{{target_date}}", "description": "Optional YYYY-MM-DD (defaults to today UTC)"}],
                    description="Returns total & daily counts across Weighbridge records, Gate Guard entries, and Supervisor Mandi updates plus pending queues.",
                ),
                json_request(
                    "GET Supervisor Inward Dashboard (Workflow Alias)",
                    "GET",
                    ["supervisor", "inward", "dashboard"],
                    query=[{"key": "date", "value": "{{target_date}}", "description": "Optional YYYY-MM-DD (defaults to today UTC)"}],
                    description="Workflow alias for Supervisor Operational Dashboard.",
                ),
            ],
        },
        {
            "name": "2. Inward Settlement & Godown Unloading Token Dropdowns (Dec 1)",
            "item": [
                json_request(
                    "GET All Inward Tokens & Vehicles (Settlement Dropdown)",
                    "GET",
                    ["inward", "tokens"],
                    query=[
                        {"key": "search", "value": "", "disabled": True},
                        {"key": "status", "value": "", "disabled": True},
                        {"key": "pending_unloading_only", "value": "false"},
                        {"key": "include_cancelled", "value": "false"},
                        {"key": "skip", "value": "0"},
                        {"key": "limit", "value": "100"},
                    ],
                    description="Returns all entered gate_tokens and vehicle numbers for the Inward Settlement & Unloading selector.",
                ),
                json_request(
                    "GET Godown Unloading Pending Tokens (Dropdown)",
                    "GET",
                    ["inward", "godown-unloading", "tokens"],
                    query=[
                        {"key": "search", "value": "", "disabled": True},
                        {"key": "status", "value": "", "disabled": True},
                        {"key": "pending_unloading_only", "value": "true"},
                        {"key": "include_cancelled", "value": "false"},
                        {"key": "skip", "value": "0"},
                        {"key": "limit", "value": "100"},
                    ],
                    description="Godown Unloading section dropdown returning gate_tokens & vehicles awaiting unloading.",
                ),
            ],
        },
        {
            "name": "3. Attendance - 12 AM IST Shift-Free & Cloudinary Selfie + GPS (Dec 2)",
            "item": [
                json_request(
                    "GET Any-Role Attendance Dashboard (12 AM IST + Cloudinary Selfie + GPS)",
                    "GET",
                    ["attendance", "dashboard"],
                    description=(
                        "Works for ANY logged-in role. Resets daily at 12:00 AM IST (Midnight), runs Shift-Free by default, "
                        "auto-closes stale prior-day ON_DUTY sessions as INCOMPLETE, returns punch_in_selfie_url, "
                        "punch_out_selfie_url, punch_in_location, punch_out_location, and live working hours."
                    ),
                ),
                json_request(
                    "GET My Duty Status (Alias)",
                    "GET",
                    ["attendance", "my-status"],
                    description="Returns today's duty status, Cloudinary selfie URLs, GPS locations, and live working timer.",
                ),
                formdata_request(
                    "POST Selfie + GPS Punch In (Uploads to Cloudinary)",
                    "POST",
                    ["attendance", "selfie", "punch-in"],
                    formdata=[
                        {
                            "key": "selfie",
                            "type": "file",
                            "src": "",
                            "description": "Live selfie image (JPG, PNG, or WEBP, max 2 MB)",
                        },
                        {"key": "latitude", "value": "{{latitude}}", "type": "text"},
                        {"key": "longitude", "value": "{{longitude}}", "type": "text"},
                        {"key": "accuracy_meters", "value": "12.5", "type": "text"},
                        {"key": "location_address", "value": "Kongos Rice Mill Main Gate", "type": "text"},
                        {"key": "device_meta", "value": "Chrome/Mobile", "type": "text"},
                    ],
                    description="Marks Punch In using server IST date & time, uploads selfie to Cloudinary, saves GPS location, and updates /attendance/dashboard.",
                ),
                formdata_request(
                    "POST Selfie + GPS Punch Out (Uploads to Cloudinary)",
                    "POST",
                    ["attendance", "selfie", "punch-out"],
                    formdata=[
                        {
                            "key": "selfie",
                            "type": "file",
                            "src": "",
                            "description": "Live exit selfie image (JPG, PNG, or WEBP, max 2 MB)",
                        },
                        {"key": "latitude", "value": "28.614010", "type": "text"},
                        {"key": "longitude", "value": "77.209150", "type": "text"},
                        {"key": "accuracy_meters", "value": "10.0", "type": "text"},
                        {"key": "location_address", "value": "Kongos Rice Mill Exit Gate", "type": "text"},
                        {"key": "device_meta", "value": "Chrome/Mobile", "type": "text"},
                    ],
                    description="Marks Punch Out using server IST date & time, uploads exit selfie to Cloudinary, saves exit GPS location, and freezes daily working hours.",
                ),
                json_request(
                    "POST Button Punch In (12 AM IST & Shift-Free JSON)",
                    "POST",
                    ["attendance", "punch-in"],
                    body={"method": "SELF_BUTTON", "device_meta": "Web Browser"},
                    description="Direct one-tap JSON Punch In without selfie (auto-closes stale prior-day ON_DUTY sessions).",
                ),
                json_request(
                    "POST Button Punch Out (Shift-Free JSON)",
                    "POST",
                    ["attendance", "punch-out"],
                    body={"method": "SELF_BUTTON", "device_meta": "Web Browser"},
                    description="Direct one-tap JSON Punch Out without selfie (preserves exact worked hours in shift-free mode).",
                ),
                json_request(
                    "GET My Attendance History (Cloudinary Selfies & GPS Maps)",
                    "GET",
                    ["attendance", "my-history"],
                    query=[{"key": "skip", "value": "0"}, {"key": "limit", "value": "30"}],
                    description="Personal attendance logs including Cloudinary punch_in_selfie_url, punch_out_selfie_url, and GPS map URLs.",
                ),
                json_request(
                    "GET My Monthly Summary (Calendar Days & Shift-Free)",
                    "GET",
                    ["attendance", "my-summary"],
                    query=[
                        {"key": "month", "value": "12", "disabled": True},
                        {"key": "year", "value": "2026", "disabled": True},
                    ],
                    description="Monthly attendance summary with real calendar days (e.g. 31 for Dec) and 0 false late arrivals in shift-free mode.",
                ),
                json_request(
                    "GET HR Live Attendance Dashboard (IST Cycle Date)",
                    "GET",
                    ["attendance", "hr", "dashboard"],
                    query=[{"key": "target_date", "value": "{{target_date}}"}],
                    description="HR Live Dashboard using IST midnight cycle date.",
                ),
                json_request(
                    "GET HR Staff Attendance Records (Selfies & GPS)",
                    "GET",
                    ["attendance", "hr", "records"],
                    query=[
                        {"key": "date", "value": "{{target_date}}"},
                        {"key": "method", "value": "SELFIE_GPS", "disabled": True},
                        {"key": "skip", "value": "0"},
                        {"key": "limit", "value": "50"},
                    ],
                    description="HR search/filter logs showing Cloudinary selfie URLs and GPS locations per record.",
                ),
            ],
        },
    ],
}


output_path = os.path.abspath(
    os.path.join(
        os.path.dirname(__file__),
        "..",
        "Kongos_Rice_Mill_CRM_-_Post_GateGuard_&_Selfie_Attendance.postman_collection.json",
    )
)
with open(output_path, "w", encoding="utf-8") as f:
    json.dump(collection, f, indent=2)

total_requests = sum(len(folder["item"]) for folder in collection["item"])
print(f"Generated {output_path} with {len(collection['item'])} folders and {total_requests} endpoints!")
