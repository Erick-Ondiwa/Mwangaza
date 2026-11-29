from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import config
from app.auth import get_current_user
from app.db import Base, get_db
from app.main import app
from app.models import (
    AppUser,
    Branch,
    Installment,
    Loan,
    LoanDelinquencySnapshot,
    Member,
    Repayment,
    RepaymentAllocation,
    RiskAssessment,
)


@pytest.fixture
def api():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)
    with TestingSession() as db:
        db.add_all(
            [
                Branch(id=1, code="A", name="Branch A"),
                Branch(id=2, code="B", name="Branch B"),
                AppUser(
                    id=10,
                    username="officer",
                    role="loan_officer",
                    branch_id=1,
                    password_hash="unused",
                ),
                AppUser(
                    id=99,
                    username="admin",
                    role="admin",
                    branch_id=None,
                    password_hash="unused",
                ),
            ]
        )
        db.flush()
        db.add(
            Member(
                id=1,
                branch_id=1,
                member_number="M-1",
                full_name="Demo Member",
            )
        )
        db.add(
            Member(
                id=2,
                branch_id=2,
                member_number="M-2",
                full_name="Other Branch Member",
            )
        )
        loan = Loan(
            id=1,
            loan_number="L-1",
            branch_id=1,
            member_id=1,
            principal=Decimal("200"),
            annual_interest_rate=Decimal("0"),
            term_months=2,
            disbursed_at=datetime.now(timezone.utc) - timedelta(days=80),
            maturity_date=date.today() + timedelta(days=10),
            status="active",
        )
        db.add(loan)
        db.flush()
        db.add(
            RiskAssessment(
                id=1,
                branch_id=1,
                loan_id=1,
                assessed_at=datetime.now(timezone.utc) - timedelta(days=1),
                probability=Decimal("0.4000"),
                risk_band="medium",
                reason_codes='["UNPAID_OVERDUE_INSTALLMENT"]',
                model_version="rule-baseline-v1",
            )
        )
        db.add(
            Loan(
                id=2,
                loan_number="L-2",
                branch_id=2,
                member_id=2,
                principal=Decimal("100"),
                annual_interest_rate=Decimal("0"),
                term_months=1,
                disbursed_at=datetime.now(timezone.utc),
                maturity_date=date.today() + timedelta(days=30),
                status="active",
            )
        )
        db.add(
            Loan(
                id=3,
                loan_number="L-3",
                branch_id=1,
                member_id=1,
                principal=Decimal("100"),
                annual_interest_rate=Decimal("0"),
                term_months=1,
                disbursed_at=datetime.now(timezone.utc),
                maturity_date=date.today() + timedelta(days=30),
                status="active",
            )
        )
        overdue = Installment(
            id=1,
            branch_id=1,
            loan_id=1,
            installment_number=1,
            due_date=date.today() - timedelta(days=40),
            principal_due=Decimal("100"),
            interest_due=Decimal("0"),
        )
        future = Installment(
            id=2,
            branch_id=1,
            loan_id=1,
            installment_number=2,
            due_date=date.today() + timedelta(days=10),
            principal_due=Decimal("100"),
            interest_due=Decimal("0"),
        )
        db.add_all([overdue, future])
        db.flush()
        repayment = Repayment(
            id=1,
            branch_id=1,
            loan_id=1,
            external_reference="PAY-1",
            amount=Decimal("25"),
            paid_at=datetime.now(timezone.utc),
        )
        db.add(repayment)
        db.flush()
        db.add(
            RepaymentAllocation(
                id=1,
                branch_id=1,
                repayment_id=1,
                installment_id=1,
                amount=Decimal("25"),
            )
        )
        db.add_all(
            [
                LoanDelinquencySnapshot(
                    branch_id=1,
                    loan_id=3,
                    snapshot_date=date.today() - timedelta(days=90),
                    outstanding_amount=Decimal("100"),
                    overdue_amount=Decimal("50"),
                    days_past_due=45,
                    delinquency_bucket="30-59",
                    loan_status="active",
                ),
                LoanDelinquencySnapshot(
                    branch_id=1,
                    loan_id=3,
                    snapshot_date=date.today(),
                    outstanding_amount=Decimal("100"),
                    overdue_amount=Decimal("100"),
                    days_past_due=95,
                    delinquency_bucket="90+",
                    loan_status="active",
                ),
            ]
        )
        db.commit()

    def override_db():
        with TestingSession() as db:
            yield db

    branch_user = AppUser(id=10, username="officer", role="loan_officer", branch_id=1, password_hash="unused")
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: branch_user
    client = TestClient(app)
    yield client
    client.close()
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_summary_and_risk_are_branch_scoped(api: TestClient) -> None:
    summary = api.get("/api/v1/portfolio/summary").json()
    assert summary["total_loans"] == 2
    assert summary["total_principal"] == "300.00"
    assert summary["total_outstanding"] == "175.00"
    assert summary["overdue_installments"] == 1
    assert summary["par_30_amount"] == "75.00"
    assert summary["query_id"] > 0

    risk_response = api.get("/api/v1/analytics/at-risk")
    assert risk_response.headers["x-audit-id"]
    at_risk = risk_response.json()
    assert len(at_risk) == 1
    assert at_risk[0]["overdue_amount"] == "75.00"
    assert at_risk[0]["days_past_due"] == 40
    assert "DAYS_PAST_DUE_30_PLUS" in at_risk[0]["reason_codes"]

    override = api.post(
        "/api/v1/analytics/risk-assessments/1/override",
        json={"probability": "0.9000", "risk_band": "high", "reason": "Member confirmed income disruption."},
    )
    assert override.status_code == 200
    refreshed_risk = api.get("/api/v1/analytics/at-risk").json()
    assert refreshed_risk[0]["probability"] == "0.9000"
    assert refreshed_risk[0]["risk_band"] == "high"
    assert "HUMAN_OVERRIDE" in refreshed_risk[0]["reason_codes"]

    denied = api.get("/api/v1/portfolio/summary?branch_id=2")
    assert denied.status_code == 403


