# Backend Changelog & Frontend Integration Guide (DOC.md)

**Project**: Kongos Rice Mill CRM Backend (`FastAPI`, `PostgreSQL / SQLAlchemy 2.0+`, `Pydantic v2`)  
**Base URL (Production)**: `https://rice-mill-kongos-backend.onrender.com`  
**Target Developers**: Flutter / React Frontend Developers, QA Engineers, System Architects  
**Changelog Scope**: HR Staff Recruitment & Onboarding Module + Supervisor Department + Revised Inward Workflow  
**Document Version**: v2.2  
**Last Updated**: November 2026  

---

## 1. Change Summary

### What Was Changed in the Backend
1. **Centralized HR Staff Hiring API (`POST /staff/hr/hire-json` & `/hire`)**:
   Implemented a single unified hiring endpoint that accepts a target `role` parameter alongside candidate details. The backend automatically delegates account provisioning to the appropriate department service across all 8 mill roles.
2. **Complete Supervisor Staff Module (`app/staff/supervisor/`)**:
   Created the missing Supervisor profile table (`supervisor_profiles`), Pydantic schemas, service layer, and router with full CRUD operations (`/staff/supervisor/*`).
3. **HR Role Permission Grants Across Staff Modules**:
   Updated access controls in `app/staff/weighbridge/router.py`, `app/staff/gate_guard/router.py`, and `app/staff/supervisor/router.py` from `require_roles("owner", "admin")` to `require_roles("owner", "admin", "hr")`, granting HR the authority to register, edit, and deactivate staff.
4. **Master Staff Directory API (`GET /staff/hr/all`)**:
   Created a centralized employee listing endpoint for the HR portal with multi-attribute search, role filtering, and active/inactive status filtering.
5. **Security Kill-Switch (`PATCH /staff/{role}/{user_id}/status`)**:
   Implemented an instantaneous deactivation toggle (`is_active: false`) that immediately blocks all active sessions and rejects login attempts.
6. **Inverted Truck Inward Entry Lifecycle**:
   Updated the vehicle entry flow to Step 1: Weighbridge Operator (`POST /weighbridge/inward/register`) $\rightarrow$ Step 2: Gate Guard (`POST /gate/inward/entry`) $\rightarrow$ Step 3: Supervisor (`PATCH /supervisor/inward/{token}/mandi`).

### Why the Change Was Required
* **Frontend Complexity Elimination**: Previously, the frontend had to implement and maintain 8 separate registration endpoints for different staff roles. A single centralized endpoint reduces frontend integration to one reusable form.
* **Missing Supervisor Infrastructure**: The Supervisor role was previously only seeded in the `users` table without a profile model or management endpoints. HR could not onboard or manage supervisors.
* **403 Forbidden Resolution**: HR managers were previously blocked from calling staff management APIs due to strict `owner`/`admin` role restrictions.
* **Mill Security & Traceability**: Physical mill operations require strict role-based isolation, duplicate mobile prevention, instant employee deactivation upon resignation/suspension, and end-to-end audit tracking.

---

## 2. Before vs. After Architecture

### 2.1 HR Staff Hiring & Onboarding Flow

```mermaid
flowchart TD
    subgraph "Previous Architecture (Fragmented & Restricted)"
        P1["Frontend calls 8 separate URLs:<br/>/staff/weighbridge/register<br/>/staff/gate_guard/register<br/>/staff/accounts/register..."]
        P2["HR Role Blocked: HTTP 403 Forbidden<br/>Only Owner/Admin could register staff"]
        P3["Supervisor Role: No Profile Model<br/>No register or edit API existed"]
        P4["No Master Employee Directory<br/>HR could not view all staff together"]
    end

    subgraph "Current Architecture (Centralized & Role-Enabled)"
        C1["Step 1: HR Login via Unified OTP<br/>POST /auth/send-otp -> POST /auth/verify-otp"]
        C2["Step 2: Single Hiring API<br/>POST /staff/hr/hire-json (role: supervisor, weighbridge...)"]
        C3["Step 3: Master Directory & Search<br/>GET /staff/hr/all?role=...&search=..."]
        C4["Step 4: Department Management & Kill-Switch<br/>PATCH /staff/{role}/{id}/status (is_active: false)"]
        C5["Step 5: New Staff Direct Login<br/>Hired employee logs in via OTP without password"]
    end
```

