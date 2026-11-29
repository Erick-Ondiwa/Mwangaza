# SACCO Loan Portfolio Intelligence API

A Python/FastAPI starter backend for a single-institution SACCO or microfinance lending portfolio. It supports CSV ingestion, branch-scoped access, portfolio and repayment analytics, explainable delinquency indicators, audit records, and an optional OpenAI-compatible local model endpoint.

## Data model

| Table | Purpose |
| --- | --- |
| `branches` | Branch code, name, and county |
| `members` | Branch-scoped member number and contact details |
| `app_users` | Password hashes, role, and assigned branch |
| `loans` | Disbursed principal, pricing, term, maturity, and status |
| `installments` | Scheduled principal/interest amounts and due dates |
| `repayments` | Received payments and external payment references |
| `repayment_allocations` | Allocation of each repayment to installments |
| `risk_assessments` | Dated risk scores, reason codes, model version, and human override details |
| `collection_actions` | Staff follow-up actions, outcomes, and next follow-up date |
| `loan_delinquency_snapshots` | Point-in-time delinquency buckets for roll-rate analysis and later model evaluation |
| `import_batches` | CSV import provenance and row counts |
| `audit_logs` | Actor, action, resource, and query/import/model metadata |

Installments and repayment allocations are included so overdue balances can be measured against due dates instead of inferring delinquency from a loan's final maturity date.

## Run locally (PowerShell)

Use Python 3.10 or newer. Use the single application environment at `backend\.venv`. From the repository root:

```powershell
Set-Location backend
if (-not (Test-Path '.venv\Scripts\python.exe')) { py -3.12 -m venv .venv }
.\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path '.env')) { Copy-Item .env.example .env }
# Edit .env: set JWT_SECRET to at least 32 random characters and ADMIN_PASSWORD
# to a unique password of at least 12 characters. Keep .env private; it is ignored by git.
.\.venv\Scripts\python.exe scripts\migrate.py
.\.venv\Scripts\python.exe scripts\bootstrap_admin.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

By default the API uses SQLite for a no-service local demo. Set `DATABASE_URL` to a PostgreSQL connection string before starting to use PostgreSQL, for example:

```powershell
$env:DATABASE_URL = 'postgresql+psycopg://user:password@localhost:5432/sacco_intelligence'
```

The request-handling layer uses synchronous SQLAlchemy sessions. If an environment URL is supplied with the asynchronous `postgresql+asyncpg` driver prefix, configuration normalizes only the driver to the installed synchronous `postgresql+psycopg` driver while preserving the URL's other connection options.

## Deploy the API to Vercel

Create a Vercel project from this repository and set its Root Directory to `backend`. The Vercel Python runtime loads the FastAPI application from `app.main:app`; `vercel.json` places the function in Frankfurt (`fra1`) near the managed database.

Connect a managed PostgreSQL provider from the Vercel Marketplace. For the Neon connection, `DATABASE_URL` is injected automatically; configure the remaining Production environment variables:

- `DATABASE_URL`: the provider's PostgreSQL connection string. Plain `postgresql://` and `postgresql+asyncpg://` URLs are normalized to the installed synchronous psycopg driver.
- `JWT_SECRET`: a unique random value of at least 32 characters.
- `FRONTEND_ORIGINS`: the exact HTTPS origin of the deployed frontend.

The database schema is initialized by the application on startup. To create the first administrator, run `scripts\bootstrap_admin.py` from `backend/` in a trusted local PowerShell session with the production `DATABASE_URL`, `ADMIN_USERNAME`, and `ADMIN_PASSWORD` set locally (at least 12 characters). The script creates only a missing username; it does not reset existing users. Do not commit these credentials or expose them through a public endpoint. Load demo CSVs with `scripts\load_demo_data.py` if desired. The optional assistant requires an externally reachable OpenAI-compatible model endpoint; its local default is not available from Vercel Functions.

`scripts\migrate.py` creates any missing tables from the SQLAlchemy models and installs the database-specific row-level security and append-only audit rules. It is safe to rerun for initial setup; it does not alter existing columns or replace a versioned migration system. PostgreSQL startup also ensures these database policies are enabled. Use an application database role with only the permissions the service needs, protect credentials, and use TLS for any non-local connection. Use versioned migrations for future schema changes before production upgrades.

