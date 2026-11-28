# Kongos Rice Mill CRM — Appointments & Meetings Module
## Complete Frontend Integration & API Reference Guide

> **Target Audience:** Frontend Developers (React, Next.js, Vue, Angular, Flutter, React Native)  
> **Backend Version:** FastAPI 0.115+ / SQLAlchemy 2.0  
> **Auth Scheme:** JWT Bearer Token (`Authorization: Bearer <access_token>`)  
> **Module Prefix:** `/appointments`

---

## Table of Contents
1. [Overview & Architecture](#1-overview--architecture)
2. [Roles & Permissions](#2-roles--permissions)
3. [Status Lifecycle & State Machine](#3-status-lifecycle--state-machine)
4. [Appointment Types & UI Mapping](#4-appointment-types--ui-mapping)
5. [Frontend TypeScript Interfaces](#5-frontend-typescript-interfaces)
6. [Recommended UI Screens & UX Flows](#6-recommended-ui-screens--ux-flows)
7. [API Reference — General & Staff Endpoints](#7-api-reference--general--staff-endpoints)
   - [7.1 Check Available Slots (`GET /available-slots`)](#71-check-available-slots-get-appointmentsavailable-slots)
   - [7.2 Book an Appointment (`POST /book`)](#72-book-an-appointment-post-appointmentsbook)
   - [7.3 List My Appointments (`GET /my-appointments`)](#73-list-my-appointments-get-appointmentsmy-appointments)
   - [7.4 Cancel My Appointment (`PATCH /{id}/cancel`)](#74-cancel-my-appointment-patch-appointmentsappointment_idcancel)
   - [7.5 1-Click Reschedule Request (`POST /{id}/reschedule`)](#75-1-click-reschedule-post-appointmentsappointment_idreschedule)
8. [API Reference — Admin / Owner Endpoints](#8-api-reference--admin--owner-endpoints)
   - [8.1 View All Staff Appointments (`GET /admin/all`)](#81-view-all-staff-appointments-get-appointmentsadminall)
   - [8.2 Block Time Slot / Mark Busy (`POST /admin/block-slot`)](#82-block-time-slot--mark-busy-post-appointmentsadminblock-slot)
   - [8.3 Admin Cancel Appointment (`PATCH /admin/{id}/cancel`)](#83-admin-cancel-appointment-patch-appointmentsadminappointment_idcancel)
   - [8.4 Admin Update Appointment Status (`PATCH /admin/{id}/status`)](#84-admin-update-appointment-status-patch-appointmentsadminappointment_idstatus)
   - [8.5 Admin Review Reschedule Request (`POST /admin/{id}/review-reschedule`)](#85-admin-review-reschedule-request-post-appointmentsadminappointment_idreview-reschedule)
   - [8.6 Admin List Pending Reschedules (`GET /admin/pending-reschedules`)](#86-admin-list-pending-reschedules-get-appointmentsadminpending-reschedules)
9. [UI Badge Styling & Color Conventions](#9-ui-badge-styling--color-conventions)
10. [Frontend Error Handling Guide](#10-frontend-error-handling-guide)

---

## 1. Overview & Architecture

The **Appointments & Meetings Module** enables operational mill staff (Gate Guard, Weighbridge, HR, Supervisor, Godown Incharge, Accounts, Checker, etc.) to schedule and coordinate meetings with the Mill **Admin / Owner**.

### Key Architectural Highlights:
1. **Dynamic 24-Hour Time Slot Engine**:
   - Calculates 30-minute (or custom 15–120 min) slots for any given date.
   - Automatically marks overlapping meetings as `BOOKED` and Admin blocks as `BUSY_BLOCKED`.
2. **Double-Booking & Collision Protection**:
   - Guaranteed atomic prevention of duplicate appointments in overlapping time ranges.
   - Staff cannot book past dates or past time slots.
3. **1-Click Two-Way Reschedule Feature**:
   - **Staff request**: When staff reschedules, the appointment enters `RESCHEDULE_REQUESTED`. The new requested slot is **provisionally locked** so nobody else can take it while awaiting Admin decision.
   - **Admin review**: Admin can **APPROVE** (moves meeting to the new slot and frees old slot) or **REJECT** (keeps the original slot and frees the provisional slot).
   - **Admin direct reschedule**: If Admin invokes the reschedule endpoint, it confirms **instantly** without requiring approval.
4. **Data Isolation**:
   - Staff can only see full booking details (name, purpose) for **their own** appointments. For other slots, they only see availability status (`AVAILABLE`, `BOOKED`, `BUSY_BLOCKED`).
   - Admin/Owner sees 100% full details across all appointments.

---

## 2. Roles & Permissions

| Role | Permissions / Capabilities |
| :--- | :--- |
| **Staff Roles**<br>(`gate_guard`, `weighbridge`, `supervisor`, `checker`, `godown_incharge`, `packaging`, `hr`, `accounts`, `sales_dispatch_incharge`) | - Check available slots for any date<br>- Book appointments with Admin/Owner<br>- View their own past and upcoming appointments<br>- Cancel their own appointments<br>- Submit 1-Click Reschedule requests |
| **Administrative Roles**<br>(`admin`, `owner`) | - All Staff read capabilities<br>- View master list of all appointments across all roles<br>- Filter appointments by date range, role, and status<br>- Block calendar slots (lunch, mill tour, emergency)<br>- Cancel any staff appointment with admin reason<br>- Directly reschedule any appointment (instant confirmation)<br>- Review (Approve/Reject) pending staff reschedule requests<br>- Change appointment status (e.g., mark `COMPLETED`) |

> [!NOTE]
> Admins/Owners **cannot** book appointments with themselves using `/appointments/book`. They use `/appointments/admin/block-slot` to reserve personal/busy windows.

---

## 3. Status Lifecycle & State Machine

```mermaid
stateDiagram-v2
    [*] --> SCHEDULED: Staff books available slot
    
    SCHEDULED --> RESCHEDULE_REQUESTED: Staff clicks Reschedule (provisional slot locked)
    SCHEDULED --> CANCELLED: Staff or Admin cancels
    SCHEDULED --> COMPLETED: Meeting concludes (Admin marks COMPLETED)
    
    RESCHEDULE_REQUESTED --> SCHEDULED: Admin APPROVE (shifts to new slot)
    RESCHEDULE_REQUESTED --> SCHEDULED: Admin REJECT (reverts to original slot)
    RESCHEDULE_REQUESTED --> CANCELLED: Cancelled before review
    
    [*] --> BUSY_BLOCKED: Admin manually blocks slot
    BUSY_BLOCKED --> CANCELLED: Admin unblocks / cancels block
```

### Status Descriptions:
- **`SCHEDULED`**: Confirmed active meeting. Slot is occupied.
- **`RESCHEDULE_REQUESTED`**: Staff requested a new slot. Original slot remains held, and new slot is provisionally locked.
- **`COMPLETED`**: Meeting took place and was concluded by Admin.
- **`CANCELLED`**: Meeting was cancelled by staff or Admin (slot is released and becomes `AVAILABLE` again).
- **`BUSY_BLOCKED`**: Administrative busy period (no staff can book during this window).

---

## 4. Appointment Types & UI Mapping

When booking, the frontend must provide one of three enum values for `appointment_type`:

| Key (`appointment_type`) | Display Text (`appointment_type_display`) | Recommended UI Icon | Description |
| :--- | :--- | :--- | :--- |
| `in_person` | Physical Appearance in Office | 🏢 Office / Building | Meeting inside the Admin / Executive Cabin |
| `call` | Phone Call | 📞 Phone / Receiver | Direct telephonic discussion |
| `video_call` | Video Call | 📹 Video Camera | Virtual meeting via Google Meet / Zoom |

---

## 5. Frontend TypeScript Interfaces

Copy and paste these interfaces into your frontend project (e.g. `src/types/appointment.ts`):

```typescript
export type AppointmentType = 'call' | 'video_call' | 'in_person';

export type AppointmentStatus =
  | 'SCHEDULED'
  | 'RESCHEDULE_REQUESTED'
  | 'BUSY_BLOCKED'
  | 'CANCELLED'
  | 'COMPLETED';

export interface TimeSlot {
  slot_index: number;
  start_time: string; // e.g. "10:00"
  end_time: string;   // e.g. "10:30"
  is_available: boolean;
  status: 'AVAILABLE' | 'BOOKED' | 'BUSY_BLOCKED';
  appointment_id?: number | null;
  appointment_type?: AppointmentType | null;
  appointment_type_display?: string | null;
  booked_by_name?: string | null;
  booked_by_role?: string | null;
  purpose?: string | null;
}

export interface AvailableSlotsResponse {
  meeting_date: string; // YYYY-MM-DD
  slot_duration_minutes: number;
  total_slots: number;
  available_slots: number;
  booked_slots: number;
  busy_blocked_slots: number;
  slots: TimeSlot[];
}

export interface Appointment {
  id: number;
  booked_by_user_id: number;
  booked_by_name: string;
  booked_by_mobile?: string | null;
  staff_role: string;
  staff_role_display: string;
  meeting_date: string; // YYYY-MM-DD
  start_time: string;   // "10:00:00"
  end_time: string;     // "10:30:00"
  appointment_type: AppointmentType;
  appointment_type_display: string;
  purpose?: string | null;
  status: AppointmentStatus;
  cancelled_by_user_id?: number | null;
  cancelled_by_name?: string | null;
  cancellation_reason?: string | null;
  
  // Reschedule Fields
  reschedule_requested_date?: string | null;
  reschedule_requested_start_time?: string | null;
  reschedule_requested_end_time?: string | null;
  reschedule_reason?: string | null;
  reschedule_reviewed_by_id?: number | null;
  reschedule_reviewed_by_name?: string | null;
  reschedule_review_notes?: string | null;
  
  created_at: string;
  updated_at: string;
}

// Request Payloads
export interface BookAppointmentPayload {
  meeting_date: string; // "YYYY-MM-DD"
  start_time: string;   // "HH:MM:SS" or "HH:MM"
  end_time: string;     // "HH:MM:SS" or "HH:MM"
  appointment_type: AppointmentType;
  purpose?: string;
}

export interface ReschedulePayload {
  new_meeting_date: string;
  new_start_time: string;
  new_end_time: string;
  reason?: string;
}

export interface AdminReviewReschedulePayload {
  action: 'APPROVE' | 'REJECT';
  notes?: string;
}

export interface AdminBlockSlotPayload {
  meeting_date: string;
  start_time: string;
  end_time: string;
  reason?: string;
}
```

---

## 6. Recommended UI Screens & UX Flows

### Screen A: Staff "Book an Appointment" (Interactive Slot Picker)
1. **Date Picker**: Staff selects meeting date (default: today or tomorrow). Past dates are disabled.
2. **Slot Grid**: Fetch `GET /appointments/available-slots?date=YYYY-MM-DD`.
   - Render cards/chips for each 30-min window.
   - Green chip (`AVAILABLE`): Clickable.
   - Gray chip (`BOOKED`): Disabled.
   - Red/Orange chip (`BUSY_BLOCKED`): Disabled ("Admin Busy").
3. **Booking Modal**:
   - Selected time displayed (e.g., `10:00 AM - 10:30 AM`).
   - Radio buttons for `appointment_type` (Office Appearance, Video Call, Phone Call).
   - Textarea for `purpose` (optional but recommended).
   - "Confirm Appointment" button triggers `POST /appointments/book`.

### Screen B: Staff "My Appointments"
1. **Tabs**: "Upcoming" vs "History / Cancelled".
2. **List Card**:
   - Shows Meeting Date, Time, Type with icon.
   - Status Badge (`SCHEDULED` in Green, `RESCHEDULE_REQUESTED` in Amber).
   - **Action Buttons**:
     - `[Cancel]`: Opens prompt for reason $\rightarrow$ `PATCH /appointments/{id}/cancel`.
     - `[Reschedule]`: Opens modal to select new date/slot $\rightarrow$ `POST /appointments/{id}/reschedule`.

### Screen C: Admin Calendar & Master Management
1. **Date / Role / Status Filters**: Filter appointments by `gate_guard`, `weighbridge`, `status=SCHEDULED`, etc.
2. **Block Slot Button**: Opens modal for Admin to block out custom lunch/travel windows $\rightarrow$ `POST /appointments/admin/block-slot`.
3. **Pending Reschedules Banner**: If count > 0, highlight top alert banner: *"You have 2 pending reschedule requests"*.
4. **Reschedule Approval Modal**:
   - Displays: Current slot vs. Proposed new slot.
   - Shows staff name and reason for reschedule.
   - Two buttons: `[Approve New Time]` and `[Reject & Keep Original]`.
5. **Mark Completed Button**: When a meeting is over, Admin clicks `[Mark Completed]` $\rightarrow$ `PATCH /appointments/admin/{id}/status` with `{"status": "COMPLETED"}`.

---

## 7. API Reference — General & Staff Endpoints

### 7.1 Check Available Slots (`GET /appointments/available-slots`)
Fetches all slots for a given day with slot-level availability.

- **HTTP Method**: `GET`
- **Path**: `/appointments/available-slots`
- **Auth**: Required (`Bearer <token>`) — Accessible by all roles.
- **Query Parameters**:
  | Param | Type | Required | Default | Description |
  | :--- | :--- | :--- | :--- | :--- |
  | `date` | `string` | **Yes** | — | Date to check in `YYYY-MM-DD` format |
  | `slot_minutes` | `integer`| No | `30` | Duration per slot in minutes (15, 30, 45, 60, 120) |

#### Example Request:
```http
GET /appointments/available-slots?date=2026-11-30&slot_minutes=30 HTTP/1.1
Authorization: Bearer <STAFF_JWT_TOKEN>
```

#### Success Response (`200 OK`):
```json
{
  "meeting_date": "2026-11-30",
  "slot_duration_minutes": 30,
  "total_slots": 48,
  "available_slots": 45,
  "booked_slots": 2,
  "busy_blocked_slots": 1,
  "slots": [
    {
      "slot_index": 1,
      "start_time": "00:00",
      "end_time": "00:30",
      "is_available": true,
      "status": "AVAILABLE",
      "appointment_id": null,
      "appointment_type": null,
      "appointment_type_display": null,
      "booked_by_name": null,
      "booked_by_role": null,
      "purpose": null
    },
    {
      "slot_index": 21,
      "start_time": "10:00",
      "end_time": "10:30",
      "is_available": false,
      "status": "BOOKED",
      "appointment_id": 1,
      "appointment_type": "in_person",
      "appointment_type_display": "Physical Appearance in Office",
      "booked_by_name": "Gaurav Saini (Gate Guard)",
      "booked_by_role": "gate_guard",
      "purpose": "Discussion regarding new gate scanners"
    }
  ]
}
```

---

### 7.2 Book an Appointment (`POST /appointments/book`)
Schedules an appointment between the logged-in staff member and the Admin.

- **HTTP Method**: `POST`
- **Path**: `/appointments/book`
- **Auth**: Required (`Bearer <token>`) — All Staff roles. (Admin/Owner will receive 400).
- **Request Body (JSON)**:
  ```json
  {
    "meeting_date": "2026-11-30",
    "start_time": "10:00:00",
    "end_time": "10:30:00",
    "appointment_type": "in_person",
    "purpose": "Discussion regarding new gate inward barcode scanners"
  }
  ```
  | Field | Type | Required | Values / Format |
  | :--- | :--- | :--- | :--- |
  | `meeting_date` | `string` | **Yes** | `YYYY-MM-DD` (Must be today or future date) |
  | `start_time` | `string` | **Yes** | `HH:MM` or `HH:MM:SS` (e.g. `"10:00:00"`) |
  | `end_time` | `string` | **Yes** | `HH:MM` or `HH:MM:SS` (Must be after `start_time`) |
  | `appointment_type` | `string` | No | `"in_person"` *(default)*, `"call"`, or `"video_call"` |
  | `purpose` | `string` | No | Agenda/topic description |

#### Success Response (`201 Created`):
```json
{
  "id": 1,
  "booked_by_user_id": 19,
  "booked_by_name": "Gaurav Saini (Gate Guard)",
  "booked_by_mobile": "8989896589",
  "staff_role": "gate_guard",
  "staff_role_display": "Gate Guard",
  "meeting_date": "2026-11-30",
  "start_time": "10:00:00",
  "end_time": "10:30:00",
  "appointment_type": "in_person",
  "appointment_type_display": "Physical Appearance in Office",
  "purpose": "Discussion regarding new gate inward barcode scanners",
  "status": "SCHEDULED",
  "cancelled_by_user_id": null,
  "cancelled_by_name": null,
  "cancellation_reason": null,
  "reschedule_requested_date": null,
  "reschedule_requested_start_time": null,
  "reschedule_requested_end_time": null,
  "reschedule_reason": null,
  "reschedule_reviewed_by_id": null,
  "reschedule_reviewed_by_name": null,
  "reschedule_review_notes": null,
  "created_at": "2026-11-28T06:40:48.991711Z",
  "updated_at": "2026-11-28T06:40:48.991711Z"
}
```

---

### 7.3 List My Appointments (`GET /appointments/my-appointments`)
Returns all appointments booked by the current logged-in user.

- **HTTP Method**: `GET`
- **Path**: `/appointments/my-appointments`
- **Auth**: Required (`Bearer <token>`).
- **Response**: Array of `Appointment` objects sorted newest first.

---

### 7.4 Cancel My Appointment (`PATCH /appointments/{appointment_id}/cancel`)
Allows a staff member to cancel their own scheduled appointment.

- **HTTP Method**: `PATCH`
- **Path**: `/appointments/{appointment_id}/cancel`
- **Auth**: Required (`Bearer <token>`). Staff can only cancel their own appointment.
- **Request Body (JSON)**:
  ```json
  {
    "reason": "Shift rotation changed with night guard"
  }
  ```
- **Success Response (`200 OK`)**: Returns updated appointment with `status: "CANCELLED"`, `cancelled_by_user_id`, and `cancellation_reason`.

---

### 7.5 1-Click Reschedule (`POST /appointments/{appointment_id}/reschedule`)
Allows staff to request moving an appointment to a new date/time slot.

- **HTTP Method**: `POST`
- **Path**: `/appointments/{appointment_id}/reschedule`
- **Auth**: Required (`Bearer <token>`).
- **Request Body (JSON)**:
  ```json
  {
    "new_meeting_date": "2026-11-30",
    "new_start_time": "14:00:00",
    "new_end_time": "14:30:00",
    "reason": "Emergency truck arrivals at the gate at 10 AM"
  }
  ```
- **Behavior**:
  - **If called by Staff**: Status changes to `RESCHEDULE_REQUESTED`. The requested slot (`14:00 - 14:30`) is provisionally locked in the slot engine.
  - **If called by Admin**: Direct instant confirmation — meeting date/time changes immediately to the new slot with `status: "SCHEDULED"`.
- **Success Response (`200 OK`)**:
  ```json
  {
    "id": 1,
    "status": "RESCHEDULE_REQUESTED",
    "reschedule_requested_date": "2026-11-30",
    "reschedule_requested_start_time": "14:00:00",
    "reschedule_requested_end_time": "14:30:00",
    "reschedule_reason": "Emergency truck arrivals at the gate at 10 AM",
    "meeting_date": "2026-11-30",
    "start_time": "10:00:00",
    "end_time": "10:30:00"
  }
  ```

---

## 8. API Reference — Admin / Owner Endpoints

All endpoints in this section require `role: "admin"` or `role: "owner"`.

### 8.1 View All Staff Appointments (`GET /appointments/admin/all`)
Master listing of all staff meetings with multi-criteria filtering.

- **HTTP Method**: `GET`
- **Path**: `/appointments/admin/all`
- **Query Parameters**:
  | Param | Type | Description |
  | :--- | :--- | :--- |
  | `date` | `string` | Filter by exact date (`YYYY-MM-DD`) |
  | `from_date` | `string` | Range start (`YYYY-MM-DD`) |
  | `to_date` | `string` | Range end (`YYYY-MM-DD`) |
  | `status` | `string` | Filter: `SCHEDULED`, `RESCHEDULE_REQUESTED`, `COMPLETED`, `CANCELLED` |
  | `staff_role` | `string` | Filter: `gate_guard`, `weighbridge`, `supervisor`, `hr`, etc. |

---

### 8.2 Block Time Slot / Mark Busy (`POST /appointments/admin/block-slot`)
Blocks a window in Admin's calendar so no staff member can schedule meetings.

- **HTTP Method**: `POST`
- **Path**: `/appointments/admin/block-slot`
- **Request Body (JSON)**:
  ```json
  {
    "meeting_date": "2026-11-30",
    "start_time": "13:00:00",
    "end_time": "14:00:00",
    "reason": "Lunch & Executive Meeting"
  }
  ```
- **Note**: If any staff meeting was previously scheduled in this blocked window, the backend **automatically cancels** it with notice of administrative block.

---

### 8.3 Admin Cancel Appointment (`PATCH /appointments/admin/{appointment_id}/cancel`)
Allows Admin to cancel any staff meeting.

- **HTTP Method**: `PATCH`
- **Path**: `/appointments/admin/{appointment_id}/cancel`
- **Request Body (JSON)**:
  ```json
  {
    "reason": "Admin travelling to Mandi for paddy price auction"
  }
  ```

---

### 8.4 Admin Update Appointment Status (`PATCH /appointments/admin/{appointment_id}/status`)
Allows Admin to conclude a meeting or update its status.

- **HTTP Method**: `PATCH`
- **Path**: `/appointments/admin/{appointment_id}/status`
- **Request Body (JSON)**:
  ```json
  {
    "status": "COMPLETED"
  }
  ```
  *(Allowed values: `"COMPLETED"`, `"SCHEDULED"`, `"CANCELLED"`, `"BUSY_BLOCKED"`).*

---

### 8.5 Admin Review Reschedule Request (`POST /appointments/admin/{appointment_id}/review-reschedule`)
Confirms or rejects a staff reschedule request.

- **HTTP Method**: `POST`
- **Path**: `/appointments/admin/{appointment_id}/review-reschedule`
- **Request Body (JSON)**:
  ```json
  {
    "action": "APPROVE",
    "notes": "Approved. Will meet at 2:00 PM."
  }
  ```
  | Field | Type | Required | Values |
  | :--- | :--- | :--- | :--- |
  | `action` | `string` | **Yes** | `"APPROVE"` or `"REJECT"` |
  | `notes` | `string` | No | Administrative review remarks |

#### Outcome:
- **If `APPROVE`**:
  - `meeting_date` and times are shifted to the requested slot.
  - Old slot is released for others.
  - `status` returns to `SCHEDULED`.
- **If `REJECT`**:
  - Meeting stays at original date/time.
  - Requested slot is released.
  - `status` returns to `SCHEDULED`.

---

### 8.6 Admin List Pending Reschedules (`GET /appointments/admin/pending-reschedules`)
Returns all appointments awaiting Admin reschedule confirmation.

- **HTTP Method**: `GET`
- **Path**: `/appointments/admin/pending-reschedules`
- **Response**: Array of appointments where `status == "RESCHEDULE_REQUESTED"`.

---

## 9. UI Badge Styling & Color Conventions

For a consistent and intuitive UI, use the following Tailwind CSS colors for badges:

| Status | Tailwind Badge Classes | Human Label |
| :--- | :--- | :--- |
| `SCHEDULED` | `bg-emerald-100 text-emerald-800 border border-emerald-300` | Confirmed / Scheduled |
| `RESCHEDULE_REQUESTED` | `bg-amber-100 text-amber-800 border border-amber-300 animate-pulse` | Reschedule Pending |
| `COMPLETED` | `bg-blue-100 text-blue-800 border border-blue-300` | Completed |
| `CANCELLED` | `bg-red-100 text-red-800 border border-red-300` | Cancelled |
| `BUSY_BLOCKED` | `bg-gray-100 text-gray-800 border border-gray-300` | Admin Busy / Unavailable |

---

## 10. Frontend Error Handling Guide

All errors return standard FastAPI error bodies:
```json
{
  "detail": "Descriptive error message"
}
```

| HTTP Code | Cause | Frontend Recommended Action |
| :--- | :--- | :--- |
| `400 Bad Request` | Slot collision (already booked), past date, or `start_time >= end_time` | Display `error.response.data.detail` in toast / notification banner. Refresh available slots. |
| `401 Unauthorized`| Missing or expired JWT token | Redirect user to Login page (`/login`). |
| `403 Forbidden`   | Non-admin attempting to access Admin endpoints, or staff attempting to cancel someone else's meeting | Show permission denied modal or hide unauthorized buttons in UI. |
| `404 Not Found`   | Appointment ID does not exist | Show "Appointment not found" message and return to appointments list. |

---

## Quick Example: Axios API Service (React / Next.js)

```typescript
import axios from 'axios';
import {
  AvailableSlotsResponse,
  Appointment,
  BookAppointmentPayload,
  ReschedulePayload,
  AdminReviewReschedulePayload,
} from './types/appointment';

const API = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || 'https://kongos-rice-backend.onrender.com',
});

// Attach JWT token automatically
API.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export const appointmentApi = {
  // Staff & General
  getAvailableSlots: (date: string, slotMinutes = 30) =>
    API.get<AvailableSlotsResponse>(`/appointments/available-slots`, {
      params: { date, slot_minutes: slotMinutes },
    }),

  bookAppointment: (payload: BookAppointmentPayload) =>
    API.post<Appointment>(`/appointments/book`, payload),

  getMyAppointments: () =>
    API.get<Appointment[]>(`/appointments/my-appointments`),

  cancelMyAppointment: (appointmentId: number, reason?: string) =>
    API.patch<Appointment>(`/appointments/${appointmentId}/cancel`, { reason }),

  rescheduleAppointment: (appointmentId: number, payload: ReschedulePayload) =>
    API.post<Appointment>(`/appointments/${appointmentId}/reschedule`, payload),

  // Admin Only
  getAllAppointments: (filters?: Record<string, any>) =>
    API.get<Appointment[]>(`/appointments/admin/all`, { params: filters }),

  getPendingReschedules: () =>
    API.get<Appointment[]>(`/appointments/admin/pending-reschedules`),

  reviewReschedule: (appointmentId: number, payload: AdminReviewReschedulePayload) =>
    API.post<Appointment>(`/appointments/admin/${appointmentId}/review-reschedule`, payload),

  blockSlot: (payload: any) =>
    API.post<Appointment>(`/appointments/admin/block-slot`, payload),

  updateStatus: (appointmentId: number, status: string) =>
    API.patch<Appointment>(`/appointments/admin/${appointmentId}/status`, { status }),
};
```
