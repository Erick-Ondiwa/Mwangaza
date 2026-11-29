import json
from datetime import datetime

import httpx
from dotenv import dotenv_values


def main() -> None:
    config = dotenv_values(".env")
    username = config.get("ADMIN_USERNAME", "admin@example.test")
    password = config.get("ADMIN_PASSWORD")
    if not password:
        raise RuntimeError("Set ADMIN_PASSWORD in backend/.env before running the smoke test.")

    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=180) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"username": username, "password": password},
        )
        login.raise_for_status()
        token = login.json()["access_token"]

        response = client.post(
            "/api/v1/assistant/ask",
            headers={"Authorization": f"Bearer {token}"},
            json={"question": "Show the repayment trend for the last 6 months."},
        )
        if response.is_error:
            raise RuntimeError(
                f"Assistant request failed ({response.status_code}): {response.text}"
            )
        result = response.json()

    if result["tool"] != "get_repayment_trend":
        raise RuntimeError(f"Expected get_repayment_trend, received {result['tool']}.")
    points = result["data"]
    if not isinstance(points, list) or len(points) != 6:
        raise RuntimeError("Expected six monthly repayment points for charting.")
    if any(
        not isinstance(point, dict)
        or not {"month", "amount", "payments"} <= point.keys()
        for point in points
    ):
        raise RuntimeError("Repayment chart points are missing required fields.")
    answer = result["answer"]
    missing_months = [
        point["month"]
        for point in points
        if point["month"] not in answer
        and datetime.strptime(point["month"], "%Y-%m").strftime("%B %Y") not in answer
    ]
    if missing_months:
        raise RuntimeError(f"Assistant answer omitted repayment months: {missing_months}.")

    print(
        json.dumps(
            {
                "status": "ok",
                "tool": result["tool"],
                "chart_points": len(points),
                "query_id": result["query_id"],
                "as_of": result["as_of"],
                "answer": answer,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
