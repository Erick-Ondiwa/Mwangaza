import argparse
import os
from pathlib import Path

import httpx

from dotenv import load_dotenv

load_dotenv()


ENTITIES = (
    "branches",
    "members",
    "loans",
    "installments",
    "repayments",
    "repayment_allocations",
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Import generated demo CSV files through the API.")
    parser.add_argument("--directory", type=Path, default=Path("data/demo"))
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--username", default=os.getenv("ADMIN_USERNAME", "admin@example.test"))
    args = parser.parse_args()
    password = os.getenv("ADMIN_PASSWORD", "")
    if not password:
        raise SystemExit("Set ADMIN_PASSWORD to the administrator password.")

    with httpx.Client(base_url=args.url.rstrip("/"), timeout=180) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={"username": args.username, "password": password},
        )
        response.raise_for_status()
        client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
        for entity in ENTITIES:
            path = args.directory / f"{entity}.csv"
            if not path.is_file():
                raise SystemExit(f"Missing input file: {path}")
            with path.open("rb") as file:
                response = client.post(
                    f"/api/v1/imports/{entity}",
                    files={"file": (path.name, file, "text/csv")},
                )
            response.raise_for_status()
            print(response.json())


if __name__ == "__main__":
    main()
