# RAQEEB API — Postman Testing Guideline

Complete guide for **every endpoint currently implemented** in `backend/app` on `feature/backend-implementation` (23 endpoints under `/api/v1` plus `GET /` and `GET /health` at the root = 25 endpoints). Call recordings are stored in **Supabase Storage** (private bucket, signed playback URLs).

> This document reflects the **actual code**, not the not-yet-implemented parts of `API_README.md`. Known mismatches with the README are listed at the end.

---

## 0. Setup

### 0.1 Start the server

From `backend/`:

```powershell
$env:DATABASE_URL="postgresql+psycopg://<user>:<pass>@<host>:5432/<db>"
$env:SUPABASE_URL="https://<project-ref>.supabase.co"
$env:SUPABASE_SERVICE_ROLE_KEY="<service_role JWT or sb_secret_... key>"
$env:SUPABASE_STORAGE_BUCKET="calls-audio"
$env:AUDIO_URL_EXPIRES_SECONDS="900"
$env:JWT_SECRET_KEY="change-this-secret-key-before-production"
$env:API_KEY="change-me-in-production"
python -m uvicorn app.main:app --reload --port 8000
```

Swagger UI: `http://localhost:8000/docs` · OpenAPI JSON: `http://localhost:8000/openapi.json`

### 0.2 Postman variables (Collection → Variables)

| Variable          | Example / how to get it                                       |
| ----------------- | ------------------------------------------------------------- |
| `baseUrl`       | `http://localhost:8000/api/v1`                              |
| `email`         | supervisor email seeded in `users`                          |
| `password`      | that user's password (argon2 hash in `users.password_hash`) |
| `access_token`  | copy from `POST /auth/login` response                       |
| `refresh_token` | copy from `POST /auth/login` or `/auth/refresh`           |
| `api_key`       | value of `API_KEY` env var                                  |
| `user_id`       | from `GET /users`                                           |
| `ticket_id`     | from `GET /tickets` or `POST /tickets`                    |
| `agent_id`      | an active user with `role = "agent"`                        |
| `shift_id`      | from `GET /shifts`                                          |
| `call_id`       | from `GET /calls`                                           |
| `run_id`        | from `GET /selection-runs`                                  |

### 0.3 Global headers / auth rules

| Access         | Header                                     | Applies to                                                               |
| -------------- | ------------------------------------------ | ------------------------------------------------------------------------ |
| Public         | —                                         | `GET /`, `GET /health`, `POST /auth/login`, `POST /auth/refresh` |
| Supervisor JWT | `Authorization: Bearer {{access_token}}` | everything else **except** the two POST ingestion endpoints        |
| Service key    | `X-API-Key: {{api_key}}`                 | `POST /tickets`, `POST /calls`                                       |

