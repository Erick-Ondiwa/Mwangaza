import argparse
import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.assistant_tools import ASSISTANT_TOOLS  # noqa: E402


PUBLIC_INDICATORS = {
    "FR.INR.LEND": "lending interest rate",
    "FR.INR.LNDP": "lending interest rate spread",
    "FS.AST.PRVT.GD.ZS": "domestic credit to the private sector",
    "FB.AST.NPER.ZS": "bank nonperforming loans",
    "FP.CPI.TOTL.ZG": "consumer price inflation",
}

TOOL_PROMPTS = {
    "get_portfolio_summary": [
        "Summarize my SACCO loan portfolio.",
        "How much is currently outstanding across my portfolio?",
        "Show me the portfolio's PAR 30 and overdue totals.",
        "Give me the loan count and principal totals.",
        "What is the overall status of my branch's loan book?",
        "Report the main lending portfolio metrics.",
        "How many active loans do we have and what is their balance?",
        "Provide a concise portfolio summary for my branch.",
    ],
    "get_repayment_trend": [
        "Show the monthly repayment trend for the last {months} months.",
        "How have collections changed over {months} months?",
        "Chart our repayments for the past {months} months.",
        "Give me monthly repayment totals covering {months} months.",
        "Show recent monthly collections over {months} months.",
        "What is the repayment trend for the last {months} months?",
        "Compare collections month by month for {months} months.",
        "Retrieve the repayment series for the last {months} months.",
    ],
}

RISK_PROMPTS = [
    ("Which loans need collection follow-up?", {"limit": 10}),
    ("List high-risk overdue loans.", {"risk_band": "high", "limit": 10}),
    ("Show loans in the high risk band.", {"risk_band": "high", "limit": 10}),
    ("List medium-risk overdue accounts.", {"risk_band": "medium", "limit": 10}),
    ("Show overdue loans classified as medium risk.", {"risk_band": "medium", "limit": 10}),
    ("List low-risk overdue accounts.", {"risk_band": "low", "limit": 10}),
    ("Show the loans with the largest overdue balances.", {"limit": 10}),
    ("Find the loans most at risk of delinquency.", {"risk_band": "high", "limit": 10}),
]


def build_examples(csv_path: Path) -> list[dict]:
    by_indicator = defaultdict(list)
    with csv_path.open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            if row["value"]:
                by_indicator[row["indicator_code"]].append(row)

    examples = []
    public_phrasings = [
        "What was Kenya's {label} in {year}?",
        "Show the {label} for Kenya for {year}.",
        "Look up Kenya's {label} data in {year}.",
        "Retrieve the {year} {label} value for Kenya.",
    ]
    for code, label in PUBLIC_INDICATORS.items():
        observations = sorted(by_indicator.get(code, []), key=lambda row: int(row["year"]))
        if not observations:
            raise ValueError(f"No public-context observations were found for {code}.")
        for index, row in enumerate(observations):
            year = int(row["year"])
            examples.append(
                {
                    "question": public_phrasings[(year + index) % len(public_phrasings)].format(
                        label=label, year=year
                    ),
                    "tool": "get_public_financial_context",
                    "arguments": {
                        "indicator_code": code,
                        "start_year": year,
                        "end_year": year,
                    },
                }
            )
        examples.append(
            {
                "question": f"What is the latest reported value for Kenya's {label}?",
                "tool": "get_public_financial_context",
                "arguments": {"indicator_code": code},
            }
        )
        latest_year = int(observations[-1]["year"])
        start_year = int(observations[max(0, len(observations) - 5)]["year"])
        if start_year < latest_year:
            examples.append(
                {
                    "question": f"Show the trend in Kenya's {label} from {start_year} to {latest_year}.",
                    "tool": "get_public_financial_context",
                    "arguments": {
                        "indicator_code": code,
                        "start_year": start_year,
                        "end_year": latest_year,
                    },
                }
            )

    for tool, prompts in TOOL_PROMPTS.items():
        for index in range(48):
            template = prompts[index % len(prompts)]
            if tool == "get_portfolio_summary":
                arguments = {}
            else:
                months = (3, 6, 9, 12, 18, 24)[index % 6]
                arguments = {"months": months}
            examples.append(
                {
                    "question": template.format(months=months)
                    if tool == "get_repayment_trend"
                    else template,
                    "tool": tool,
                    "arguments": arguments,
                }
            )
    for index in range(48):
        question, arguments = RISK_PROMPTS[index % len(RISK_PROMPTS)]
        examples.append(
            {
                "question": question,
                "tool": "list_at_risk_loans",
                "arguments": arguments,
            }
        )

    allowed_tools = {item["function"]["name"] for item in ASSISTANT_TOOLS}
    if any(example["tool"] not in allowed_tools for example in examples):
        raise ValueError("The training corpus contains an unapproved tool.")
    return examples


def split_by_tool(examples: list[dict], seed: int) -> tuple[list[dict], list[dict]]:
    grouped = defaultdict(list)
    for example in examples:
        grouped[example["tool"]].append(example)

    rng = random.Random(seed)
    train, validation = [], []
    for group in grouped.values():
        rng.shuffle(group)
        validation_count = max(1, round(len(group) * 0.1))
        validation.extend(group[:validation_count])
        train.extend(group[validation_count:])
    rng.shuffle(train)
    rng.shuffle(validation)
    return train, validation


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a tool-routing corpus from project data.")
    parser.add_argument(
        "--source",
        type=Path,
        default=ROOT_DIR / "data" / "public" / "kenya_macro_financial_indicators.csv",
    )
    parser.add_argument("--output-dir", type=Path, default=ROOT_DIR / "data" / "training")
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()

    examples = build_examples(args.source)
    train, validation = split_by_tool(examples, args.seed)
    write_jsonl(args.output_dir / "gemma4_tool_train.jsonl", train)
    write_jsonl(args.output_dir / "gemma4_tool_validation.jsonl", validation)
    print(
        json.dumps(
            {
                "source": str(args.source),
                "training_examples": len(train),
                "validation_examples": len(validation),
                "tools": sorted({example["tool"] for example in examples}),
                "data_note": "Prompts use public indicator labels/years and synthetic tool intents; no member records or balances are included.",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
