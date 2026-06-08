# OnBoardIQ

Agentic customer-onboarding recovery platform with:
- LangGraph workflow orchestration
- Policy RAG (FAISS)
- Voice assist (text/audio)
- Outbound call workflow (Twilio-ready)
- SQLite persistence and auth/session tracking

## Quick Start

1) Install dependencies:

```bash
pip install -r requirements.txt
```

2) Copy env template:

```bash
cp .env.example .env
```

3) Build policy index and seed DB:

```bash
python scripts/build_index.py
python scripts/seed_data.py
```

4) Run API:

```bash
uvicorn main:app --reload
```

5) Open docs:

- http://127.0.0.1:8000/docs

## Frontend (Demo UI)

The project includes a lightweight frontend in `frontend` for portfolio demos.

1) Start backend first:

```bash
uvicorn main:app --reload
```

2) In another terminal:

```bash
cd frontend
npm install
npm run dev
```

3) Open:

- http://127.0.0.1:5173

Frontend supports:
- chatbot-first conversation UI
- host-app context injection (token/customer/session/case)
- live mic input + TTS reply
- workflow thinking states and checklist visibility
- context cards (status, policy citations, recommendation)
- chat-integrated human review card (approve/edit/reject)

## Human Review API

- `POST /api/v1/recovery/reviews/upsert`
- `GET /api/v1/recovery/reviews/{case_id}`
- `POST /api/v1/recovery/reviews/{case_id}/decision`

## Real-Time Events (SSE)

- `GET /api/v1/events/stream?access_token=<jwt>`
- Streams live events for:
  - `voice.assist.completed`
  - `voice.assist_audio.completed`
  - `notification.sent`
  - `review.upserted`
  - `review.decided`
  - `call.started`
  - `call.status_updated`

## Auth Flow

1) `POST /api/v1/auth/register`
2) `POST /api/v1/auth/login` -> returns `access_token` + `refresh_token`
3) Use `Authorization: Bearer <access_token>` for protected endpoints.
4) `POST /api/v1/auth/refresh` -> rotates refresh token and returns a new access token pair.

## Key Protected Endpoints

- `POST /api/v1/recovery/run`
- `POST /api/v1/voice/assist`
- `POST /api/v1/voice/assist/audio`
- `GET /api/v1/voice/sessions/{session_id}/events`
- `POST /api/v1/voice/call/start`
- `GET /api/v1/voice/calls/{call_id}`
- `GET /api/v1/auth/users/{user_id}/sessions`
- `POST /api/v1/notifications/send`
- `GET /api/v1/notifications/{notification_id}`

## Twilio Webhook

- `POST /api/v1/voice/call/webhook`
- Updates call status by `CallSid` (or internal `call_id` fallback).
- Signature verification enabled via `TWILIO_VALIDATE_WEBHOOK_SIGNATURE=true`.

## Rate Limiting

- Login attempts are rate-limited using Redis (`REDIS_URL`) for persistent, shared counters.
- If Redis is unavailable, service falls back to local in-memory counters (dev-safe fallback).

## Messaging and Email

- SMS: Twilio-backed when Twilio credentials are configured, otherwise mock provider.
- Email: SMTP-backed when SMTP env variables are configured, otherwise mock provider.
- Both channels are persisted in `notifications` table and retrievable by notification id.
- Template-driven, multilingual content is supported with:
  - languages: `en`, `hi`
  - template keys: `onboarding_reminder`, `document_missing`
  - endpoint to list templates: `GET /api/v1/notifications/templates`
- Use `POST /api/v1/notifications/send` with:
  - `template_key`
  - `language`
  - `template_vars` (for placeholders like `customer_name`, `missing_documents`, `next_step`)

## Docker

Build:

```bash
docker build -t onboardiq:latest .
```

Run:

```bash
docker run --env-file .env -p 8000:8000 onboardiq:latest
```
