import calendar
import csv
import hashlib
import io
import json
import secrets
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Response, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Date, DateTime, Numeric, select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app import config
from app.assistant_tools import ASSISTANT_SYSTEM_PROMPT, ASSISTANT_TOOLS
from app.analytics import (
    installment_balances,
    portfolio_summary,
    repayment_trend,
    risk_rows,
    scoped_loans,
)
from app.auth import get_current_user, require_roles
from app.db import create_schema, get_db
from app.financial_context import get_public_financial_context
from app.models import (
    AppUser,
    AuditLog,
    Branch,
    CollectionAction,
    ImportBatch,
    Installment,
    Loan,
    LoanDelinquencySnapshot,
    Member,
    Repayment,
    RepaymentAllocation,
    RiskAssessment,
    utc_now,
)
from app.schemas import (
    AssistantRequest,
    AssistantResponse,
    BranchCreate,
    BranchRead,
    CollectionActionCreate,
    CollectionActionRead,
    InstallmentRead,
    LoanCreate,
    LoanRead,
    LoginRequest,
    MemberCreate,
    MemberRead,
    PortfolioSummary,
    RepaymentCreate,
    RiskOverride,
    RiskLoanRead,
    TokenResponse,
    UserCreate,
    UserRead,
)
from app.security import create_access_token, hash_password, verify_password


@asynccontextmanager
async def lifespan(_: FastAPI):
    create_schema()
    yield


app = FastAPI(
    title="African Enterprise Intelligence API",
    version="0.1.0",
    description="Governed SACCO and microfinance loan-portfolio analytics.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["X-Audit-Id", "X-As-Of"],
)

CSV_MODELS = {
    "branches": Branch,
    "members": Member,
    "loans": Loan,
    "installments": Installment,
    "repayments": Repayment,
    "repayment_allocations": RepaymentAllocation,
}

def audit(
    db: Session,
    user: AppUser,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    details: dict | None = None,
) -> AuditLog:
    record = AuditLog(
        actor_id=user.id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=json.dumps(details or {}, separators=(",", ":"), default=str),
    )
    db.add(record)
    return record


def _validate_import_references(db: Session, entity: str, rows: list) -> None:
    if entity == "loans":
        member_ids = {row.member_id for row in rows}
        member_branches = dict(
            db.execute(select(Member.id, Member.branch_id).where(Member.id.in_(member_ids))).all()
        ) if member_ids else {}
        for row_number, row in enumerate(rows, start=2):
            if member_branches.get(row.member_id) != row.branch_id:
                raise HTTPException(
                    status_code=422,
                    detail=f"CSV row {row_number} references a member outside its declared branch.",
                )
    elif entity in {"installments", "repayments"}:
        loan_ids = {row.loan_id for row in rows}
        loan_branches = dict(
            db.execute(select(Loan.id, Loan.branch_id).where(Loan.id.in_(loan_ids))).all()
        ) if loan_ids else {}
        for row_number, row in enumerate(rows, start=2):
            if loan_branches.get(row.loan_id) != row.branch_id:
                raise HTTPException(
                    status_code=422,
                    detail=f"CSV row {row_number} references a loan outside its declared branch.",
                )
    elif entity == "repayment_allocations":
        repayment_ids = {row.repayment_id for row in rows}
        installment_ids = {row.installment_id for row in rows}
        repayments = {
            repayment_id: (branch_id, loan_id)
            for repayment_id, branch_id, loan_id in db.execute(
                select(Repayment.id, Repayment.branch_id, Repayment.loan_id).where(
                    Repayment.id.in_(repayment_ids)
                )
            ).all()
        } if repayment_ids else {}
        installments = {
            installment_id: (branch_id, loan_id)
            for installment_id, branch_id, loan_id in db.execute(
                select(Installment.id, Installment.branch_id, Installment.loan_id).where(
                    Installment.id.in_(installment_ids)
                )
            ).all()
        } if installment_ids else {}
        for row_number, row in enumerate(rows, start=2):
            repayment = repayments.get(row.repayment_id)
            installment = installments.get(row.installment_id)
            if (
                repayment is None
                or installment is None
                or repayment != installment
                or repayment[0] != row.branch_id
            ):
                raise HTTPException(
                    status_code=422,
                    detail=f"CSV row {row_number} allocation crosses a loan or branch boundary.",
                )


def ensure_branch_access(user: AppUser, branch_id: int) -> None:
    if user.role != "admin" and user.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Branch access denied.")


