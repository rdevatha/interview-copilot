# Interview Pilot

Serverless AI copilot for live interview support, transcript capture, and post-session evaluation.

## What It Does Today

- Creates interview plans and question sets.
- Runs real-time copilot suggestions over WebSocket via Bedrock AgentCore Runtime.
- Captures live audio from:
  - interviewer microphone
  - shared tab/window system audio (candidate side)
- Streams audio to server-side Amazon Transcribe Streaming and stores transcript segments in DynamoDB.
- Shows live transcript and copilot suggestions in the session UI.
- Generates post-session evaluation with score, recommendation, competency breakdown, and AI summary.
- Supports invite-only authentication through Amazon Cognito (self-registration disabled).

## Architecture (Serverless)

```mermaid
flowchart LR
  U[Web App (React/Vite)] --> CF[CloudFront]
  CF --> API[API Gateway HTTP API]
  API --> L[Lambda (FastAPI via Mangum)]

  U -->|Pre-signed WS URL| ACR[Bedrock AgentCore Runtime]
  ACR --> DDBH[(DynamoDB SESSION-HISTORY)]
  ACR --> DDBP[(DynamoDB SESSION-PREP)]
  ACR --> TR[Amazon Transcribe Streaming]
  ACR --> BR[Amazon Bedrock Models]

  L --> DDBH
  L --> DDBP
  L --> S3[(S3 Data/Vectors/Frontend)]
  L --> CG[Amazon Cognito]

  CF --> S3
```

## Core Components

- Frontend: React + Vite + Zustand + React Query
- API: FastAPI on Lambda (`src/app`)
- Realtime Runtime: AgentCore container (`src/agentcore_app`)
- Infra: AWS CDK (`infra/`)
- Data: DynamoDB single-table patterns (`SESSION-PREP`, `SESSION-HISTORY`)

## Realtime Audio + Transcript Model

During a live session:

1. Browser connects to AgentCore WebSocket using a pre-signed URL.
2. User clicks `Audio On`.
3. Browser captures mic + shared system audio and streams PCM chunks as WS `audio` events.
4. AgentCore Runtime forwards audio to Transcribe Streaming.
5. Finalized transcript segments are persisted and pushed back to UI as WS `transcript` events.
6. Copilot suggestions are generated from transcript context and sent to UI.

## Authentication Model

Invite-only access:

- Cognito user pool has `self_sign_up_enabled = false`.
- `/register` and `/register/cognito` API endpoints return `403`.
- Users must be created by admins via Cognito console/API.

## Local Development

### Prerequisites

- Python 3.13+
- Node 20+
- Docker
- `uv`

### Start local dependencies

```bash
docker compose up -d
```

### Backend

```bash
cp .env.example .env
uv sync
uv run uvicorn app.main:create_app --factory --reload --app-dir src --port 8001
```

### Frontend

```bash
cd web
npm install
npm run dev
```

## Deploy (AWS)

### Infrastructure + backend/runtime

```bash
export BEDROCK_MODEL_ID=amazon.nova-sonic-v2:0
export BEDROCK_TEXT_MODEL_ID=amazon.nova-pro-v1:0

cd infra
cdk deploy -c env=dev
```

### Frontend

```bash
./scripts/deploy-frontend.sh dev
```

## Operational Notes

- WebSocket runtime logs are emitted from AgentCore runtime container logs in CloudWatch.
- Evaluation pipeline runs after session end and writes evaluation records to `SESSION-HISTORY`.
- Review page polls evaluation endpoint until evaluation exists.

## Current Constraints

- Browser system-audio capture depends on browser permission and share mode.
- If meeting audio is not shared, app falls back to mic-only capture.
- Native desktop meeting apps may require OS routing/virtual audio device setup for reliable system-audio capture.

## Suggested Next Steps

- Add explicit capture diagnostics in UI (mic active, system audio active, chunk throughput, transcript latency).
- Add transcript confidence and speaker mapping calibration per session.
- Add evaluation job status endpoint and timeline for stronger observability.
- Add end-to-end tests for audio-stream-to-transcript flow.
- Add role-based admin panel for user provisioning and access controls.

## Repository Layout

- `src/app` - Lambda FastAPI API
- `src/agentcore_app` - AgentCore runtime app (WebSocket + invocations)
- `web` - React frontend
- `infra` - CDK stack
- `tests` - integration and unit tests

