from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlmodel import select

from app.auth.deps import COOKIE_NAME, DB, CurrentUser
from app.auth.security import create_token, hash_password, verify_password
from app.config import get_settings
from app.models import User

router = APIRouter(prefix="/auth", tags=["auth"])


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    id: str
    username: str


def _set_cookie(resp: Response, user_id: str) -> None:
    s = get_settings()
    resp.set_cookie(
        COOKIE_NAME,
        create_token(user_id),
        httponly=True,
        samesite="lax",
        secure=s.cookie_secure,
        max_age=s.jwt_expire_minutes * 60,
    )


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: Credentials, db: DB, resp: Response):
    if db.exec(select(User).where(User.username == body.username)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Username taken")
    user = User(username=body.username, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    _set_cookie(resp, user.id)
    return UserOut(id=user.id, username=user.username)


@router.post("/login", response_model=UserOut)
def login(body: Credentials, db: DB, resp: Response):
    user = db.exec(select(User).where(User.username == body.username)).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")
    _set_cookie(resp, user.id)
    return UserOut(id=user.id, username=user.username)


@router.post("/logout", status_code=204)
def logout(resp: Response):
    resp.delete_cookie(COOKIE_NAME)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return UserOut(id=user.id, username=user.username)