def _loan_read(db: Session, loan: Loan, rows: list[dict]) -> LoanRead:
    outstanding = sum((row["outstanding"] for row in rows), Decimal("0.00"))
    return LoanRead(
        id=loan.id,
        loan_number=loan.loan_number,
        branch_id=loan.branch_id,
        member_id=loan.member_id,
        member_number=loan.member.member_number,
        principal=loan.principal,
        term_months=loan.term_months,
        disbursed_at=loan.disbursed_at,
        maturity_date=loan.maturity_date,
        status=loan.status,
        outstanding=outstanding.quantize(Decimal("0.01")),
        installments=[
            InstallmentRead(
                installment_number=row["installment"].installment_number,
                due_date=row["installment"].due_date,
                amount_due=row["amount_due"],
                amount_paid=row["amount_paid"],
                outstanding=row["outstanding"],
            )
            for row in rows
        ],
    )


def _add_months(day: date, months: int) -> date:
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def _risk_response(row: dict) -> RiskLoanRead:
    loan = row["loan"]
    return RiskLoanRead(
        loan_id=loan.id,
        loan_number=loan.loan_number,
        branch_id=loan.branch_id,
        member_number=loan.member.member_number,
        outstanding_amount=row["outstanding_amount"],
        overdue_amount=row["overdue_amount"],
        days_past_due=row["days_past_due"],
        probability=row["probability"],
        risk_band=row["risk_band"],
        reason_codes=row["reason_codes"],
    )


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/api/v1/_bootstrap/admin", response_model=UserRead, status_code=201)
def bootstrap_admin(
    payload: UserCreate,
    token: str | None = Header(default=None, alias="X-Admin-Bootstrap-Token"),
    db: Session = Depends(get_db),
) -> AppUser:
    expected_token = config.ADMIN_BOOTSTRAP_TOKEN
    if len(expected_token) < 32 or token is None or not secrets.compare_digest(expected_token, token):
        raise HTTPException(status_code=404, detail="Not found.")
    if payload.role != "admin" or payload.branch_id is not None:
        raise HTTPException(status_code=422, detail="Bootstrap only creates an unassigned administrator.")
    if db.scalar(select(AppUser.id).where(AppUser.role == "admin")) is not None:
        raise HTTPException(status_code=409, detail="An administrator already exists.")

    user = AppUser(
        username=payload.username,
        password_hash=hash_password(payload.password),
        role="admin",
        branch_id=None,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Username already exists.") from exc
    return user


@app.post("/api/v1/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    if len(config.JWT_SECRET) < 32:
        raise HTTPException(status_code=503, detail="Authentication is not configured; set JWT_SECRET.")
    user = db.scalar(select(AppUser).where(AppUser.username == payload.username))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")
    token, expires_in = create_access_token(user.id)
    audit(db, user, "login", "user", str(user.id))
    db.commit()
    return TokenResponse(access_token=token, expires_in=expires_in)


@app.get("/api/v1/auth/me", response_model=UserRead)
def who_am_i(user: AppUser = Depends(get_current_user)) -> AppUser:
    return user


@app.post("/api/v1/admin/users", response_model=UserRead, status_code=201)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_roles("admin")),
) -> AppUser:
    if payload.role != "admin" and payload.branch_id is None:
        raise HTTPException(status_code=422, detail="Non-admin users must be assigned to a branch.")
    if payload.branch_id is not None and db.get(Branch, payload.branch_id) is None:
        raise HTTPException(status_code=404, detail="Branch not found.")
    new_user = AppUser(
        username=payload.username,
        password_hash=hash_password(payload.password),
        role=payload.role,
        branch_id=payload.branch_id,
    )
    db.add(new_user)
    try:
        db.flush()
        audit(db, user, "create", "user", str(new_user.id))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Username already exists.") from exc
    return new_user


@app.get("/api/v1/branches", response_model=list[BranchRead])
def list_branches(
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
) -> list[Branch]:
    query = select(Branch).order_by(Branch.name)
    if user.role != "admin":
        if user.branch_id is None:
            raise HTTPException(status_code=403, detail="User has no assigned branch.")
        query = query.where(Branch.id == user.branch_id)
    return list(db.scalars(query))


@app.post("/api/v1/branches", response_model=BranchRead, status_code=201)
def create_branch(
    payload: BranchCreate,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_roles("admin")),
) -> Branch:
    branch = Branch(**payload.model_dump())
    db.add(branch)
    try:
        db.flush()
        audit(db, user, "create", "branch", str(branch.id))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Branch code already exists.") from exc
    db.refresh(branch)
    return branch


