import hashlib
import hmac
import time

from fastapi import APIRouter, Cookie, HTTPException, Response
from pydantic import BaseModel

from app.config import get_settings

router = APIRouter()
COOKIE = "session"
LIFETIME = 7 * 86400


def _secrets() -> tuple[str, bytes]:
    s = get_settings()
    password, key = s.app_password.get_secret_value(), s.secret_key.get_secret_value()
    if not password or len(key) < 32:
        raise HTTPException(503, "Preencha APP_PASSWORD e SECRET_KEY (32+ caracteres) no .env.")
    return password, key.encode()


def _sign(expires: str, key: bytes) -> str:
    return hmac.new(key, expires.encode(), hashlib.sha256).hexdigest()


def require_login(session: str | None = Cookie(default=None)) -> None:
    password, key = _secrets()
    expires, _, signature = (session or "").partition(".")
    valid = expires.isdigit() and hmac.compare_digest(signature.encode(), _sign(expires, key).encode())
    if not valid or int(expires) < time.time():
        raise HTTPException(401, "Faça login.")


class Login(BaseModel):
    password: str


@router.post("/login")
def login(body: Login, response: Response):
    password, key = _secrets()
    if not hmac.compare_digest(body.password.encode(), password.encode()):
        time.sleep(1)
        raise HTTPException(401, "Senha incorreta.")
    expires = str(int(time.time()) + LIFETIME)
    response.set_cookie(
        COOKIE, f"{expires}.{_sign(expires, key)}", max_age=LIFETIME, httponly=True, samesite="strict"
    )
    return {"ok": True}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE)
    return {"ok": True}
