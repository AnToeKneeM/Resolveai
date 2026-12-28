"""Things routes need: a database session and the signed-in person."""
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db.models import AccountStatus, Employee, Role


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session


Db = Annotated[Session, Depends(get_db)]


def get_current_user(request: Request, db: Db) -> Employee:
    # The cookie holds only an id. Role and status are read fresh on every request.
    user = db.get(Employee, request.session.get("employee_id", 0))
    if user is None or user.account.status is AccountStatus.DISABLED:
        raise HTTPException(401, "Sign in first")
    return user


CurrentUser = Annotated[Employee, Depends(get_current_user)]


def get_technician(user: CurrentUser) -> Employee:
    if user.role is not Role.TECHNICIAN:
        raise HTTPException(403, "Technicians only")
    return user


Technician = Annotated[Employee, Depends(get_technician)]