| Dimension | Previous Implementation | Current Implementation |
| :--- | :--- | :--- |
| **Hiring Endpoints** | 8 distinct department URLs. | **1 Single Unified API**: `POST /staff/hr/hire-json`. |
| **HR Permissions** | `require_roles("owner", "admin")`. HR got `403 Forbidden`. | `require_roles("owner", "admin", "hr")`. HR has full access. |
| **Supervisor Role** | No profile table or management router. | Full `SupervisorProfile` model, schemas, service, and router. |
| **Staff Directory** | Fragmented per-department lists (`/staff/gate_guard`, etc.). | **`GET /staff/hr/all`**: Centralized directory across all 8 roles. |
| **Employee Login** | Manual credentials or inconsistent setup. | **Unified OTP Login**: Single `/auth/send-otp` for all roles. |
| **Deactivation** | Inconsistent across roles. | **Standard Kill-Switch**: `PATCH /staff/{role}/{id}/status`. |

---

## 3. Step-by-Step HR Hiring Lifecycle (The 5 Steps)

### Step 1: User Login (2-Step Email & Password Authentication via Brevo SMTP)
1. **Request 1.1: Submit Email & Password (`POST /auth/login`)**
   * Endpoint: `https://rice-mill-kongos-backend.onrender.com/auth/login`
   * Method: `POST`
   * Request Payload:
     ```json
     {
       "email": "vikram.supervisor@kongosrice.com",
       "password": "Password123"
     }
     ```
   * Backend Validation:
     * Verifies that the user exists with this email address.
     * Verifies that `user.is_active == True` (if inactive, returns HTTP 400: `"Account is inactive, please contact the admin"`).
     * Validates password against bcrypt hash.
     * Generates a 6-digit random verification code (`100000`–`999999`) using `secrets.randbelow`.
     * Saves OTP in DB with a 10-minute expiry timestamp.
     * Sends an email with the verification OTP using Brevo SMTP (`smtp-relay.brevo.com`).
   * Response (`200 OK`):
     ```json
     {
       "success": true,
       "message": "Verification code successfully sent to vikram.supervisor@kongosrice.com",
       "email": "vikram.supervisor@kongosrice.com"
     }
     ```

2. **Request 1.2: Verify OTP & Issue Token (`POST /auth/verify-otp`)**
   * Endpoint: `https://rice-mill-kongos-backend.onrender.com/auth/verify-otp`
   * Method: `POST`
   * Request Payload:
     ```json
     {
       "email": "vikram.supervisor@kongosrice.com",
       "otp": "763953"
     }
     ```
   * Backend Validation:
     * Verifies OTP match and checks expiration window (10 minutes).
     * Verifies `user.is_active == True`.
     * Generates a signed JWT Bearer Access Token containing `sub` (user_id), `username`, and `role`.
   * Response (`200 OK`):
     ```json
     {
       "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
       "token_type": "bearer",
       "role": "supervisor",
       "user_id": 1
     }
     ```
   * *Frontend Action*: Store `access_token` in local/secure storage, attach it as `Authorization: Bearer <access_token>`, and redirect the user to their role-specific dashboard based on `role`.

> *(Note: For backward compatibility, mobile OTP login via `POST /auth/send-otp` and `POST /auth/verify-otp` with `{"mobile": "...", "otp": "..."}` continues to be supported).*