def test_admin_bootstrap_is_token_gated_and_one_time(api: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(config, "ADMIN_BOOTSTRAP_TOKEN", "test-token-" + "x" * 48)
    payload = {
        "username": "first-admin",
        "password": "a-unique-test-password",
        "role": "admin",
        "branch_id": None,
    }

    denied = api.post("/api/v1/_bootstrap/admin", json=payload)
    assert denied.status_code == 404

    already_initialized = api.post(
        "/api/v1/_bootstrap/admin",
        headers={"X-Admin-Bootstrap-Token": config.ADMIN_BOOTSTRAP_TOKEN},
        json=payload,
    )
    assert already_initialized.status_code == 409


def test_roll_rate_uses_point_in_time_snapshots(api: TestClient) -> None:
    start = date.today() - timedelta(days=90)
    end = date.today()
    response = api.get(
        "/api/v1/analytics/roll-rates",
        params={"from_date": start.isoformat(), "to_date": end.isoformat()},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["eligible_loans"] == 1
    assert result["rolled_to_90_plus"] == 1
    assert result["roll_rate_to_90_plus"] == "1.0000"


def test_repayment_allocates_to_oldest_unpaid_installment(api: TestClient) -> None:
    response = api.post("/api/v1/loans/1/repayments", json={"amount": "75.00"})
    assert response.status_code == 201
    assert response.json()["remaining_scheduled_balance"] == "100.00"
    loan = api.get("/api/v1/loans/1").json()
    assert loan["installments"][0]["outstanding"] == "0.00"
    assert loan["installments"][1]["outstanding"] == "100.00"
    action = api.post(
        "/api/v1/loans/1/collection-actions",
        json={
            "action_type": "call",
            "outcome": "promise_to_pay",
            "notes": "Member requested follow-up next week.",
        },
    )
    assert action.status_code == 201
    history = api.get("/api/v1/loans/1/collection-actions")
    assert history.status_code == 200
    assert history.json()[0]["outcome"] == "promise_to_pay"


def test_loan_cannot_be_read_from_another_branch(api: TestClient) -> None:
    response = api.get("/api/v1/loans/2")
    assert response.status_code == 403


def test_frontend_cors_and_branch_filtered_repayment_trends(api: TestClient) -> None:
    preflight = api.options(
        "/api/v1/portfolio/summary",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"

    trend = api.get("/api/v1/analytics/repayment-trends?months=12").json()
    assert trend["query_id"] > 0
    forbidden = api.get("/api/v1/analytics/repayment-trends?branch_id=2")
    assert forbidden.status_code == 403


def test_assistant_accepts_list_valued_tool_result(api: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(config, "AI_BASE_URL", "http://model.test/v1")
    monkeypatch.setattr(config, "AI_MODEL", "test-model")

    class FakeResponse:
        def __init__(self, value):
            self.value = value

        def raise_for_status(self):
            return None

        def json(self):
            return self.value

    class FakeAsyncClient:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def post(self, url, json, headers):
            assert url == "http://model.test/v1/chat/completions"
            assert headers["Content-Type"] == "application/json"
            assert json["chat_template_kwargs"] == {"enable_thinking": False}
            if any(message["role"] == "tool" for message in json["messages"]):
                assert json["max_tokens"] == 256
                return FakeResponse({"choices": [{"message": {"content": "One loan needs follow-up."}}]})
            assert json["max_tokens"] == 320
            return FakeResponse(
                {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "tool_calls": [
                                    {
                                        "id": "call-risk",
                                        "function": {
                                            "name": "list_at_risk_loans",
                                            "arguments": '{"limit":5}',
                                        },
                                    }
                                ]
                            }
                        }
                    ]
                }
            )

    monkeypatch.setattr("app.main.httpx.AsyncClient", FakeAsyncClient)
    response = api.post("/api/v1/assistant/ask", json={"question": "Which loans need attention?"})

    assert response.status_code == 200
    result = response.json()
    assert result["tool"] == "list_at_risk_loans"
    assert isinstance(result["data"], list)
    assert result["data"][0]["loan_number"] == "L-1"


def test_csv_import_is_transactional(api: TestClient) -> None:
    admin = AppUser(id=99, username="admin", role="admin", branch_id=None, password_hash="unused")
    app.dependency_overrides[get_current_user] = lambda: admin
    content = b"id,code,name,county,is_active\n3,C,Branch C,,true\n"

    imported = api.post(
        "/api/v1/imports/branches",
        files={"file": ("branches.csv", content, "text/csv")},
    )
    assert imported.status_code == 201
    assert imported.json()["imported_rows"] == 1

    duplicate = api.post(
        "/api/v1/imports/branches",
        files={"file": ("duplicate.csv", content, "text/csv")},
    )
    assert duplicate.status_code == 201
    assert duplicate.json()["status"] == "already_imported"

    conflict = api.post(
        "/api/v1/imports/branches",
        files={"file": ("conflict.csv", content.replace(b"Branch C", b"Branch D"), "text/csv")},
    )
    assert conflict.status_code == 409
    assert len(api.get("/api/v1/branches").json()) == 3


def test_assistant_fails_explicitly_without_local_model_configuration(
    api: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app import config

    monkeypatch.setattr(config, "AI_BASE_URL", "")
    response = api.post(
        "/api/v1/assistant/ask",
        json={"question": "What is the current PAR 30?"},
    )
    assert response.status_code == 503
    assert "AI_BASE_URL" in response.json()["detail"]


@pytest.mark.parametrize(
    "database_url",
    [
        "postgresql+asyncpg://app:secret%40pass@example.test:5432/sacco?sslmode=require",
        "postgresql://app:secret%40pass@example.test:5432/sacco?sslmode=require",
    ],
)
def test_postgresql_database_url_is_normalized_for_sync_sqlalchemy(database_url: str) -> None:
    from sqlalchemy.engine import make_url

    from app.config import normalize_database_url

    normalized = normalize_database_url(database_url)
    parsed = make_url(normalized)
    assert parsed.drivername == "postgresql+psycopg"
    assert parsed.password == "secret@pass"
    assert parsed.query["sslmode"] == "require"
