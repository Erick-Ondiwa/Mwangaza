import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen


COUNTRY = "KEN"
INDICATORS = {
    "FR.INR.LEND": "Lending interest rate",
    "FR.INR.LNDP": "Lending interest rate spread",
    "FS.AST.PRVT.GD.ZS": "Domestic credit to private sector (% of GDP)",
    "FB.AST.NPER.ZS": "Bank nonperforming loans to total gross loans",
    "FP.CPI.TOTL.ZG": "Inflation, consumer prices (annual %)",
}
BASE_URL = "https://api.worldbank.org/v2/country/{country}/indicator/{indicator}"


def fetch_indicator(indicator: str) -> list[dict[str, str]]:
    source_url = f"{BASE_URL.format(country=COUNTRY, indicator=indicator)}?format=json&per_page=100"
    request = Request(
        source_url,
        headers={
            "Accept": "application/json",
            "User-Agent": "sacco-lending-intelligence-demo/1.0",
        },
    )
    with urlopen(request, timeout=30) as response:
        payload = json.load(response)

    if not isinstance(payload, list) or len(payload) != 2 or not isinstance(payload[1], list):
        raise ValueError(f"Unexpected World Bank response for {indicator}.")

    records = []
    for row in payload[1]:
        if row.get("value") is None:
            continue
        records.append(
            {
                "country": row["country"]["value"],
                "country_iso3": row["countryiso3code"],
                "indicator_code": row["indicator"]["id"],
                "indicator_name": row["indicator"]["value"],
                "year": row["date"],
                "value": str(row["value"]),
                "unit": row.get("unit", ""),
                "source_url": source_url,
            }
        )
    return records


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch public Kenya macro-financial indicators from the World Bank API."
    )
    parser.add_argument("--output", type=Path, default=Path("data/public"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    records = []
    for code, label in INDICATORS.items():
        indicator_records = fetch_indicator(code)
        if not indicator_records:
            raise RuntimeError(f"No observations returned for World Bank indicator {code} ({label}).")
        records.extend(indicator_records)

    records.sort(key=lambda row: (row["indicator_code"], row["year"]), reverse=False)
    csv_path = args.output / "kenya_macro_financial_indicators.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)

    manifest = {
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "country": COUNTRY,
        "source": "World Bank Indicators API",
        "source_url": "https://api.worldbank.org/v2/country/KEN/indicator/",
        "terms_url": "https://www.worldbank.org/en/about/legal/terms-of-use-for-datasets",
        "indicators": INDICATORS,
        "csv_file": csv_path.name,
        "observation_count": len(records),
        "limitations": [
            "Annual country-level context only; not SACCO or member-level loan performance data.",
            "Missing observations are omitted and must not be interpreted as zero.",
        ],
    }
    manifest_path = args.output / "source_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(records)} observations to {csv_path.resolve()}")
    print(f"Saved source provenance to {manifest_path.resolve()}")


if __name__ == "__main__":
    main()