@app.post("/api/v1/members", status_code=201)
def create_member(
    payload: MemberCreate,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_roles("admin", "loan_officer")),
) -> dict:
    ensure_branch_access(user, payload.branch_id)
    if db.get(Branch, payload.branch_id) is None:
        raise HTTPException(status_code=404, detail="Branch not found.")
    member = Member(**payload.model_dump(exclude_none=True))
    db.add(member)
    try:
        db.flush()
        audit(db, user, "create", "member", str(member.id))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Member number already exists in this branch.") from exc
    return {"id": member.id, "member_number": member.member_number, "branch_id": member.branch_id}


@app.get("/api/v1/members", response_model=list[MemberRead])
def list_members(
    search: str | None = Query(default=None, min_length=1, max_length=120),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_roles("admin", "loan_officer")),
) -> list[Member]:
    query = select(Member).order_by(Member.member_number)
    if user.role != "admin":
        query = query.where(Member.branch_id == user.branch_id)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.where(
            (Member.member_number.ilike(pattern)) | (Member.full_name.ilike(pattern))
        )
    members = list(db.scalars(query.limit(limit)))
    audit(
        db,
        user,
        "query",
        "members",
        details={"search": bool(search), "limit": limit, "branch_id": user.branch_id},
    )
    db.commit()
    return members


@app.get("/api/v1/members/{member_id}", response_model=MemberRead)
def get_member(
    member_id: int,
    response: Response,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_roles("admin", "loan_officer")),
) -> Member:
    member = db.get(Member, member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Member not found.")
    ensure_branch_access(user, member.branch_id)
    entry = audit(db, user, "query", "member", str(member.id))
    db.flush()
    response.headers["X-Audit-Id"] = str(entry.id)
    response.headers["X-As-Of"] = utc_now().isoformat()
    db.commit()
    return member


@app.post("/api/v1/loans", response_model=LoanRead, status_code=201)
def create_loan(
    payload: LoanCreate,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_roles("admin", "loan_officer")),
) -> LoanRead:
    ensure_branch_access(user, payload.branch_id)
    member = db.get(Member, payload.member_id)
    if member is None or member.branch_id != payload.branch_id:
        raise HTTPException(status_code=404, detail="Member not found in the selected branch.")
    disbursed = payload.disbursed_at.date()
    monthly_principal = (payload.principal / payload.term_months).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    total_interest = (
        payload.principal
        * payload.annual_interest_rate
        * Decimal(payload.term_months)
        / Decimal("1200")
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    monthly_interest = (total_interest / payload.term_months).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    loan = Loan(
        loan_number=payload.loan_number,
        branch_id=payload.branch_id,
        member_id=payload.member_id,
        principal=payload.principal,
        annual_interest_rate=payload.annual_interest_rate,
        term_months=payload.term_months,
        disbursed_at=payload.disbursed_at,
        maturity_date=_add_months(disbursed, payload.term_months),
        status="active",
    )
    db.add(loan)
    try:
        db.flush()
        principal_assigned = Decimal("0.00")
        interest_assigned = Decimal("0.00")
        for number in range(1, payload.term_months + 1):
            principal_due = (
                payload.principal - principal_assigned
                if number == payload.term_months
                else monthly_principal
            )
            interest_due = (
                total_interest - interest_assigned
                if number == payload.term_months
                else monthly_interest
            )
            db.add(
                Installment(
                    branch_id=loan.branch_id,
                    loan_id=loan.id,
                    installment_number=number,
                    due_date=_add_months(disbursed, number),
                    principal_due=principal_due,
                    interest_due=interest_due,
                )
            )
            principal_assigned += principal_due
            interest_assigned += interest_due
        db.flush()
        rows = installment_balances(db, [loan.id]).get(loan.id, [])
        result = _loan_read(db, loan, rows)
        audit(db, user, "create", "loan", str(loan.id))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Loan number already exists.") from exc
    return result


@app.get("/api/v1/loans", response_model=list[LoanRead])
def list_loans(
    response: Response,
    status_filter: Annotated[str | None, Query(alias="status", pattern="^(active|closed|defaulted)$")] = None,
    branch_id: int | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
) -> list[LoanRead]:
    if branch_id is not None:
        ensure_branch_access(user, branch_id)
    loans = scoped_loans(db, user, branch_id)
    if status_filter:
        loans = [loan for loan in loans if loan.status == status_filter]
    page = loans[offset : offset + limit]
    rows = installment_balances(db, [loan.id for loan in page])
    result = [_loan_read(db, loan, rows.get(loan.id, [])) for loan in page]
    entry = audit(
        db,
        user,
        "query",
        "loans",
        details={"branch_id": branch_id, "status": status_filter, "limit": limit, "offset": offset},
    )
    db.flush()
    response.headers["X-Audit-Id"] = str(entry.id)
    response.headers["X-As-Of"] = utc_now().isoformat()
    db.commit()
    return result


@app.get("/api/v1/loans/{loan_id}", response_model=LoanRead)
def get_loan(
    loan_id: int,
    response: Response,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
) -> LoanRead:
    loan = db.scalar(
        select(Loan).options(joinedload(Loan.member)).where(Loan.id == loan_id)
    )
    if loan is None:
        raise HTTPException(status_code=404, detail="Loan not found.")
    ensure_branch_access(user, loan.branch_id)
    rows = installment_balances(db, [loan.id]).get(loan.id, [])
    result = _loan_read(db, loan, rows)
    entry = audit(db, user, "query", "loan", str(loan.id))
    db.flush()
    response.headers["X-Audit-Id"] = str(entry.id)
    response.headers["X-As-Of"] = utc_now().isoformat()
    db.commit()
    return result


@app.get("/api/v1/loans/{loan_id}/collection-actions", response_model=list[CollectionActionRead])
def list_collection_actions(
    loan_id: int,
    response: Response,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_roles("admin", "loan_officer")),
) -> list[CollectionAction]:
    loan = db.get(Loan, loan_id)
    if loan is None:
        raise HTTPException(status_code=404, detail="Loan not found.")
    ensure_branch_access(user, loan.branch_id)
    actions = list(
        db.scalars(
            select(CollectionAction)
            .where(CollectionAction.loan_id == loan_id)
            .order_by(CollectionAction.created_at.desc(), CollectionAction.id.desc())
        )
    )
    entry = audit(db, user, "query", "collection_actions", str(loan_id))
    db.flush()
    response.headers["X-Audit-Id"] = str(entry.id)
    response.headers["X-As-Of"] = utc_now().isoformat()
    db.commit()
    return actions