OpenAPI docs are available at `http://127.0.0.1:8000/docs`. Create additional branch-assigned users via `POST /api/v1/admin/users`; roles are `admin`, `analyst`, and `loan_officer`. Non-admin users must have a branch assignment. The initial admin is created only by `scripts/bootstrap_admin.py` from environment-provided credentials.

## Generate and load demo data

The generator creates synthetic records only; it does not scrape real member or financial data.

```powershell
python scripts\generate_demo_data.py --members 1000 --loans 1500 --branches 8 --output data\demo
python scripts\load_demo_data.py
```

The loader imports branches, members, loans, installments, repayments, and allocations in foreign-key order through the audited admin CSV API. Files are UTF-8 CSV; imports are atomic per file, reject cross-branch references, are idempotent for an identical file, and are limited to 25 MiB.

To keep generated records in the repository-level `data` folder, run from `backend/`:

```powershell
python scripts\generate_demo_data.py --members 2500 --loans 4000 --branches 8 --output ..\data\demo
python scripts\load_demo_data.py --directory ..\data\demo
python scripts\fetch_public_context.py --output ..\data\public
```

The public-context script downloads annual Kenya macro-financial indicators from the World Bank Indicators API and writes the source URL, retrieval time, and limitations alongside the CSV. These national-level indicators provide context only; they are not member or SACCO loan data and are not imported into the loan database. Do not scrape or use identifiable borrower records without the institution's authority and a lawful basis.

The assistant can query the locally stored public dataset using `get_public_financial_context`; it returns source provenance, observed years, and the reported percentage units for charting. Missing observations are never treated as zero.

## Local Gemma 4 E2B inference

The backend speaks the OpenAI-compatible chat-completions API exposed by `llama-server`. With `llama.cpp` installed and the GGUF file available locally, start the server in a separate PowerShell window:

```powershell
llama-server --model "C:\models\google_gemma-4-E2B-it-Q4_K_M.gguf" --host 127.0.0.1 --port 8081 --alias gemma4-e2b --ctx-size 8192 --threads 6 --n-gpu-layers 0 --no-webui
```

The backend defaults to `AI_BASE_URL=http://127.0.0.1:8081/v1` and `AI_MODEL=gemma4-e2b`; override either in `backend/.env` if needed. The API only exposes approved analytics tools to the model; it does not permit arbitrary SQL. Requests disable Gemma's internal thinking mode and cap tool-call/summary output at 320/256 tokens so the server returns user-facing content within the API timeout. This configures local inference, not model training or fine-tuning. The specified model/build completed an integrated tool-call and summary smoke test; validate broader question quality on the presentation machine before relying on it.

Smoke-test evidence on this Windows 11 x86_64 machine (llama.cpp `0.7.0-dev`, CPU-only, six threads, 8,192-token context): the integrated assistant completed local tool-call and summary requests. Warm-request prompt evaluation ranged from about 191 to 269 tokens/second; generation ranged from about 11.6 to 12.2 tokens/second. The first prompt measured about 83 tokens/second, so these are observed smoke-test timings, not a controlled benchmark or a guarantee for other hardware.

For an authenticated end-to-end check of the configured model, PostgreSQL, and chart-shaped repayment data, start the model server and API as above, then run from `backend/`:

```powershell
.\.venv\Scripts\python.exe scripts\smoke_test_gemma_assistant.py
```

The script reads the admin username/password from the private `.env`, makes a repayment-trend request, and prints the assistant answer and six-point chart result without exposing credentials.

## Fine-tune the tool-routing adapter

The local GGUF is an inference-only quantization and cannot be fine-tuned directly. The optional QLoRA script downloads the official `google/gemma-4-E2B-it` Transformers checkpoint (about 10 GB), trains a small adapter on public indicator labels/years and synthetic tool-intent examples, and leaves portfolio balances and member records out of the training corpus. This adapts tool selection and argument formation; it is not a predictive credit-risk model and does not replace the runtime analytics tools.

Use Python 3.12 with a CUDA-enabled PyTorch build. From the repository root in PowerShell:

```powershell
py -3.12 -m venv backend\training\.venv
backend\training\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\training\.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cu128
backend\training\.venv\Scripts\python.exe -m pip install -r backend\training\requirements.txt
backend\training\.venv\Scripts\python.exe backend\training\build_tool_dataset.py
backend\training\.venv\Scripts\python.exe backend\training\train_tool_adapter.py
```

