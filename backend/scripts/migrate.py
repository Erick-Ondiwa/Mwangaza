import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import create_schema


def main() -> None:
    create_schema()
    print("Database schema initialized or already up to date.")


if __name__ == "__main__":
    main()