@app.post(
    "/api/v1/loans/{loan_id}/collection-actions",
    response_model=CollectionActionRead,
    status_code=201,
)
def create_collection_action(
    loan_id: int,
    payload: CollectionActionCreate,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_roles("admin", "loan_officer")),
) -> CollectionAction:
    loan = db.get(Loan, loan_id)
    if loan is None:
        raise HTTPException(status_code=404, detail="Loan not found.")
    ensure_branch_access(user, loan.branch_id)
    action = CollectionAction(
        branch_id=loan.branch_id,
        loan_id=loan.id,
        actor_id=user.id,
        **payload.model_dump(),
    )
    db.add(action)
    db.flush()
    audit(db, user, "create", "collection_action", str(action.id), {"loan_id": loan.id})
    db.commit()
    return action


@app.post("/api/v1/loans/{loan_id}/repayments", status_code=201)
def record_repayment(
    loan_id: int,
    payload: RepaymentCreate,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_roles("admin", "loan_officer")),
) -> dict:
    loan = db.scalar(select(Loan).options(joinedload(Loan.member)).where(Loan.id == loan_id))
    if loan is None:
        raise HTTPException(status_code=404, detail="Loan not found.")
    ensure_branch_access(user, loan.branch_id)
    if loan.status != "active":
        raise HTTPException(status_code=409, detail="Repayments can only be recorded for active loans.")

    installments = list(
        db.scalars(
            select(Installment)
            .where(Installment.loan_id == loan.id)
            .order_by(Installment.due_date, Installment.installment_number)
            .with_for_update()
        )
    )
    paid_by_installment = dict(
        db.execute(
            select(
                RepaymentAllocation.installment_id,
                func.sum(RepaymentAllocation.amount),
            )
            .where(RepaymentAllocation.installment_id.in_([item.id for item in installments]))
            .group_by(RepaymentAllocation.installment_id)
        ).all()
    ) if installments else {}
    remaining = {
        item.id: max(
            Decimal("0.00"),
            Decimal(item.principal_due)
            + Decimal(item.interest_due)
            - Decimal(paid_by_installment.get(item.id) or 0),
        )
        for item in installments
    }
    if payload.amount > sum(remaining.values(), Decimal("0.00")):
        raise HTTPException(status_code=422, detail="Repayment exceeds the loan's remaining scheduled balance.")

    repayment = Repayment(
        branch_id=loan.branch_id,
        loan_id=loan.id,
        external_reference=payload.external_reference,
        amount=payload.amount,
        paid_at=payload.paid_at or utc_now(),
        channel=payload.channel,
    )
    db.add(repayment)
    try:
        db.flush()
        unallocated = payload.amount
        for installment in installments:
            allocation = min(unallocated, remaining[installment.id])
            if allocation > 0:
                db.add(
                    RepaymentAllocation(
                        branch_id=loan.branch_id,
                        repayment_id=repayment.id,
                        installment_id=installment.id,
                        amount=allocation,
                    )
                )
                unallocated -= allocation
            if unallocated == 0:
                break
        db.flush()
        audit(db, user, "create", "repayment", str(repayment.id), {"loan_id": loan.id})
        outstanding_after = sum(remaining.values(), Decimal("0.00")) - payload.amount
        if outstanding_after <= 0:
            loan.status = "closed"
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Repayment reference already exists.") from exc

    return {
        "id": repayment.id,
        "loan_id": loan.id,
        "amount": str(payload.amount),
        "allocated": str(payload.amount),
        "remaining_scheduled_balance": str(max(Decimal("0.00"), outstanding_after)),
    }