### Step 2: Onboard New Staff (Centralized Single API)
* HR fills out a single hiring form on the frontend:
  * Full Name
  * 10-Digit Primary Mobile Number (acts as the permanent login ID)
  * Residential Address
  * Role (dropdown: `supervisor`, `weighbridge`, `gate_guard`, `godown_incharge`, `checker`, `accounts`, `packaging`, `sales_dispatch_incharge`)
  * Email and Password (optional)
* Frontend submits to `POST /staff/hr/hire-json`.
* Backend validates that the mobile number is not already registered.
* Backend creates the central user record in the `users` table, generates a prefixed username (e.g. `sp_...`, `wb_...`), links the role-specific profile table, and stamps `created_by = HR_User_ID`.

### Step 3: HR Master Staff Directory & Search
* HR navigates to the employee management view.
* Frontend calls `GET /staff/hr/all` to populate a unified staff table.
* Supports live keyword search across Name, Mobile, Email, and Username via `?search=...`.
* Supports department filtering via `?role=supervisor`.
* Supports active/inactive filtering via `?is_active=true`.

### Step 4: Department Management & Security Kill-Switch
* HR views detailed employee profiles via `GET /staff/{role}/{user_id}`.
* **Security Kill-Switch**: If an employee resigns, is suspended, or goes on leave, HR toggles their active status:
  * Calls `PATCH /staff/{role}/{user_id}/status` with `{"is_active": false}`.
  * The employee's active JWT token is instantly invalidated.
  * Any new OTP login attempt is immediately rejected with HTTP 400.
* **Reactivation**: Toggling `{"is_active": true}` instantly restores login access.

### Step 5: Newly Hired Staff First-Time Login
* The hired staff member does not need to memorize any complex password.
* Staff member opens the CRM login screen and enters their registered mobile number.
* Frontend calls `POST /auth/send-otp` $\rightarrow$ Staff receives OTP.
* Staff enters OTP $\rightarrow$ Frontend calls `POST /auth/verify-otp`.
* Backend issues a JWT Bearer Token containing the staff member's specific role.
* Frontend inspects the token's `role` property and automatically redirects the staff member to their authorized screen:
  * Gate Guard $\rightarrow$ Gate Inward Verification screen.
  * Weighbridge Operator $\rightarrow$ Gross/Tare Weighment screen.
  * Supervisor $\rightarrow$ Mandi Link & Inspection screen.

---

## 4. Complete API Endpoints Reference

### 4.1 Authentication Endpoints (2-Step SMTP Email Login + Mobile OTP)

#### `POST /auth/login` (Recommended 2-Step Email + Password Login)
* **Purpose**: Verifies user email & password, generates a cryptographically secure 6-digit random OTP, and sends it directly to the user's email inbox using Brevo SMTP.
* **Auth**: None (Public).
* **Request Payload**:
```json
{
  "email": "vikram.supervisor@kongosrice.com",
  "password": "Password123"
}
```
* **Response (`200 OK`)**:
```json
{
  "success": true,
  "message": "Verification code successfully sent to vikram.supervisor@kongosrice.com",
  "email": "vikram.supervisor@kongosrice.com"
}
```
* **Error Responses**:
  * `401 Unauthorized`: `{"detail": "Invalid email or password"}`
  * `400 Bad Request`: `{"detail": "Account is inactive, please contact the admin"}`
  * `422 Unprocessable Entity`: Missing email or password format.

