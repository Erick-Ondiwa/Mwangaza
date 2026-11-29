from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db
from app import config
from app.models import AppUser
from app.security import parse_access_token


bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> AppUser:
    if len(config.JWT_SECRET) < 32:
        raise HTTPException(status_code=503, detail="Authentication is not configured; set JWT_SECRET.")
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token required.")
    user_id = parse_access_token(credentials.credentials)
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token.")
    user = db.get(AppUser, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User is inactive or unknown.")
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.is_admin', :is_admin, true), set_config('app.branch_id', :branch_id, true)"),
            {
                "is_admin": "true" if user.role == "admin" else "false",
                "branch_id": str(user.branch_id) if user.branch_id is not None else "",
            },
        )
    return user


def require_roles(*roles: str) -> Callable:
    def dependency(user: AppUser = Depends(get_current_user)) -> AppUser:
        if user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role.")
        if user.role != "admin" and user.branch_id is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User has no assigned branch.")
        return user

    return dependency
