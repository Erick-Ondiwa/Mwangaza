from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: str
    branch_id: int | None


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=12, max_length=256)
    role: str = Field(pattern="^(admin|analyst|loan_officer)$")
    branch_id: int | None = None


class BranchCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=120)
    county: str | None = Field(default=None, max_length=120)


class MemberCreate(BaseModel):
    branch_id: int
    member_number: str = Field(min_length=1, max_length=48)
    full_name: str = Field(min_length=1, max_length=160)
    phone_number: str | None = Field(default=None, max_length=32)
    joined_at: datetime | None = None


class MemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    branch_id: int
    member_number: str
    full_name: str
    phone_number: str | None
    joined_at: datetime
    is_active: bool


class LoanCreate(BaseModel):
    loan_number: str = Field(min_length=1, max_length=48)
    branch_id: int
    member_id: int
    principal: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    annual_interest_rate: Decimal = Field(default=Decimal("0"), ge=0, le=100, max_digits=7, decimal_places=4)
    term_months: int = Field(gt=0, le=120)
    disbursed_at: datetime


class CollectionActionCreate(BaseModel):
    action_type: str = Field(pattern="^(call|sms|visit|promise_to_pay|other)$")
    outcome: str = Field(pattern="^(reached|no_answer|promise_to_pay|refused|other)$")
    notes: str | None = Field(default=None, max_length=2000)
    next_follow_up_at: datetime | None = None


class CollectionActionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    loan_id: int
    actor_id: int
    action_type: str
    outcome: str
    notes: str | None
    next_follow_up_at: datetime | None
    created_at: datetime


class RiskOverride(BaseModel):
    probability: Decimal = Field(ge=0, le=1, max_digits=5, decimal_places=4)
    risk_band: str = Field(pattern="^(low|medium|high)$")
    reason: str = Field(min_length=5, max_length=1000)


class RepaymentCreate(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    paid_at: datetime | None = None
    external_reference: str | None = Field(default=None, max_length=100)
    channel: str | None = Field(default=None, max_length=32)


class BranchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    county: str | None


class RiskLoanRead(BaseModel):
    loan_id: int
    loan_number: str
    branch_id: int
    member_number: str
    outstanding_amount: Decimal
    overdue_amount: Decimal
    days_past_due: int
    probability: Decimal
    risk_band: str
    reason_codes: list[str]


class PortfolioSummary(BaseModel):
    query_id: int
    as_of: datetime
    total_loans: int
    active_loans: int
    total_principal: Decimal
    total_outstanding: Decimal
    overdue_installments: int
    overdue_amount: Decimal
    par_30_amount: Decimal
    par_30_ratio: Decimal


class AssistantRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


class AssistantResponse(BaseModel):
    answer: str
    tool: str
    data: dict | list[dict]
    query_id: int
    as_of: datetime


class InstallmentRead(BaseModel):
    installment_number: int
    due_date: date
    amount_due: Decimal
    amount_paid: Decimal
    outstanding: Decimal


class LoanRead(BaseModel):
    id: int
    loan_number: str
    branch_id: int
    member_id: int
    member_number: str
    principal: Decimal
    term_months: int
    disbursed_at: datetime
    maturity_date: date
    status: str
    outstanding: Decimal
    installments: list[InstallmentRead]
