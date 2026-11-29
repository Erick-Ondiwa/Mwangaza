from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Branch(Base):
    __tablename__ = "branches"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    county: Mapped[str | None] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Member(Base):
    __tablename__ = "members"
    __table_args__ = (
        CheckConstraint("length(member_number) > 0", name="ck_member_number_nonempty"),
        Index("ix_members_branch_number", "branch_id", "member_number", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"), index=True)
    member_number: Mapped[str] = mapped_column(String(48))
    full_name: Mapped[str] = mapped_column(String(160))
    phone_number: Mapped[str | None] = mapped_column(String(32))
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    branch: Mapped[Branch] = relationship()
    loans: Mapped[list["Loan"]] = relationship(back_populates="member")


class AppUser(Base):
    __tablename__ = "app_users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    role: Mapped[str] = mapped_column(String(32), default="analyst")
    branch_id: Mapped[int | None] = mapped_column(ForeignKey("branches.id"), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    branch: Mapped[Branch | None] = relationship()


class Loan(Base):
    __tablename__ = "loans"
    __table_args__ = (
        CheckConstraint("principal > 0", name="ck_loan_principal_positive"),
        CheckConstraint("annual_interest_rate >= 0", name="ck_loan_rate_nonnegative"),
        CheckConstraint("term_months > 0", name="ck_loan_term_positive"),
        Index("ix_loans_branch_status", "branch_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    loan_number: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id"), index=True)
    principal: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    annual_interest_rate: Mapped[Decimal] = mapped_column(Numeric(7, 4), default=0)
    term_months: Mapped[int] = mapped_column(Integer)
    disbursed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    maturity_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(24), default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    branch: Mapped[Branch] = relationship()
    member: Mapped[Member] = relationship(back_populates="loans")
    installments: Mapped[list["Installment"]] = relationship(
        back_populates="loan", cascade="all, delete-orphan"
    )
    repayments: Mapped[list["Repayment"]] = relationship(
        back_populates="loan", cascade="all, delete-orphan"
    )


class Installment(Base):
    __tablename__ = "installments"
    __table_args__ = (
        CheckConstraint("principal_due >= 0", name="ck_installment_principal_nonnegative"),
        CheckConstraint("interest_due >= 0", name="ck_installment_interest_nonnegative"),
        Index("ix_installments_loan_due", "loan_id", "due_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"), index=True)
    loan_id: Mapped[int] = mapped_column(ForeignKey("loans.id"), index=True)
    installment_number: Mapped[int] = mapped_column(Integer)
    due_date: Mapped[date] = mapped_column(Date)
    principal_due: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    interest_due: Mapped[Decimal] = mapped_column(Numeric(14, 2))

    loan: Mapped[Loan] = relationship(back_populates="installments")
    allocations: Mapped[list["RepaymentAllocation"]] = relationship(back_populates="installment")


class Repayment(Base):
    __tablename__ = "repayments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_repayment_amount_positive"),
        Index("ix_repayments_loan_paid_at", "loan_id", "paid_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"), index=True)
    loan_id: Mapped[int] = mapped_column(ForeignKey("loans.id"), index=True)
    external_reference: Mapped[str | None] = mapped_column(String(100), unique=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    channel: Mapped[str | None] = mapped_column(String(32))

    loan: Mapped[Loan] = relationship(back_populates="repayments")
    allocations: Mapped[list["RepaymentAllocation"]] = relationship(
        back_populates="repayment", cascade="all, delete-orphan"
    )


class RepaymentAllocation(Base):
    __tablename__ = "repayment_allocations"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_allocation_amount_positive"),
        Index("ix_allocations_installment", "installment_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"), index=True)
    repayment_id: Mapped[int] = mapped_column(ForeignKey("repayments.id"), index=True)
    installment_id: Mapped[int] = mapped_column(ForeignKey("installments.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))

    repayment: Mapped[Repayment] = relationship(back_populates="allocations")
    installment: Mapped[Installment] = relationship(back_populates="allocations")


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"
    __table_args__ = (
        CheckConstraint("probability >= 0 AND probability <= 1", name="ck_risk_probability_range"),
        Index("ix_risk_loan_assessed", "loan_id", "assessed_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"), index=True)
    loan_id: Mapped[int] = mapped_column(ForeignKey("loans.id"), index=True)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    probability: Mapped[Decimal] = mapped_column(Numeric(5, 4))
    risk_band: Mapped[str] = mapped_column(String(16))
    reason_codes: Mapped[str] = mapped_column(Text)
    model_version: Mapped[str] = mapped_column(String(64))
    override_probability: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    override_band: Mapped[str | None] = mapped_column(String(16))
    override_reason: Mapped[str | None] = mapped_column(Text)
    overridden_by: Mapped[int | None] = mapped_column(ForeignKey("app_users.id"))
    overridden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    loan: Mapped[Loan] = relationship()


class CollectionAction(Base):
    __tablename__ = "collection_actions"
    __table_args__ = (
        Index("ix_collection_loan_time", "loan_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"), index=True)
    loan_id: Mapped[int] = mapped_column(ForeignKey("loans.id"), index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("app_users.id"))
    action_type: Mapped[str] = mapped_column(String(32))
    outcome: Mapped[str] = mapped_column(String(32))
    notes: Mapped[str | None] = mapped_column(Text)
    next_follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class LoanDelinquencySnapshot(Base):
    __tablename__ = "loan_delinquency_snapshots"
    __table_args__ = (
        UniqueConstraint("loan_id", "snapshot_date", name="uq_loan_snapshot_date"),
        Index("ix_snapshots_branch_date", "branch_id", "snapshot_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"), index=True)
    loan_id: Mapped[int] = mapped_column(ForeignKey("loans.id"), index=True)
    snapshot_date: Mapped[date] = mapped_column(Date)
    outstanding_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    overdue_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    days_past_due: Mapped[int] = mapped_column(Integer)
    delinquency_bucket: Mapped[str] = mapped_column(String(16))
    loan_status: Mapped[str] = mapped_column(String(24))

    loan: Mapped[Loan] = relationship()


class ImportBatch(Base):
    __tablename__ = "import_batches"
    __table_args__ = (
        UniqueConstraint("entity", "content_sha256", name="uq_import_entity_content"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    entity: Mapped[str] = mapped_column(String(48))
    filename: Mapped[str] = mapped_column(String(255))
    content_sha256: Mapped[str] = mapped_column(String(64))
    row_count: Mapped[int] = mapped_column(Integer)
    imported_by: Mapped[int] = mapped_column(ForeignKey("app_users.id"))
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    status: Mapped[str] = mapped_column(String(24), default="completed")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_actor_time", "actor_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("app_users.id"))
    action: Mapped[str] = mapped_column(String(80))
    resource_type: Mapped[str] = mapped_column(String(64))
    resource_id: Mapped[str | None] = mapped_column(String(80))
    details: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
