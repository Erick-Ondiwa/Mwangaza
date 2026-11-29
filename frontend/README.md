# Mwangaza web app

React 19, Vite, Tailwind CSS, Recharts, and Lucide frontend for the SACCO lending-intelligence API.

## Run locally

From `frontend/`:

```powershell
npm ci
Copy-Item .env.example .env.local
npm run dev
```

By default, the app calls `http://127.0.0.1:8000`. Set `VITE_API_BASE_URL` in `.env.local` if the API runs elsewhere. The API's `FRONTEND_ORIGINS` must include the Vite origin, normally `http://127.0.0.1:5173`.

Start the API and create an administrator as described in [the backend guide](../backend/README.md). Sign in with those configured credentials. The frontend stores the expiring bearer token in `sessionStorage`.

## Deploy to Vercel

Create a separate Vercel project from this repository with Root Directory set to `frontend`. Set the Production environment variable `VITE_API_BASE_URL` to the deployed backend's HTTPS origin, then redeploy. Add the frontend's HTTPS origin to the backend's `FRONTEND_ORIGINS` environment variable.

## Connected workflows

- Sign-in and role-aware branch selection.
- Portfolio KPIs, repayment trends, delinquency risk queue, and searchable loan portfolio.
- Loan detail with repayment schedule, repayment entry, and collection-action history.
- Follow-up actions, members, loans, branches, and users through the API.
- Governed CSV imports for branches, members, loans, installments, repayments, and allocations.
- Assistant requests to the approved backend analytics tools, displaying returned data, query ID, and timestamp.
- Six result presentation formats: area, line, bar, pie, scatter, and table.

## Verification

```powershell
npm run lint
npm run build
```

## Current limits

- The assistant needs a configured OpenAI-compatible local model endpoint; no local model is selected or validated by default.
- The UI can render six chart formats, but the assistant does not yet return a schema-validated chart specification that selects a format from a natural-language request.
- The current risk indicator is an explainable rule baseline, not a trained or calibrated predictive model.
- Demo data is synthetic. Institution-specific connectors, deployment hardening, and live PostgreSQL/RLS validation are not included.