@app.get("/api/v1/portfolio/summary", response_model=PortfolioSummary)
def get_portfolio_summary(
    branch_id: int | None = None,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
) -> dict:
    if branch_id is not None:
        ensure_branch_access(user, branch_id)
    result = portfolio_summary(db, user, branch_id)
    entry = audit(
        db,
        user,
        "query",
        "portfolio_summary",
        details={"branch_id": branch_id if user.role == "admin" else user.branch_id},
    )
    db.flush()
    result["query_id"] = entry.id
    result["as_of"] = utc_now()
    db.commit()
    return result


@app.get("/api/v1/analytics/repayment-trends")
def get_repayment_trends(
    months: int = Query(default=12, ge=1, le=24),
    branch_id: int | None = None,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
) -> dict:
    if branch_id is not None:
        ensure_branch_access(user, branch_id)
    rows = repayment_trend(db, user, months, branch_id)
    entry = audit(
        db,
        user,
        "query",
        "repayment_trends",
        details={
            "months": months,
            "branch_id": branch_id if user.role == "admin" else user.branch_id,
        },
    )
    db.flush()
    timestamp = utc_now()
    db.commit()
    return {"months": rows, "query_id": entry.id, "as_of": timestamp.isoformat()}


@app.get("/api/v1/analytics/at-risk", response_model=list[RiskLoanRead])
def get_at_risk_loans(
    response: Response,
    risk_band: str | None = Query(default=None, pattern="^(low|medium|high)$"),
    limit: int = Query(default=100, ge=1, le=500),
    branch_id: int | None = None,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
) -> list[RiskLoanRead]:
    if branch_id is not None:
        ensure_branch_access(user, branch_id)
    rows = [row for row in risk_rows(db, user, branch_id) if row["overdue_amount"] > 0]
    if risk_band:
        rows = [row for row in rows if row["risk_band"] == risk_band]
    rows.sort(key=lambda row: (row["probability"], row["overdue_amount"]), reverse=True)
    entry = audit(
        db,
        user,
        "query",
        "at_risk_loans",
        details={
            "branch_id": branch_id if user.role == "admin" else user.branch_id,
            "risk_band": risk_band,
        },
    )
    db.flush()
    response.headers["X-Audit-Id"] = str(entry.id)
    response.headers["X-As-Of"] = utc_now().isoformat()
    db.commit()
    return [_risk_response(row) for row in rows[:limit]]


@app.post("/api/v1/analytics/risk/recompute")
def recompute_risk(
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_roles("admin", "analyst")),
) -> dict:
    rows = risk_rows(db, user, include_overrides=False)
    snapshot_date = date.today()
    for row in rows:
        loan = row["loan"]
        days = row["days_past_due"]
        if row["outstanding_amount"] <= 0:
            bucket = "paid"
        elif days == 0:
            bucket = "current"
        elif days < 30:
            bucket = "1-29"
        elif days < 60:
            bucket = "30-59"
        elif days < 90:
            bucket = "60-89"
        else:
            bucket = "90+"
        db.add(
            RiskAssessment(
                branch_id=loan.branch_id,
                loan_id=loan.id,
                probability=row["probability"],
                risk_band=row["risk_band"],
                reason_codes=json.dumps(row["reason_codes"]),
                model_version="rule-baseline-v1",
            )
        )
        snapshot = db.scalar(
            select(LoanDelinquencySnapshot).where(
                LoanDelinquencySnapshot.loan_id == loan.id,
                LoanDelinquencySnapshot.snapshot_date == snapshot_date,
            )
        )
        snapshot_values = {
            "branch_id": loan.branch_id,
            "outstanding_amount": row["outstanding_amount"],
            "overdue_amount": row["overdue_amount"],
            "days_past_due": days,
            "delinquency_bucket": bucket,
            "loan_status": loan.status,
        }
        if snapshot is None:
            db.add(
                LoanDelinquencySnapshot(
                    loan_id=loan.id,
                    snapshot_date=snapshot_date,
                    **snapshot_values,
                )
            )
        else:
            for name, value in snapshot_values.items():
                setattr(snapshot, name, value)
    audit(db, user, "model_run", "risk_assessments", details={"loan_count": len(rows)})
    db.commit()
    return {"assessed_loans": len(rows), "model_version": "rule-baseline-v1", "as_of": utc_now()}


