from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    AppUser,
    Installment,
    Loan,
    Repayment,
    RepaymentAllocation,
    RiskAssessment,
)

ZERO = Decimal("0.00")


def scoped_loans(db: Session, user: AppUser, branch_id: int | None = None):
    query = select(Loan)
    if user.role != "admin":
        if user.branch_id is None:
            return []
        query = query.where(Loan.branch_id == user.branch_id)
    elif branch_id is not None:
        query = query.where(Loan.branch_id == branch_id)
    return list(db.scalars(query.order_by(Loan.id)))


def installment_balances(db: Session, loan_ids: list[int]) -> dict[int, list[dict]]:
    if not loan_ids:
        return {}
    paid = (
        select(
            RepaymentAllocation.installment_id.label("installment_id"),
            func.sum(RepaymentAllocation.amount).label("amount_paid"),
        )
        .group_by(RepaymentAllocation.installment_id)
        .subquery()
    )
    rows = db.execute(
        select(Installment, func.coalesce(paid.c.amount_paid, 0))
        .outerjoin(paid, paid.c.installment_id == Installment.id)
        .where(Installment.loan_id.in_(loan_ids))
        .order_by(Installment.loan_id, Installment.due_date, Installment.installment_number)
    )
    balances: dict[int, list[dict]] = defaultdict(list)
    for installment, amount_paid in rows:
        amount_due = Decimal(installment.principal_due) + Decimal(installment.interest_due)
        outstanding = max(ZERO, amount_due - Decimal(amount_paid))
        balances[installment.loan_id].append(
            {
                "installment": installment,
                "amount_due": amount_due,
                "amount_paid": Decimal(amount_paid),
                "outstanding": outstanding,
            }
        )
    return balances


def risk_rows(
    db: Session,
    user: AppUser,
    branch_id: int | None = None,
    include_overrides: bool = True,
) -> list[dict]:
    loans = scoped_loans(db, user, branch_id)
    balances = installment_balances(db, [loan.id for loan in loans])
    assessments = {}
    if loans:
        for assessment in db.scalars(
            select(RiskAssessment)
            .where(RiskAssessment.loan_id.in_([loan.id for loan in loans]))
            .order_by(RiskAssessment.assessed_at.desc(), RiskAssessment.id.desc())
        ):
            assessments.setdefault(assessment.loan_id, assessment)
    results = []
    today = date.today()
    for loan in loans:
        if loan.status != "active":
            continue
        installment_rows = balances.get(loan.id, [])
        outstanding = sum((row["outstanding"] for row in installment_rows), ZERO)
        overdue_rows = [
            row
            for row in installment_rows
            if row["installment"].due_date < today and row["outstanding"] > 0
        ]
        overdue = sum((row["outstanding"] for row in overdue_rows), ZERO)
        days_past_due = max(
            ((today - row["installment"].due_date).days for row in overdue_rows),
            default=0,
        )
        if outstanding <= 0 or overdue <= 0:
            probability = Decimal("0.0500") if outstanding > 0 else ZERO
        else:
            overdue_share = min(Decimal("1"), overdue / outstanding)
            probability = min(
                Decimal("0.9900"),
                Decimal("0.0500")
                + min(days_past_due, 90) * Decimal("0.0050")
                + overdue_share * Decimal("0.4500"),
            ).quantize(Decimal("0.0001"))
        band = "high" if probability >= Decimal("0.60") else "medium" if probability >= Decimal("0.25") else "low"
        reasons = []
        if days_past_due >= 30:
            reasons.append("DAYS_PAST_DUE_30_PLUS")
        if overdue > 0:
            reasons.append("UNPAID_OVERDUE_INSTALLMENT")
        if outstanding > 0 and overdue / outstanding >= Decimal("0.5"):
            reasons.append("OVERDUE_SHARE_50_PLUS")
        if not reasons:
            reasons.append("NO_CURRENT_DELINQUENCY")
        latest = assessments.get(loan.id)
        if include_overrides and latest is not None and latest.override_probability is not None:
            probability = Decimal(latest.override_probability)
            band = latest.override_band or band
            reasons.append("HUMAN_OVERRIDE")
        results.append(
            {
                "loan": loan,
                "outstanding_amount": outstanding.quantize(Decimal("0.01")),
                "overdue_amount": overdue.quantize(Decimal("0.01")),
                "days_past_due": days_past_due,
                "probability": probability,
                "risk_band": band,
                "reason_codes": reasons,
            }
        )
    return results


def portfolio_summary(db: Session, user: AppUser, branch_id: int | None = None) -> dict:
    loans = scoped_loans(db, user, branch_id)
    balances = installment_balances(db, [loan.id for loan in loans])
    today = date.today()
    total_outstanding = ZERO
    overdue_installments = 0
    overdue_amount = ZERO
    par_30 = ZERO
    for loan in loans:
        for row in balances.get(loan.id, []):
            balance = row["outstanding"]
            if balance <= 0:
                continue
            total_outstanding += balance
            due_date = row["installment"].due_date
            if due_date < today:
                overdue_installments += 1
                overdue_amount += balance
                if (today - due_date).days >= 30:
                    par_30 += balance
    active = [loan for loan in loans if loan.status == "active"]
    ratio = (par_30 / total_outstanding) if total_outstanding > 0 else ZERO
    return {
        "total_loans": len(loans),
        "active_loans": len(active),
        "total_principal": sum((Decimal(loan.principal) for loan in loans), ZERO).quantize(Decimal("0.01")),
        "total_outstanding": total_outstanding.quantize(Decimal("0.01")),
        "overdue_installments": overdue_installments,
        "overdue_amount": overdue_amount.quantize(Decimal("0.01")),
        "par_30_amount": par_30.quantize(Decimal("0.01")),
        "par_30_ratio": ratio.quantize(Decimal("0.0001")),
    }


def repayment_trend(
    db: Session,
    user: AppUser,
    months: int = 12,
    branch_id: int | None = None,
) -> list[dict]:
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        month = func.to_char(Repayment.paid_at, "YYYY-MM")
    else:
        month = func.strftime("%Y-%m", Repayment.paid_at)
    query = (
        select(month.label("month"), func.sum(Repayment.amount).label("amount"), func.count(Repayment.id))
        .group_by(month)
        .order_by(month.desc())
        .limit(months)
    )
    if user.role != "admin":
        query = query.where(Repayment.branch_id == user.branch_id)
    elif branch_id is not None:
        query = query.where(Repayment.branch_id == branch_id)
    rows = db.execute(query).all()
    return [
        {"month": row[0], "amount": str(Decimal(row[1]).quantize(Decimal("0.01"))), "payments": row[2]}
        for row in reversed(rows)
    ]
