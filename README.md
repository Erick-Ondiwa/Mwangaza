# SACCO Lending Intelligence

This repository contains the SACCO and microfinance portfolio intelligence application:

- [Backend](./backend/README.md): FastAPI, SQLAlchemy, PostgreSQL/SQLite, synthetic-data tools, authentication, and governed analytics APIs.
- [Frontend](./frontend/README.md): React dashboard, Tailwind styling, charts, and API-connected workflows.
- [Sector scope](./detail.md): initial product scope and selected SACCO lending workflow.
- [Data](./data/README.md): synthetic demo portfolio, public Kenya macro-financial context, and inference evidence.

## Run the application

1. Follow [the backend guide](./backend/README.md) to configure the database, install Python dependencies, and create an administrator.
2. From `backend/`, start the API with `uvicorn app.main:app --reload`.
3. Follow [the frontend guide](./frontend/README.md) to install JavaScript dependencies and start the web app.
4. Optionally start local Gemma inference as described in the backend guide, then sign in with the administrator account you configured. API docs are served at `http://127.0.0.1:8000/docs`.

The web app uses `http://127.0.0.1:8000` by default. Override this with `VITE_API_BASE_URL` when the backend runs elsewhere. The backend's `FRONTEND_ORIGINS` allowlist must include the frontend origin.

## Challenge status

| Challenge capability | Status | Notes |
| --- | --- | --- |
| SACCO lending portfolio database and APIs | Achieved for the demo scope | SQLite works locally; PostgreSQL is supported in configuration. |
| Branch-scoped accounts, access controls, and audit trail | Implemented | API checks and audit events exist. Validate PostgreSQL RLS with a real deployment role before production. |
| CSV ingestion and provenance | Achieved for CSV workflow | Imports are audited and transactional; data is synthetic unless supplied by the institution. |
| Portfolio reporting and delinquency monitoring | Achieved for baseline | Includes PAR 30, repayment trends, risk triage, and roll-rate snapshots. |
| Operational collections workflow | Achieved for demo | Staff can review loans, record repayments, and log follow-ups. |
| Conversational assistant | Partially achieved | The base Gemma 4 E2B was verified end to end with governed repayment tools; no fine-tuned adapter has been produced or verified. |
| Natural-language chart selection | Partially achieved | Six chart/table formats render verified tool results; chart mode remains a user-selectable control rather than an AI-generated chart specification. |
| Predictive default model | Not achieved | Risk triage is an explainable rules baseline; training, calibration, and leakage-safe evaluation remain. |
| Real source-system integrations and production evidence | Not achieved | Public country-level indicators and synthetic portfolio data are present; institution-specific ingestion, PostgreSQL/RLS deployment checks, monitoring, and hardening remain. |

The workspace `data/` directory contains a synthetic loan portfolio and a World Bank macro-financial CSV snapshot. No real borrower/member data was collected. The optional fine-tuning workflow targets tool routing only; no adapter was generated in this run, and it is not a credit-risk model.

These are implementation-status notes, not an external certification. See the [backend](./backend/README.md) and [frontend](./frontend/README.md) guides for setup and limitations.