@app.post("/api/v1/analytics/risk-assessments/{assessment_id}/override")
def override_risk_assessment(
    assessment_id: int,
    payload: RiskOverride,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_roles("admin", "analyst", "loan_officer")),
) -> dict:
    assessment = db.get(RiskAssessment, assessment_id)
    if assessment is None:
        raise HTTPException(status_code=404, detail="Risk assessment not found.")
    ensure_branch_access(user, assessment.branch_id)
    assessment.override_probability = payload.probability
    assessment.override_band = payload.risk_band
    assessment.override_reason = payload.reason
    assessment.overridden_by = user.id
    assessment.overridden_at = utc_now()
    audit(
        db,
        user,
        "model_override",
        "risk_assessment",
        str(assessment.id),
        {
            "model_probability": assessment.probability,
            "override_probability": payload.probability,
            "override_band": payload.risk_band,
            "reason": payload.reason,
        },
    )
    db.commit()
    return {
        "assessment_id": assessment.id,
        "loan_id": assessment.loan_id,
        "model_probability": assessment.probability,
        "override_probability": assessment.override_probability,
        "override_band": assessment.override_band,
        "override_reason": assessment.override_reason,
        "overridden_by": assessment.overridden_by,
        "overridden_at": assessment.overridden_at,
    }


@app.get("/api/v1/analytics/roll-rates")
def get_roll_rates(
    from_date: date,
    to_date: date,
    branch_id: int | None = None,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
) -> dict:
    if from_date >= to_date:
        raise HTTPException(status_code=422, detail="from_date must be earlier than to_date.")
    if branch_id is not None:
        ensure_branch_access(user, branch_id)
    query = select(LoanDelinquencySnapshot).where(
        LoanDelinquencySnapshot.snapshot_date.in_([from_date, to_date])
    )
    if branch_id is not None:
        query = query.where(LoanDelinquencySnapshot.branch_id == branch_id)
    elif user.role != "admin":
        query = query.where(LoanDelinquencySnapshot.branch_id == user.branch_id)
    snapshots = list(db.scalars(query))
    before = {item.loan_id: item for item in snapshots if item.snapshot_date == from_date}
    after = {item.loan_id: item for item in snapshots if item.snapshot_date == to_date}
    if not before or not after:
        raise HTTPException(status_code=404, detail="No snapshots found for one or both requested dates.")
    matched = [(source, after[loan_id]) for loan_id, source in before.items() if loan_id in after]
    eligible = [
        (source, target)
        for source, target in matched
        if source.delinquency_bucket not in {"90+", "paid"}
    ]
    rolled = sum(
        target.delinquency_bucket == "90+" or target.loan_status == "defaulted"
        for _, target in eligible
    )
    transitions: dict[str, dict[str, int]] = {}
    for source, target in matched:
        transitions.setdefault(source.delinquency_bucket, {})
        target_counts = transitions[source.delinquency_bucket]
        target_counts[target.delinquency_bucket] = target_counts.get(target.delinquency_bucket, 0) + 1
    rate = Decimal(rolled) / Decimal(len(eligible)) if eligible else Decimal("0")
    entry = audit(
        db,
        user,
        "query",
        "roll_rates",
        details={
            "from_date": from_date,
            "to_date": to_date,
            "branch_id": branch_id if user.role == "admin" else user.branch_id,
        },
    )
    db.flush()
    result = {
        "from_date": from_date,
        "to_date": to_date,
        "matched_loans": len(matched),
        "eligible_loans": len(eligible),
        "rolled_to_90_plus": rolled,
        "roll_rate_to_90_plus": rate.quantize(Decimal("0.0001")),
        "transitions": transitions,
        "query_id": entry.id,
        "as_of": utc_now(),
    }
    db.commit()
    return result