#### `POST /auth/verify-otp` (OTP Verification & Token Issuance)
* **Purpose**: Verifies the OTP (sent to Email or Mobile) and issues a JWT Access Token with role details for dashboard redirection.
* **Auth**: None (Public).
* **Option A: Email OTP Verification (Standard)**:
```json
{
  "email": "vikram.supervisor@kongosrice.com",
  "otp": "763953"
}
```
* **Option B: Mobile OTP Verification (Fallback)**:
```json
{
  "mobile": "9876543220",
  "otp": "123456"
}
```
* **Response (`200 OK`)**:
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "role": "supervisor",
  "role_display": "Supervisor",
  "must_change_password": false,
  "user": {
    "id": 1,
    "username": "sp_vikram",
    "full_name": "Vikram Singh",
    "email": "vikram.supervisor@kongosrice.com",
    "mobile": "9876543220",
    "role": "supervisor",
    "role_display": "Supervisor",
    "is_active": true
  },
  "profile": {
    "id": 1,
    "name": "Vikram Singh",
    "email": "vikram.supervisor@kongosrice.com",
    "mobile": "9876543220"
  }
}
```
* **Error Responses**:
  * `401 Unauthorized`: `{"detail": "Incorrect verification code (OTP)"}` or `{"detail": "Verification code has expired"}`
  * `400 Bad Request`: `{"detail": "Account is inactive, please contact the admin"}`

#### `POST /auth/send-otp` (Mobile OTP - Backward Compatibility)
* **Purpose**: Generates and sends an OTP to any registered staff mobile number.
* **Auth**: None (Public).
* **Request Payload**:
```json
{
  "mobile": "9876543219"
}
```
* **Response (`200 OK`)**:
```json
{
  "detail": "OTP successfully sent to 9876543219",
  "mobile": "9876543219",
  "role": "hr",
  "role_display": "HR",
  "otp": "123456"
}
```
    "address": "Admin Block, Kongos Mill",
    "profile_pic_url": null,
    "role": "hr",
    "is_active": true
  }
}
```

---

### 4.2 Centralized HR Hiring & Staff Management Endpoints

#### `POST /staff/hr/hire-json` (JSON Payload) / `POST /staff/hr/hire` (Multipart Form)
* **Purpose**: Single unified endpoint to recruit staff across any department.
* **Auth**: Bearer Token (`owner`, `admin`, `hr`).
* **Request Payload (`application/json`)**:
```json
{
  "role": "supervisor",
  "name": "Vikram Rathore",
  "mobile": "9876543220",
  "address": "Mandi Yard Area, Karnal, Haryana",
  "email": "vikram.supervisor@kongosrice.com",
  "password": "Super@123"
}
```
* **Valid `role` Keys**:
  * `supervisor` $\rightarrow$ Supervisor
  * `weighbridge` $\rightarrow$ Weighbridge Incharge
  * `gate_guard` $\rightarrow$ Gate Guard
  * `godown_incharge` $\rightarrow$ Godown Incharge
  * `checker` $\rightarrow$ Quality Checker
  * `accounts` $\rightarrow$ Accounts Staff
  * `packaging` $\rightarrow$ Packaging Incharge
  * `sales_dispatch_incharge` $\rightarrow$ Sales & Dispatch Incharge
* **Response (`201 Created`)**:
```json
{
  "id": 11,
  "name": "Vikram Rathore",
  "email": "vikram.supervisor@kongosrice.com",
  "mobile": "9876543220",
  "address": "Mandi Yard Area, Karnal, Haryana",
  "profile_pic_url": null,
  "role": "supervisor",
  "role_display": "Supervisor",
  "is_active": true
}
```
* **Error Response (`400 Bad Request`)**:
```json
{
  "detail": "This mobile number already exists"
}
```

---

#### `GET /staff/hr/all`
* **Purpose**: Centralized master employee list across all 8 departments.
* **Auth**: Bearer Token (`owner`, `admin`, `hr`).
* **Query Parameters**:
  * `role` (string, optional): Filter by role key (e.g. `supervisor`, `weighbridge`).
  * `is_active` (boolean, optional): Filter by active status (`true` / `false`).
  * `search` (string, optional): Search keyword matching Name, Mobile, Email, Username.
  * `skip` (integer, default `0`), `limit` (integer, default `100`, max `200`).
