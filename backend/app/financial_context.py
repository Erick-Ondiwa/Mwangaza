import csv
import json
from pathlib import Path


DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "public"
INDICATOR_UNITS = {
    "FR.INR.LEND": "%",
    "FR.INR.LNDP": "%",
    "FS.AST.PRVT.GD.ZS": "% of GDP",
    "FB.AST.NPER.ZS": "%",
    "FP.CPI.TOTL.ZG": "%",
}


def get_public_financial_context(
    indicator_code: str,
    start_year: int | None = None,
    end_year: int | None = None,
    data_dir: Path = DATA_DIR,
) -> dict:
    if indicator_code not in INDICATOR_UNITS:
        raise ValueError("Unsupported public financial indicator.")
    if any(value is not None and type(value) is not int for value in (start_year, end_year)):
        raise ValueError("Years must be integers.")
    if (start_year is None) != (end_year is None):
        raise ValueError("Provide both start_year and end_year, or omit both for the latest value.")
    if start_year is not None and end_year is not None:
        if not 1960 <= start_year <= 2100 or not 1960 <= end_year <= 2100:
            raise ValueError("Years must be between 1960 and 2100.")
        if start_year > end_year:
            raise ValueError("start_year must not be after end_year.")

    csv_path = data_dir / "kenya_macro_financial_indicators.csv"
    manifest_path = data_dir / "source_manifest.json"
    if not csv_path.is_file() or not manifest_path.is_file():
        raise FileNotFoundError("The public financial-context dataset or source manifest is missing.")

    with csv_path.open(newline="", encoding="utf-8") as file:
        rows = [
            row
            for row in csv.DictReader(file)
            if row["indicator_code"] == indicator_code and row["value"]
        ]
    if not rows:
        raise ValueError("No observations are available for this indicator.")

    if start_year is None:
        latest = max(rows, key=lambda row: int(row["year"]))
        selected = [latest]
    else:
        selected = [
            row for row in rows
            if start_year <= int(row["year"]) <= end_year
        ]
        if not selected:
            raise ValueError("No observations are available in the requested year range.")

    selected.sort(key=lambda row: int(row["year"]))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    first = selected[0]
    return {
        "country": first["country"],
        "country_iso3": first["country_iso3"],
        "indicator_code": indicator_code,
        "indicator_name": first["indicator_name"],
        "unit": INDICATOR_UNITS[indicator_code],
        "start_year": int(first["year"]),
        "end_year": int(selected[-1]["year"]),
        "observations": [
            {"year": int(row["year"]), "value": float(row["value"])}
            for row in selected
        ],
        "source": manifest["source"],
        "source_url": first["source_url"],
        "retrieved_at_utc": manifest["retrieved_at_utc"],
    }