@app.post("/api/v1/imports/{entity}", status_code=201)
def import_csv(
    entity: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_roles("admin")),
) -> dict:
    model = CSV_MODELS.get(entity)
    if model is None:
        raise HTTPException(status_code=404, detail="Unsupported import entity.")
    content = file.file.read(config.MAX_CSV_BYTES + 1)
    if len(content) > config.MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV exceeds the 25 MiB upload limit.")
    content_sha256 = hashlib.sha256(entity.encode("utf-8") + b"\0" + content).hexdigest()
    existing_batch = db.scalar(
        select(ImportBatch).where(
            ImportBatch.entity == entity,
            ImportBatch.content_sha256 == content_sha256,
        )
    )
    if existing_batch is not None:
        audit(
            db,
            user,
            "import_replay",
            entity,
            str(existing_batch.id),
            {"content_sha256": content_sha256},
        )
        db.commit()
        return {
            "batch_id": existing_batch.id,
            "entity": entity,
            "imported_rows": existing_batch.row_count,
            "status": "already_imported",
        }
    try:
        text_content = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=422, detail="CSV must be UTF-8 encoded.") from exc
    reader = csv.DictReader(io.StringIO(text_content))
    if not reader.fieldnames:
        raise HTTPException(status_code=422, detail="CSV must include a header row.")
    columns = {column.name: column for column in model.__table__.columns}
    unknown = set(reader.fieldnames) - set(columns)
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown CSV columns: {', '.join(sorted(unknown))}.")
    required = {
        column.name
        for column in columns.values()
        if not column.nullable
        and column.default is None
        and column.server_default is None
        and not (column.primary_key and column.autoincrement == "auto")
    }
    missing = required - set(reader.fieldnames)
    if missing:
        raise HTTPException(status_code=422, detail=f"Missing required CSV columns: {', '.join(sorted(missing))}.")
    rows = []
    for row_number, raw in enumerate(reader, start=2):
        if None in raw:
            raise HTTPException(status_code=422, detail=f"CSV row {row_number} has more values than headers.")
        converted = {}
        try:
            for name, value in raw.items():
                column = columns[name]
                if value == "" and (column.default is not None or column.server_default is not None):
                    continue
                converted[name] = _parse_csv_value(value, column)
            rows.append(model(**converted))
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=422, detail=f"Invalid CSV value on row {row_number}: {exc}") from exc
    if not rows:
        raise HTTPException(status_code=422, detail="CSV contains no data rows.")
    _validate_import_references(db, entity, rows)
    try:
        db.add_all(rows)
        db.flush()
        batch = ImportBatch(
            entity=entity,
            filename=Path(file.filename or "upload.csv").name[:255],
            content_sha256=content_sha256,
            row_count=len(rows),
            imported_by=user.id,
            status="completed",
        )
        db.add(batch)
        db.flush()
        audit(db, user, "import", entity, str(batch.id), {"row_count": len(rows)})
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Import conflicts with existing data or references; the transaction was rolled back.",
        ) from exc
    return {"batch_id": batch.id, "entity": entity, "imported_rows": len(rows), "status": "completed"}