* **Response (`200 OK`)**:
```json
{
  "total": 3,
  "items": [
    {
      "user_id": 11,
      "username": "sp_a8f12c9b4d",
      "full_name": "Vikram Rathore",
      "role": "supervisor",
      "role_display": "Supervisor",
      "mobile": "9876543220",
      "email": "vikram.supervisor@kongosrice.com",
      "address": "Mandi Yard Area, Karnal, Haryana",
      "profile_pic_url": null,
      "is_active": true,
      "created_at": "2026-11-18T10:00:00+00:00"
    },
    {
      "user_id": 12,
      "username": "wb_3c7e11f0a2",
      "full_name": "Virender Sharma",
      "role": "weighbridge",
      "role_display": "Weighbridge Incharge",
      "mobile": "9876543213",
      "email": "virender.wb@kongosrice.com",
      "address": "House 42, GT Road, Karnal",
      "profile_pic_url": null,
      "is_active": true,
      "created_at": "2026-11-18T10:05:00+00:00"
    }
  ]
}
```

---

#### `PATCH /staff/hr/status/{user_id}` (Universal Single Kill-Switch & Reactivation)
* **Purpose**: Single centralized endpoint to activate or deactivate (suspend) **ANY** staff member across all 8 departments (Supervisor, Weighbridge, Gate Guard, Checker, Godown, Accounts, Packaging, Sales Dispatch) using only their `user_id`. Also aliased at `PATCH /staff/hr/{user_id}/status`.
* **Auth**: Bearer Token (`owner`, `admin`, `hr`).
* **Request Payload**:
```json
{
  "is_active": false
}
```
* **Response (`200 OK`)**:
```json
{
  "user_id": 11,
  "name": "Vikram Rathore",
  "username": "sp_a8f12c9b4d",
  "role": "supervisor",
  "role_display": "Supervisor",
  "mobile": "9876543220",
  "email": "vikram.supervisor@kongosrice.com",
  "is_active": false,
  "detail": "Staff member 'Vikram Rathore' (Supervisor) has been successfully deactivated."
}
```
* **Reactivation**: Submit `{"is_active": true}` to the exact same URL to instantly restore login access.
* **Backward Compatibility**: Legacy department-specific routes (e.g. `PATCH /staff/supervisor/{user_id}/status`) remain functional.

---

#### `GET /staff/hr/{user_id}` (Universal Get Staff by ID)
* **Purpose**: Fetches the complete profile details of any employee across all 8 mill roles by `user_id`.
* **Auth**: Bearer Token (`owner`, `admin`, `hr`).
* **Response (`200 OK`)**:
```json
{
  "user_id": 11,
  "name": "Vikram Rathore",
  "username": "sp_a8f12c9b4d",
  "role": "supervisor",
  "role_display": "Supervisor",
  "mobile": "9876543220",
  "email": "vikram.supervisor@kongosrice.com",
  "address": "Mandi Yard Area, Karnal, Haryana",
  "profile_pic_url": null,
  "is_active": true,
  "created_at": "2026-11-18T10:00:00+00:00",
  "updated_at": "2026-11-19T14:00:00+00:00"
}
```

---

#### `PATCH /staff/hr/{user_id}` (Universal Update Staff — JSON) / `PATCH /staff/hr/{user_id}/form` (Multipart)
* **Purpose**: Universal endpoint to edit staff personal details, mobile, address, email, or reset password across any department.
* **Auth**: Bearer Token (`owner`, `admin`, `hr`).
* **Request Payload (`application/json`)**:
```json
{
  "name": "Vikram Singh Rathore",
  "mobile": "9876543299",
  "address": "Sector 12, Karnal, Haryana",
  "email": "vikram.rathore@kongosrice.com",
  "password": "NewSecretPassword@123"
}
```
* **Response (`200 OK`)**:
```json
{
  "user_id": 11,
  "name": "Vikram Singh Rathore",
  "username": "sp_a8f12c9b4d",
  "role": "supervisor",
  "role_display": "Supervisor",
  "mobile": "9876543299",
  "email": "vikram.rathore@kongosrice.com",
  "address": "Sector 12, Karnal, Haryana",
  "profile_pic_url": null,
  "is_active": true,
  "created_at": "2026-11-18T10:00:00+00:00",
  "updated_at": "2026-11-19T14:15:00+00:00"
}
```

