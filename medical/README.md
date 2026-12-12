# Ehgez Doctor — Medical Booking MVP

A separate Arabic RTL appointment-booking prototype. It is intentionally separate from Taallam.

## Current MVP
- Public doctor directory with specialty, governorate and area filters.
- Available appointment slots.
- Patient booking using only name and phone number.
- Clinic-side API to add doctors and slots, list bookings, and confirm/cancel pending bookings.
- SQLite for local demos; unique slot booking prevents double booking.
- No diagnosis, symptoms, prescriptions, medical records, or AI medical advice.

## Run locally
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r medical/requirements.txt
export CLINIC_ADMIN_TOKEN='replace-with-a-long-random-secret'
export MEDICAL_DATABASE_PATH='./data/medical_bookings.db'
uvicorn medical.app:app --reload
```
Open http://127.0.0.1:8000

Admin endpoints require header `X-Admin-Token` matching `CLINIC_ADMIN_TOKEN`.
Use the API docs at /docs to create a doctor and add future slots.

## Tests
```bash
cd medical
python -m unittest -v
```

## Important limitations
This is a prototype, not production software. SQLite data may be lost on ephemeral hosting. Before real bookings, add per-clinic accounts and authorization, rate limiting and anti-spam controls, verified contact channels, audit logs, backups/persistent storage, privacy notices/retention controls, security review, and legal review for Egypt's Personal Data Protection Law and any applicable healthcare rules. Do not enter real patient data until these controls are in place.