The trainer uses 4-bit NF4 QLoRA, gradient checkpointing, a held-out tool-call evaluation, and writes the adapter after each completed epoch plus `training_report.json` under `data\models\gemma4-e2b-saccolora`. It prints optimizer progress during training. The first run downloads the official base checkpoint to the Hugging Face cache. Training requires a CUDA GPU with enough VRAM; adjust `--max-length`, `--epochs`, or `--gradient-accumulation` if needed. The report's held-out score is a small routing check, not a production quality or lending-risk certification.

After training, convert the adapter using the same llama.cpp version intended for serving. See the [llama.cpp LoRA conversion guide](https://github.com/ggml-org/llama.cpp/blob/master/convert_lora_to_gguf.py) for its current CLI. Start the server with the base GGUF and converted adapter using `llama-server --model "C:\models\google_gemma-4-E2B-it-Q4_K_M.gguf" --lora "data\models\gemma4-e2b-saccolora.gguf" --host 127.0.0.1 --port 8081 --alias gemma4-e2b --ctx-size 8192 --threads 6 --n-gpu-layers 0 --no-webui`. The adapter must have been trained from weights matching that GGUF; validate both tool selection and the final grounded summary before using it.

## Main endpoints

- `POST /api/v1/auth/login`, `GET /api/v1/auth/me`
- `GET /api/v1/branches`, `POST /api/v1/branches`
- `POST /api/v1/admin/users`, `POST /api/v1/members`, `GET /api/v1/members` (searchable list), `GET /api/v1/members/{id}` (loan officers/admins only)
- `GET /api/v1/loans`, `GET /api/v1/loans/{id}`
- `POST /api/v1/loans/{id}/repayments` (allocates payments oldest-installment-first)
- `GET /api/v1/portfolio/summary`
- `GET /api/v1/analytics/repayment-trends`, `GET /api/v1/analytics/at-risk`
- `GET /api/v1/analytics/roll-rates?from_date=YYYY-MM-DD&to_date=YYYY-MM-DD`
- `POST /api/v1/analytics/risk/recompute`
- `POST /api/v1/analytics/risk-assessments/{id}/override` (records operator, rationale, and changed score)
- `POST /api/v1/loans/{id}/collection-actions` (record follow-up), `GET /api/v1/loans/{id}/collection-actions`
- `POST /api/v1/imports/{branches|members|loans|installments|repayments|repayment_allocations}`
- `POST /api/v1/assistant/ask`

Authenticated analytics and loan operations are restricted to the user's assigned branch; administrators can query all branches or choose one. Query responses expose an audit ID and observation timestamp (in the response or `X-Audit-Id`/`X-As-Of` headers). Member phone numbers are not returned by the portfolio or loan analytics APIs. Passwords are PBKDF2-hashed, access tokens are signed and expire, and successful logins, queries, imports, writes, and risk runs are audited. Audit rows are append-only in the database.

## Metric and model notes

- Outstanding balance is unpaid scheduled principal plus interest. This is a demo portfolio metric, not a general-ledger balance.
- PAR 30 is the sum of unpaid installment amounts at least 30 days past due divided by total unpaid scheduled installment amounts.
- `POST /api/v1/analytics/risk/recompute` records daily delinquency snapshots. Roll-rate queries compare exact snapshot dates and report the fraction of matched, not-yet-90+ loans that reached the 90+ bucket. Snapshots must be retained for the observation windows the institution wants to analyze.
- The initial risk workflow is a transparent rule baseline (`rule-baseline-v1`), not a trained or calibrated default model. It uses overdue days and overdue share to prioritize follow-up. It is not credit approval advice.
- `POST /api/v1/assistant/ask` connects to a configured OpenAI-compatible local model server. Set `AI_BASE_URL`, `AI_MODEL`, and optionally `AI_API_KEY`; the model can call only the approved portfolio, risk, repayment, and public financial-context tools. The verified tool result is returned separately for charting. The API does not provide free-form SQL or expose database credentials to the model.
- Before a production launch, add a real migration framework, TLS termination, rate limiting, secret management, formal retention policy, model monitoring/calibration, and institution-specific validation of accounting/collection rules. Review and test the PostgreSQL RLS setup with the actual deployment role.

## Tests

```powershell
pytest
```