---

#### `DELETE /staff/hr/{user_id}` (Universal Delete Staff)
* **Purpose**: Soft-deletes employee account across any department, immediately revokes access, and frees up their mobile number and email.
* **Auth**: Bearer Token (`owner`, `admin`, `hr`).
* **Protection Rules**: HR cannot delete Owner or Admin accounts. Users cannot delete their own accounts.
* **Response (`200 OK`)**:
```json
{
  "detail": "Staff member 'Bahadur Singh' (Gate Guard) deleted successfully"
}
```



---

### 4.3 Revised Truck Inward Lifecycle Endpoints

#### `POST /weighbridge/inward/register` (Step 1)
* **Auth**: Bearer Token (`weighbridge`, `supervisor`, `admin`, `owner`).
* **Request Payload**:
```json
{
  "vehicle_number": "UP32AB1234",
  "driver_name": "Rajesh Kumar",
  "material_type": "Basmati 1121 Paddy",
  "expected_quantity_unit": "Metric Tons",
  "arrival_date_time": "2026-11-18T10:00:00Z",
  "transporter_name": "Jai Hind Logistics",
  "procurement_channel": "Government",
  "gross_weight": 35450.00,
  "remarks": "Clean tarp cover",
  "challan_number": "GOV-CH-887711",
  "private_procurement_details": null
}
```
* **Response (`201 Created`)**: Returns `gate_token` (`GIN-YYYYMMDD-XXXX`), `gross_slip_number` (`WB-GR-YYYYMMDD-XXXX`), status `"WEIGHBRIDGE_REGISTERED"`, and base64 barcode.

#### `POST /gate/inward/entry` (Step 2)
* **Auth**: Bearer Token (`gate_guard`, `supervisor`, `admin`, `owner`).
* **Request Payload**:
```json
{
  "vehicle_number": "UP32AB1234",
  "remarks": "Physical check verified"
}
```
* **Response (`200 OK`)**: Returns status `"GATE_ENTRY_COMPLETED"`, `gate_entry_date_time`, and guard audit name.
* **Rejections**: Returns `404 Not Found` if the vehicle was not registered at the weighbridge. Returns `400 Bad Request` if already entered.

#### `PATCH /supervisor/inward/{token}/mandi` (Step 3)
* **Auth**: Bearer Token (`supervisor`, `admin`, `owner`).
* **Path `{token}`**: Accepts inward token or vehicle number.
* **Request Payload**:
```json
{
  "mandi_name": "Karnal Grain Mandi Yard No. 4",
  "remarks": "Lot MSP 2026"
}
```
* **Response (`200 OK`)**: Updates existing inward entry in-place to status `"SUPERVISOR_UPDATED"`.

---

## 5. Frontend Impact & Migration Action Items

### 5.1 HR Staff Management Screen (Flutter / React)
* [ ] **Replace Multiple Forms with One Universal Form**:
  Create a single "Add Employee" modal/screen that posts to `POST /staff/hr/hire-json`.
* [ ] **Role Selection Dropdown**:
  Populate dropdown with exact role keys: `supervisor`, `weighbridge`, `gate_guard`, `godown_incharge`, `checker`, `accounts`, `packaging`, `sales_dispatch_incharge`.
* [ ] **Master Employee Table**:
  Bind the main employee list screen to `GET /staff/hr/all`.
* [ ] **Live Search & Filters**:
  Implement debounced search calling `?search={query}` and a department filter calling `?role={roleKey}`.
* [ ] **Status Toggle (Kill-Switch)**:
  Add an interactive switch component in the table calling `PATCH /staff/{role}/{user_id}/status` with `{"is_active": boolean}`.

