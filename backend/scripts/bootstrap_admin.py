import os
import sys

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.db import SessionLocal, create_schema
from app.models import AppUser
from app.security import hash_password


def main() -> None:
    username = os.getenv("ADMIN_USERNAME", "admin@example.test")
    password = os.getenv("ADMIN_PASSWORD", "")
    if len(password) < 12:
        raise SystemExit("Set ADMIN_PASSWORD to a unique password of at least 12 characters.")
    create_schema()
    with SessionLocal() as db:
        if db.scalar(select(AppUser.id).where(AppUser.username == username)) is not None:
            print(f"Administrator {username!r} already exists; no changes made.")
            return
        db.add(
            AppUser(
                username=username,
                password_hash=hash_password(password),
                role="admin",
                branch_id=None,
            )
        )
        db.commit()
    print(f"Created administrator {username!r}.")


if __name__ == "__main__":
    main()