Every response includes `X-Request-ID`. Every error uses this exact shape (codes are always `UPPER_SNAKE_CASE`):

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found.",
    "details": null,
    "request_id": "9c1f2a7e-..."
  }
}
```

`error.request_id` must equal the `X-Request-ID` response header. Pagination responses are always `{"items": [...], "total": N, "page": P, "page_size": S}` (there is **no** `pages` field). Query params: `page` (default `1`, ≥ 1) and `page_size` (default `20`, `1..100`).

**Recommended test order:** §1 → §2 → §3 → §4 → §5 → §6 → §7 (later tests depend on earlier IDs/tokens).

---

## 1. Root & Health

### 1.1 `GET /` — Public

Expected `200`:

```json
{"service": "Call Center QA API", "version": "0.1.0", "status": "running"}
```

(`service` equals `APP_NAME` env var if set; `version` equals `APP_VERSION` if set.)

### 1.2 `GET /health` — Public (outside `/api/v1`)

Single health endpoint, served by `backend/app/api/v1/routes/health.py`. Checks `SELECT 1` against PostgreSQL. (`/api/v1/health` is **not** mounted and returns `404`.)

Expected `200`:

```json
{"status": "ok", "database": "ok"}
```

If DB is down → `503`, `code: "SERVICE_UNAVAILABLE"`, `details: {"database": "down"}`.

> `GET /health/ready` is **not implemented yet**.

---

## 2. Auth (4 endpoints)

### 2.1 `POST /api/v1/auth/login` — Public

Swagger Authorize flow: click **Authorize 🔓** at the top of `/docs`, enter your email in the `username` field and your password, click **Authorize** — Swagger calls this endpoint with form-encoded `username`/`password`, stores `access_token`, and sends `Authorization: Bearer <access_token>` on all protected endpoints automatically. (JSON `{email, password}` below also works for Postman/curl.)

Body:

```json
{"email": "{{email}}", "password": "{{password}}"}
```

Expected `200`:

```json
{
  "access_token": "<jwt>",
  "refresh_token": "<random-opaque-token>",
  "token_type": "bearer"
}
```

Save both into Postman variables.
Errors: `401 UNAUTHORIZED` (wrong email/password or inactive user), `422 VALIDATION_ERROR` (missing/empty fields).

### 2.2 `POST /api/v1/auth/refresh` — Public

Body:

```json
{"refresh_token": "{{refresh_token}}"}
```

Expected `200`: new `access_token` + `refresh_token` (rotation). The old refresh token is revoked — **reusing it returns `401 UNAUTHORIZED`**. Update the Postman variable with the new token.

### 2.3 `GET /api/v1/auth/me` — Bearer

Expected `200`:

```json
{"id": 1, "full_name": "Supervisor One", "email": "supervisor@test.com", "role": "supervisor"}
```

No `employee_code` anywhere. Errors: `401 UNAUTHORIZED` (no/invalid/expired token), `403 FORBIDDEN` (token belongs to an `agent`).

### 2.4 `POST /api/v1/auth/logout` — Bearer

Body:

```json
{"refresh_token": "{{refresh_token}}"}
```

Expected `204 No Content` (empty body). Idempotent; revokes only a token owned by the current user. Verify: calling `/auth/refresh` with that token afterwards → `401 UNAUTHORIZED`.

---

## 3. Users (2 endpoints) — Bearer, supervisor only

### 3.1 `GET /api/v1/users`

Optional query params: `role` (`agent` | `supervisor`), `is_active` (`true` | `false`), `search` (matches `full_name`, `email`, or numeric `id`), `sort` (`full_name`, `-full_name`, `email`, `-email`, `id`, `-id`; default `full_name`), plus pagination.

Expected `200`:

```json
{
  "items": [
    {"id": 1, "full_name": "Agent One", "email": "agent@test.com", "role": "agent", "is_active": true}
  ],
  "total": 2,
  "page": 1,
  "page_size": 20
}
```

Errors: `401 UNAUTHORIZED`, `403 FORBIDDEN`, `422 VALIDATION_ERROR` for an unsupported `sort` (with `details.sort` listing allowed values).

### 3.2 `GET /api/v1/users/{{user_id}}`

Expected `200`: single `UserRead` object as above.
Error: `404 USER_NOT_FOUND`.

---

## 4. Settings (2 endpoints) — Bearer, supervisor only

### 4.1 `GET /api/v1/settings`

Expected `200` (code defaults when no rows exist in `app_settings`):

```json
{
  "qc_score_threshold": 50.0,
  "business_timezone": "Africa/Cairo",
  "week_start_day": "sunday"
}
```

### 4.2 `PUT /api/v1/settings/{key}` — Body `{"value": ...}`

Known keys and validation:

| Key                    | Valid value                               | Normalization             |
| ---------------------- | ----------------------------------------- | ------------------------- |
| `qc_score_threshold` | number in `0..100` (bool rejected)      | —                        |
| `business_timezone`  | valid IANA name, e.g. `"Europe/London"` | —                        |
| `week_start_day`     | weekday name, e.g. `"Monday"`           | lowercased (`"monday"`) |

Expected `200`: the **full** `SettingsRead` object (all three keys), with the changed key updated. `updated_by` is set to the current user's id in DB.
Errors: `422 VALIDATION_ERROR` (unknown key, out-of-range threshold, unknown timezone, invalid weekday), `401`, `403`.

---

## 5. Reference data (3 endpoints) — Bearer, supervisor only

### 5.1 `GET /api/v1/ticket-categories`

Expected `200`: plain JSON **array** (not paginated):

```json
[
  {
    "id": 1,
    "name": "Billing",
    "subcategories": [
      {"id": 1, "name": "Invoice Inquiry", "avg_duration_min": "12.5", "target_duration_min": "10.0"}
    ]
  }
]
```

`avg_duration_min` / `target_duration_min` are `Decimal` → serialized as strings.

### 5.2 `GET /api/v1/shifts`

Shifts are daily recurring `time` windows (`TIME` columns in DB). Optional `date_from`, `date_to` (`YYYY-MM-DD`) are validated for order only (recurring windows are not filtered by date), plus pagination.

Expected `200`:

```json
{
  "items": [
    {"id": 1, "name": "Shift 1", "start_at": "08:00:00", "end_at": "16:00:00"},
    {"id": 2, "name": "Shift 2", "start_at": "16:00:00", "end_at": "00:00:00"},
    {"id": 3, "name": "Shift 3", "start_at": "00:00:00", "end_at": "08:00:00"}
  ],
  "total": 3,
  "page": 1,
  "page_size": 20
}
```

Error: `422 INVALID_DATE_RANGE` if `date_from > date_to`.

### 5.3 `GET /api/v1/kpis`

Optional `is_active: true|false`. Expected `200`: array:

```json
[{"id": 1, "name": "Greeting", "weight": 10.0, "is_active": true}]
```

---

## 6. Tickets (3 endpoints)

### 6.1 `GET /api/v1/tickets` — Bearer

Optional: `category_id`, `subcategory_id`, `is_complaint`, `resolution_status` (`open`, `resolved`, `escalated`), plus pagination.

Expected `200`:

```json
{
  "items": [
    {
      "id": 9064,
      "category_id": 1,
      "category": "Billing",
      "subcategory_id": 1,
      "subcategory": "Invoice Inquiry",
      "is_complaint": false,
      "description": "Question about invoice",
      "resolution_status": "open",
      "created_at": "2026-12-13T19:00:00Z",
      "updated_at": "2026-12-13T19:00:00Z"
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 20
}
```

### 6.2 `POST /api/v1/tickets` — `X-API-Key` only

Body:

```json
{
  "subcategory_id": 1,
  "is_complaint": false,
  "description": "Question about invoice",
  "resolution_status": "open"
}
```

(`is_complaint`, `description`, `resolution_status` are optional; `subcategory_id` must exist.)
Expected `201`: `TicketRead` object as in 6.1.
Errors: `401 UNAUTHORIZED` (missing/wrong `X-API-Key`), `404 SUBCATEGORY_NOT_FOUND`, `422 VALIDATION_ERROR` (invalid `resolution_status` or request shape).

### 6.3 `GET /api/v1/tickets/{{ticket_id}}` — Bearer

Expected `200`: single `TicketRead`. Error: `404 TICKET_NOT_FOUND`.

---

## 7. Calls (5 endpoints)

### 7.1 `GET /api/v1/calls` — Bearer

Optional: `agent_id`, `shift_id`, `category_id`, `subcategory_id`, `is_complaint`, `date_from`, `date_to` (`YYYY-MM-DD`, business date), plus pagination. Newest first.

Expected `200`:

```json
{
  "items": [
    {
      "id": 9064,
      "agent": {"id": 103, "full_name": "Agent One"},
      "ticket_id": 9064,
      "shift_id": 1,
      "category": "Billing",
      "subcategory": "Invoice Inquiry",
      "is_complaint": false,
      "audio_format": "wav",
      "duration_seconds": 412,
      "avg_duration_seconds": 300.0,
      "duration_ratio": 1.03,
      "started_at": "2026-12-13T19:14:00Z",
      "business_date": "2026-12-13",
      "created_at": "2026-12-13T19:15:00Z"
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 20
}
```

Errors: `401`, `403`, `422 INVALID_DATE_RANGE`.

### 7.2 `POST /api/v1/calls` — `X-API-Key` only

Registration by storage reference only (no upload). `started_at` must be timezone-aware; `storage_uri` must be `supabase://<SUPABASE_STORAGE_BUCKET>/<object_key>` (e.g. `supabase://calls-audio/call-1.aac`; `s3://` is also accepted) and exist in the Supabase Storage bucket, and a shift must cover `started_at`. Max `storage_uri` length is 500.

Body:

```json
{
  "agent_id": 103,
  "ticket_id": 9064,
  "storage_uri": "supabase://calls-audio/call-1.aac",
  "audio_format": "wav",
  "duration_seconds": 412,
  "started_at": "2026-12-13T19:14:00Z"
}
```

Expected `201`: `CallRead` as in 7.1 (`shift_id` and `business_date` are computed server-side).
Errors:

| Status | Code                        | Cause                                    |
| ------ | --------------------------- | ---------------------------------------- |
| 401    | `UNAUTHORIZED`            | missing/invalid `X-API-Key`            |
| 404    | `AGENT_NOT_FOUND`         | `agent_id` missing                     |
| 404    | `TICKET_NOT_FOUND`        | `ticket_id` missing                    |
| 409    | `CALL_ALREADY_REGISTERED` | duplicate `storage_uri`                |
| 422    | `USER_NOT_AGENT`          | user is not an agent                     |
| 422    | `AGENT_INACTIVE`          | agent is inactive                        |
| 422    | `AUDIO_NOT_FOUND`         | file not found in storage                |
| 422    | `NO_SHIFT_FOR_CALL`       | no shift covers `started_at`           |
| 422    | `VALIDATION_ERROR`        | bad request shape / naive `started_at` |

### 7.3 `GET /api/v1/calls/{{call_id}}` — Bearer

Expected `200`: single `CallRead`. Error: `404 CALL_NOT_FOUND`.

### 7.4 `GET /api/v1/calls/{{call_id}}/audio` — Bearer

Expected `200`. `url` is a short-lived Supabase signed URL valid for `AUDIO_URL_EXPIRES_SECONDS` (default 900s):

```json
{
  "url": "https://xxxx.supabase.co/storage/v1/object/sign/calls-audio/calls/2026-12-17/call_001.wav?token=...",
  "expires_at": "2026-12-29T14:15:00Z",
  "audio_format": "wav",
  "duration_seconds": 412
}
```

Errors: `401`, `403`, `404 CALL_NOT_FOUND`, `404 AUDIO_NOT_FOUND`, `503 STORAGE_AUTH_ERROR` / `STORAGE_UNAVAILABLE` (Supabase connectivity/credentials issue).

### 7.5 `GET /api/v1/calls/{{call_id}}/transcript` — Bearer

Expected `200`:

```json
{
  "call_id": 9064,
  "language": "ar-EG",
  "full_text": "...",
  "segments": [{"speaker": "agent", "start": 0.0, "end": 3.2, "text": "..."}],
  "asr_model": "whisper-large-v3",
  "created_at": "2026-12-13T19:30:00Z"
}
```

`language`, `segments`, `asr_model` may be `null` until analysis runs.
Errors: `404 CALL_NOT_FOUND`, `404 TRANSCRIPT_NOT_FOUND`.

---

## 8. Selection (4 endpoints) — Bearer, supervisor only

### 8.1 `POST /api/v1/selection-runs`

Body:

```json
{"shift_id": 1, "seed": 42}
```

(`seed` optional, ≥ 0; generated and stored if omitted. Shift must be closed.)
Expected `201`:

```json
{
  "id": 1,
  "shift_id": 1,
  "random_seed": 42,
  "status": "completed",
  "started_at": "2026-12-13T16:00:01Z",
  "finished_at": "2026-12-13T16:00:02Z",
  "selections_count": 5
}
```

Errors: `404 SHIFT_NOT_FOUND`, `422 SHIFT_NOT_CLOSED`, `409 SELECTION_ALREADY_RUN`.

### 8.2 `GET /api/v1/selection-runs`

Optional: `shift_id`, `status` (query alias for run status, e.g. `completed`), plus pagination.
Expected `200`: `Page[SelectionRunRead]` with the object shape from 8.1.

### 8.3 `GET /api/v1/selection-runs/{{run_id}}`

Expected `200`: single `SelectionRunRead`. Error: `404 SELECTION_RUN_NOT_FOUND`.

### 8.4 `GET /api/v1/selections`

Optional: `run_id`, `shift_id`, `agent_id`, `slot_type` (`complaint`, `long_duration`, `random`, `random_backfill`), plus pagination.
Expected `200`:

```json
{
  "items": [
    {
      "id": 1,
      "selection_run_id": 1,
      "call_id": 9064,
      "agent": {"id": 103, "full_name": "Agent One"},
      "shift_id": 1,
      "slot_type": "complaint",
      "duration_ratio": 1.03
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 20
}
```

---

## 9. Quick Postman smoke checklist

1. `GET /` → 200, `X-Request-ID` present.
2. `GET /health` (no `/api/v1`) → 200 `{"status":"ok","database":"ok"}`.
3. `GET /api/v1/auth/me` with no token → 401 `UNAUTHORIZED`; error body has `request_id`.
4. `POST /api/v1/auth/login` → 200; set `access_token`, `refresh_token`.
5. `GET /api/v1/auth/me` → 200, no `employee_code`.
6. `POST /api/v1/auth/refresh` → 200; replay old token → 401.
7. `GET /api/v1/users?page=1&page_size=10` → 200, `items/total/page/page_size` only.
8. `GET /api/v1/settings` → 200; `PUT /api/v1/settings/qc_score_threshold` with `{"value": 45}` → 200; with `{"value": 101}` → 422 `VALIDATION_ERROR`.
9. `GET /api/v1/ticket-categories`, `/shifts`, `/kpis` → all 200.
10. `GET /api/v1/tickets` → 200; `POST /api/v1/tickets` without `X-API-Key` → 401; with key → 201.
11. `GET /api/v1/calls` → 200; `POST /api/v1/calls` with a real `supabase://` URI → 201; duplicate → 409 `CALL_ALREADY_REGISTERED`.
12. `GET /api/v1/calls/{{call_id}}/audio` → 200 and URL opens in browser; `/transcript` → 200 or 404 `TRANSCRIPT_NOT_FOUND`.
13. `POST /api/v1/selection-runs` on a closed shift → 201; `GET /selection-runs`, `/selection-runs/{{run_id}}`, `/selections` → 200.
14. `POST /api/v1/auth/logout` → 204; refresh with revoked token → 401.

---

## 10. Known differences from `API_README.md` (expected during testing)

| Area                      | Actual code                                                                                        | README                                                                                     |
| ------------------------- | -------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| `CallRead` shape        | Flat fields (`ticket_id`, `shift_id`, `category`, `subcategory`, `is_complaint`, `audio_format`, `avg_duration_seconds`, `duration_ratio`) | Nested `ticket`/`shift` objects plus `call_code`, `analysis_status`, `slot_type`, `total_score` |
| Duplicate call error      | `409 CALL_ALREADY_REGISTERED`                                                                    | `409 DUPLICATE_STORAGE_URI`                                                              |
| Call outside shift        | `422 NO_SHIFT_FOR_CALL`                                                                          | `422 CALL_OUTSIDE_SHIFT`                                                                 |
| Audio missing on register | `422 AUDIO_NOT_FOUND`                                                                            | —                                                                                         |
| Manual selection run      | `POST /selection-runs` exists (dev/demo)                                                         | scheduler-only                                                                             |
| `slot_type` filter      | docs say `long_duration`                                                                         | enum value `long`                                                                        |
| `/health/ready`         | not implemented                                                                                    | checks DB + Redis + MinIO                                                                  |
| Storage                   | Supabase Storage only (`supabase://<bucket>/<path>` in `storage_uri`, signed URLs)               | MinIO (`s3://`)                                                                      |