### 5.2 Login & Redirection Flow (Flutter / React)
* [ ] **Role-Based Post-Login Routing**:
  After `POST /auth/verify-otp` succeeds, read `response.data.role` and route the user:
  * `gate_guard` $\rightarrow$ Gate Verification Screen
  * `weighbridge` $\rightarrow$ Inward Weighment Screen
  * `supervisor` $\rightarrow$ Mandi Allocation Screen
  * `hr` $\rightarrow$ HR Master Employee Directory

### 5.3 Weighbridge Operator Screen (Flutter / React)
* [ ] **Convert Fixed Dropdowns to Free Text**:
  Change `material_type` from an enum picker to an open text input (`"Basmati 1121 Paddy"`, `"PR-126"`, etc.).
  Change `expected_quantity_unit` to open text with default value `"Quintals"`.
* [ ] **Conditional Procurement Fields**:
  When `procurement_channel == "Government"`, display optional `challan_number`.
  When `procurement_channel == "Private"`, display multiline `private_procurement_details`.

### 5.4 Gate Guard Screen (Flutter / React)
* [ ] **Simplify to Vehicle Number Only**:
  Remove previous driver and load registration forms. The guard only submits `vehicle_number` to `POST /gate/inward/entry`.
* [ ] **Handle 404 Rejection**:
  Display an alert dialog directing unregistered vehicles back to the Weighbridge Operator.

---

## 6. Developer Notes, Validations & Error Codes

1. **Duplicate Mobile Prevention**:
   * Mobile numbers are unique across all staff profiles.
   * Attempting to hire with an existing mobile returns HTTP `400 Bad Request`: `{"detail": "This mobile number already exists"}`.

2. **Deactivated Staff Login Rejection**:
   * When `is_active == false`, `POST /auth/verify-otp` immediately returns HTTP `400 Bad Request`: `{"detail": "Account is inactive, please contact the admin"}`.
   * Any API request sent with an existing JWT token of a deactivated user returns HTTP `401 Unauthorized`.

3. **Role Segregation & Access Guards**:
   * Calling an unauthorized endpoint returns HTTP `403 Forbidden`:  
     `{"detail": "Access denied: Your account role '<Role>' is not authorized to access this dashboard or resource..."}`.

4. **Default Testing Credentials Reference**:
   * HR Manager: Mobile `9876543219`, Default OTP `123456`.
   * Weighbridge Operator: Mobile `9876543213`, Default OTP `123456`.
   * Gate Guard: Mobile `9876543212`, Default OTP `123456`.
   * Supervisor: Mobile `9876543220`, Default OTP `123456`.

---

## 7. Smart Attendance & Workforce Management Module

### 7.1 Overview & 3 Attendance Channels
The Attendance module offers three distinct punch channels into a unified attendance engine:
1. **Mode 1: Physical QR Code Scan (`QR_SCAN`)**: Employee scans registered QR installed at approved mill points (Main Gate, Weighbridge Booth, Godown, Packaging).
2. **Mode 2: Self One-Tap Button (`SELF_BUTTON`)**: Any employee of any role taps a direct "Punch In" / "Punch Out" button in the app. No camera or QR required.
3. **Mode 3: HR Manual Entry (`HR_MANUAL`)**: HR marks or adjusts attendance for any staff member across all roles with a mandatory reason and immutable audit log.

### 7.2 Employee Endpoints (All Roles)

#### `POST /attendance/punch-in`
* **Auth**: Bearer Token (Any staff role).
* **Option A: Self One-Tap Button Punch In (Default)**:
  ```json
  {
    "method": "SELF_BUTTON"
  }
  ```
* **Option B: QR Code Scan Punch In**:
  ```json
  {
    "method": "QR_SCAN",
    "qr_token": "qr_token_gate_main_001"
  }
  ```
* **Response (`200 OK`)**:
  ```json
  {
    "id": 101,
    "user_id": 14,
    "user_name": "Vikram Singh",
    "user_role": "supervisor",
    "shift_name": "Day Shift A",
    "attendance_date": "2026-11-24",
    "punch_in_time": "2026-11-24T08:05:00Z",
    "punch_out_time": null,
    "punch_in_method": "SELF_BUTTON",
    "status": "ON_DUTY",
    "late_minutes": 0
  }
  ```