@app.post("/api/v1/assistant/ask", response_model=AssistantResponse)
async def ask_assistant(
    payload: AssistantRequest,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
) -> AssistantResponse:
    if not config.AI_BASE_URL or not config.AI_MODEL:
        raise HTTPException(status_code=503, detail="Set AI_BASE_URL and AI_MODEL to enable the local assistant.")
    headers = {"Content-Type": "application/json"}
    if config.AI_API_KEY:
        headers["Authorization"] = f"Bearer {config.AI_API_KEY}"
    request_body = {
        "model": config.AI_MODEL,
        "temperature": 0,
        "max_tokens": 320,
        "chat_template_kwargs": {"enable_thinking": False},
        "messages": [
            {"role": "system", "content": ASSISTANT_SYSTEM_PROMPT},
            {"role": "user", "content": payload.question},
        ],
        "tools": ASSISTANT_TOOLS,
        "tool_choice": "required",
    }
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            response = await client.post(
                f"{config.AI_BASE_URL}/chat/completions",
                json=request_body,
                headers=headers,
            )
            response.raise_for_status()
            completion = response.json()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Local model request failed.") from exc
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=502, detail="Local model returned an invalid response.") from exc

    try:
        message = completion["choices"][0]["message"]
        calls = message["tool_calls"]
        if len(calls) != 1:
            raise ValueError("Expected exactly one approved tool call.")
        tool = calls[0]["function"]["name"]
        arguments = json.loads(calls[0]["function"].get("arguments") or "{}")
    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=502, detail="Local model did not return one valid analytics tool call.") from exc
    if not isinstance(arguments, dict):
        raise HTTPException(status_code=502, detail="Local model returned invalid analytics tool arguments.")

    try:
        if tool == "get_portfolio_summary":
            if arguments:
                raise ValueError("This tool takes no arguments.")
            data = portfolio_summary(db, user)
        elif tool == "list_at_risk_loans":
            band = arguments.get("risk_band")
            limit = arguments.get("limit", 20)
            if set(arguments) - {"risk_band", "limit"} or band not in (None, "low", "medium", "high"):
                raise ValueError("Invalid risk-list arguments.")
            if type(limit) is not int or not 1 <= limit <= 100:
                raise ValueError("Limit must be between 1 and 100.")
            rows = [
                row
                for row in risk_rows(db, user)
                if row["overdue_amount"] > 0 and (band is None or row["risk_band"] == band)
            ]
            rows.sort(key=lambda row: (row["probability"], row["overdue_amount"]), reverse=True)
            data = [_risk_response(row).model_dump(mode="json") for row in rows[:limit]]
        elif tool == "get_repayment_trend":
            months = arguments.get("months", 12)
            if set(arguments) - {"months"} or type(months) is not int or not 1 <= months <= 24:
                raise ValueError("Months must be between 1 and 24.")
            data = repayment_trend(db, user, months)
        elif tool == "get_public_financial_context":
            indicator_code = arguments.get("indicator_code")
            start_year = arguments.get("start_year")
            end_year = arguments.get("end_year")
            if (
                set(arguments) - {"indicator_code", "start_year", "end_year"}
                or not isinstance(indicator_code, str)
                or any(value is not None and type(value) is not int for value in (start_year, end_year))
            ):
                raise ValueError("Invalid public financial-context arguments.")
            data = get_public_financial_context(indicator_code, start_year, end_year)
        else:
            raise ValueError("The model requested an unapproved tool.")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail="Public financial-context data is not installed.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    entry = audit(
        db,
        user,
        "assistant_query",
        tool,
        details={
            "question_length": len(payload.question),
            "branch_id": None if user.role == "admin" else user.branch_id,
            "model": config.AI_MODEL,
            "indicator_code": arguments.get("indicator_code") if tool == "get_public_financial_context" else None,
        },
    )
    db.flush()
    queried_at = utc_now()
    db.commit()
    serialized = json.dumps(data, default=str)
    tool_result_prefix = (
        "Verified public macro-financial data; preserve the indicator's reported units and cite "
        "the observation year and source: "
        if tool == "get_public_financial_context"
        else "Verified tool result; monetary values are in Kenyan shillings (KES): "
    )
    followup_body = {
        "model": config.AI_MODEL,
        "temperature": 0,
        "max_tokens": 256,
        "chat_template_kwargs": {"enable_thinking": False},
        "messages": [
            *request_body["messages"],
            message,
            {
                "role": "tool",
                "tool_call_id": calls[0]["id"],
                "content": f"{tool_result_prefix}{serialized}",
            },
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            response = await client.post(
                f"{config.AI_BASE_URL}/chat/completions",
                json=followup_body,
                headers=headers,
            )
            response.raise_for_status()
            answer = response.json()["choices"][0]["message"]["content"]
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Local model failed to summarize the verified result.") from exc
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="Local model returned an invalid summary.") from exc
    if not isinstance(answer, str) or not answer.strip():
        raise HTTPException(status_code=502, detail="Local model returned an empty summary.")
    return AssistantResponse(
        answer=answer,
        tool=tool,
        data=json.loads(serialized),
        query_id=entry.id,
        as_of=queried_at,
    )


def _parse_csv_value(value: str | None, column) -> object:
    column_type = column.type
    if value is None or value == "":
        if column.nullable:
            return None
        raise ValueError("required value is blank")
    if isinstance(column_type, DateTime):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    if isinstance(column_type, Date):
        return date.fromisoformat(value)
    if isinstance(column_type, Numeric):
        return Decimal(value)
    if column_type.__class__.__name__ == "Integer":
        return int(value)
    if column_type.__class__.__name__ == "Boolean":
        lowered = value.lower()
        if lowered not in {"true", "false", "1", "0"}:
            raise ValueError("boolean value must be true or false")
        return lowered in {"true", "1"}
    return value
