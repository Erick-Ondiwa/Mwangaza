import argparse
import csv
import random
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path


def add_months(day: date, months: int) -> date:
    index = day.month - 1 + months
    year = day.year + index // 12
    month = index % 12 + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))


def write_csv(path: Path, fieldnames: list[str], records: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)


def generate(output: Path, member_count: int, loan_count: int, branch_count: int, seed: int) -> None:
    if branch_count < 1 or member_count < branch_count or loan_count < 1:
        raise ValueError("Use at least one branch, at least one member per branch, and one loan.")
    rng = random.Random(seed)
    today = date.today()
    output.mkdir(parents=True, exist_ok=True)

    branches = [
        {
            "id": branch_id,
            "code": f"BR-{branch_id:03}",
            "name": f"Demo Branch {branch_id:03}",
            "county": rng.choice(
                ["Nairobi", "Kiambu", "Nakuru", "Mombasa", "Kisumu", "Uasin Gishu", "Machakos"]
            ),
            "is_active": "true",
        }
        for branch_id in range(1, branch_count + 1)
    ]
    member_names = [
        "Amina Otieno", "Brian Mwangi", "Cynthia Wanjiku", "David Kiptoo",
        "Esther Njeri", "Faith Mutua", "George Ouma", "Halima Noor",
        "Irene Chebet", "Joseph Kamau", "Kevin Maina", "Lydia Achieng",
    ]
    members = []
    branch_members: dict[int, list[dict]] = {branch["id"]: [] for branch in branches}
    for member_id in range(1, member_count + 1):
        branch_id = (member_id - 1) % branch_count + 1
        member = {
            "id": member_id,
            "branch_id": branch_id,
            "member_number": f"MEM-{member_id:07}",
            "full_name": rng.choice(member_names),
            "phone_number": f"+2547{rng.randrange(10**8):08}",
            "joined_at": datetime.combine(
                today - timedelta(days=rng.randint(30, 2500)),
                datetime.min.time(),
                tzinfo=timezone.utc,
            ).isoformat(),
            "is_active": "true",
        }
        members.append(member)
        branch_members[branch_id].append(member)

    loans = []
    installments = []
    repayments = []
    allocations = []
    repayment_id = 1
    installment_id = 1
    allocation_id = 1
    for loan_id in range(1, loan_count + 1):
        branch_id = rng.randint(1, branch_count)
        member = rng.choice(branch_members[branch_id])
        term = rng.choice([6, 9, 12, 18, 24])
        months_ago = rng.randint(0, min(30, term + 10))
        disbursed = add_months(today.replace(day=min(today.day, 28)), -months_ago)
        principal = Decimal(rng.randrange(20_000, 500_001, 1_000)).quantize(Decimal("0.01"))
        annual_rate = Decimal(str(rng.choice([12, 15, 18, 20, 24, 30]))).quantize(Decimal("0.0001"))
        total_interest = (principal * annual_rate * term / Decimal("1200")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        monthly_principal = (principal / term).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        monthly_interest = (total_interest / term).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        loans.append(
            {
                "id": loan_id,
                "loan_number": f"LN-{loan_id:08}",
                "branch_id": branch_id,
                "member_id": member["id"],
                "principal": str(principal),
                "annual_interest_rate": str(annual_rate),
                "term_months": term,
                "disbursed_at": datetime.combine(disbursed, datetime.min.time(), tzinfo=timezone.utc).isoformat(),
                "maturity_date": add_months(disbursed, term).isoformat(),
                "status": "active",
            }
        )
        member_risk = rng.betavariate(1.5, 5)
        principal_assigned = Decimal("0.00")
        interest_assigned = Decimal("0.00")
        for number in range(1, term + 1):
            due = add_months(disbursed, number)
            principal_due = principal - principal_assigned if number == term else monthly_principal
            interest_due = total_interest - interest_assigned if number == term else monthly_interest
            installments.append(
                {
                    "id": installment_id,
                    "branch_id": branch_id,
                    "loan_id": loan_id,
                    "installment_number": number,
                    "due_date": due.isoformat(),
                    "principal_due": str(principal_due),
                    "interest_due": str(interest_due),
                }
            )
            principal_assigned += principal_due
            interest_assigned += interest_due

            if due <= today and rng.random() >= 0.08 + member_risk * 0.55:
                fraction = Decimal("1") if rng.random() < 0.82 else Decimal(str(rng.uniform(0.35, 0.9)))
                amount = ((principal_due + interest_due) * fraction).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                max_late_days = max(0, min(45, (today - due).days))
                paid_on = min(today, due + timedelta(days=rng.randint(0, max_late_days)))
                repayments.append(
                    {
                        "id": repayment_id,
                        "branch_id": branch_id,
                        "loan_id": loan_id,
                        "external_reference": f"DEMO-PAY-{repayment_id:09}",
                        "amount": str(amount),
                        "paid_at": datetime.combine(paid_on, datetime.min.time(), tzinfo=timezone.utc).isoformat(),
                        "channel": rng.choice(["mobile_money", "cash", "bank"]),
                    }
                )
                allocations.append(
                    {
                        "id": allocation_id,
                        "branch_id": branch_id,
                        "repayment_id": repayment_id,
                        "installment_id": installment_id,
                        "amount": str(amount),
                    }
                )
                repayment_id += 1
                allocation_id += 1
            installment_id += 1

    write_csv(output / "branches.csv", ["id", "code", "name", "county", "is_active"], branches)
    write_csv(
        output / "members.csv",
        ["id", "branch_id", "member_number", "full_name", "phone_number", "joined_at", "is_active"],
        members,
    )
    write_csv(
        output / "loans.csv",
        [
            "id", "loan_number", "branch_id", "member_id", "principal",
            "annual_interest_rate", "term_months", "disbursed_at", "maturity_date", "status",
        ],
        loans,
    )
    write_csv(
        output / "installments.csv",
        ["id", "branch_id", "loan_id", "installment_number", "due_date", "principal_due", "interest_due"],
        installments,
    )
    write_csv(
        output / "repayments.csv",
        ["id", "branch_id", "loan_id", "external_reference", "amount", "paid_at", "channel"],
        repayments,
    )
    write_csv(
        output / "repayment_allocations.csv",
        ["id", "branch_id", "repayment_id", "installment_id", "amount"],
        allocations,
    )
    print(
        f"Generated {len(branches)} branches, {len(members)} members, {len(loans)} loans, "
        f"{len(installments)} installments, {len(repayments)} repayments in {output.resolve()}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate deterministic synthetic SACCO loan data.")
    parser.add_argument("--output", type=Path, default=Path("data/demo"))
    parser.add_argument("--members", type=int, default=1000)
    parser.add_argument("--loans", type=int, default=1500)
    parser.add_argument("--branches", type=int, default=8)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()
    generate(args.output, args.members, args.loans, args.branches, args.seed)


if __name__ == "__main__":
    main()