#### `POST /attendance/punch-out`
* **Auth**: Bearer Token (Any staff role).
* **Request**:
  ```json
  {
    "method": "SELF_BUTTON"
  }
  ```
* **Response (`200 OK`)**:
  Calculates gross/net duration, applies break deductions, and sets status to `"PRESENT"` or `"HALF_DAY"`.

#### `GET /attendance/my-status`
* **Auth**: Bearer Token.
* **Response (`200 OK`)**:
  ```json
  {
    "status": "ON_DUTY",
    "shift_name": "Day Shift A",
    "shift_timings": "08:00 - 20:00",
    "on_duty_since": "2026-11-24T08:05:00Z",
    "elapsed_minutes": 185,
    "attendance_record": { ... }
  }
  ```

#### `GET /attendance/my-history`
* **Auth**: Bearer Token.
* **Query Params**: `?skip=0&limit=30`
* **Response (`200 OK`)**: List of past attendance records for the logged-in user.

---

### 7.3 HR & Admin Management Endpoints (`owner`, `admin`, `hr`)

#### `GET /attendance/hr/dashboard`
* **Auth**: Bearer Token (`owner`, `admin`, `hr`).
* **Response (`200 OK`)**: Real-time workforce summary cards:
  ```json
  {
    "date": "2026-11-24",
    "total_active_staff": 42,
    "on_duty_count": 31,
    "not_checked_in_count": 5,
    "late_arrivals_count": 3,
    "off_duty_completed_count": 6,
    "qr_scan_punches_count": 22,
    "self_button_punches_count": 7,
    "hr_manual_punches_count": 2
  }
  ```

#### `POST /attendance/hr/manual-entry`
* **Auth**: Bearer Token (`owner`, `admin`, `hr`).
* **Request Payload**:
  ```json
  {
    "target_user_id": 13,
    "attendance_date": "2026-11-24",
    "action": "FULL_DAY_RECORD",
    "punch_in_time": "08:00",
    "punch_out_time": "18:00",
    "status": "PRESENT",
    "reason": "Employee phone discharged; physical presence verified by HR"
  }
  ```
* **Response (`200 OK`)**: Record created/updated with `punch_in_method = "HR_MANUAL"`, stamped with HR User ID, and logged in `attendance_audit_logs`.

#### `PATCH /attendance/hr/records/{record_id}/correct`
* **Auth**: Bearer Token (`owner`, `admin`, `hr`).
* **Request Payload**:
  ```json
  {
    "status": "HALF_DAY",
    "reason": "Left early at 1 PM due to medical emergency approved by HR"
  }
  ```

#### `POST /attendance/hr/statements/generate`
* **Auth**: Bearer Token (`owner`, `admin`, `hr`).
* **Request Payload**:
  ```json
  {
    "month": 11,
    "year": 2026,
    "title": "November 2026 Consolidated Statement"
  }
  ```

#### `POST /attendance/hr/statements/{statement_id}/submit`
* **Auth**: Bearer Token (`owner`, `admin`, `hr`).
* **Response (`200 OK`)**: Submits finalized statement to Accounts department with status `"SUBMITTED_TO_ACCOUNTS"`.

---

### 7.4 Accounts Department Endpoints (`owner`, `admin`, `hr`, `accounts`)

#### `GET /attendance/accounts/statements`
* **Auth**: Bearer Token (`owner`, `admin`, `hr`, `accounts`).
* **Response (`200 OK`)**: Lists all submitted/finalized monthly statements ready for payroll.

#### `GET /attendance/accounts/statements/{statement_id}`
* **Auth**: Bearer Token (`owner`, `admin`, `hr`, `accounts`).
* **Response (`200 OK`)**: Returns complete employee line items with `present_days`, `half_days`, `absent_days`, `overtime_hours`, `total_working_hours`, and `payable_days`.

