from datetime import timedelta
import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from fastapi import Depends, HTTPException, Request
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import LoginAttempt, LoginSession, now

COOKIE_NAME = 'mdz_session'
hasher = PasswordHasher()


def token_hash(token: str) -> str:
    return hmac.new(settings().session_secret.get_secret_value().encode(), token.encode(), hashlib.sha256).hexdigest()


def authenticate(username: str, password: str, db: Session) -> tuple[str, LoginSession]:
    db.execute(text('SELECT pg_advisory_xact_lock(72101)'))
    cutoff = now() - timedelta(minutes=15)
    db.execute(delete(LoginAttempt).where(LoginAttempt.created_at < cutoff))
    attempts = db.scalar(select(func.count()).select_from(LoginAttempt))
    if attempts >= 10:
        db.commit()
        raise HTTPException(429, 'Demasiados intentos. Probá nuevamente en 15 minutos.', headers={'Retry-After': '900'})
    db.add(LoginAttempt())
    valid = False
    try:
        valid = hasher.verify(settings().admin_password_hash.get_secret_value(), password)
    except (VerificationError, InvalidHashError):
        pass
    if not valid or not hmac.compare_digest(username.encode(), settings().admin_username.encode()):
        db.commit()
        raise HTTPException(401, 'Usuario o contraseña incorrectos.')
    db.execute(delete(LoginAttempt))
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= now()))
    token = secrets.token_urlsafe(48)
    session = LoginSession(token_hash=token_hash(token), csrf_token=secrets.token_urlsafe(32),
                           expires_at=now() + timedelta(hours=settings().session_hours))
    db.add(session)
    db.commit()
    return token, session


def require_session(request: Request, db: Session = Depends(get_db)) -> LoginSession:
    token = request.cookies.get(COOKIE_NAME, '')
    if not token or len(token) > 200:
        raise HTTPException(401, 'Iniciá sesión para continuar.')
    session = db.get(LoginSession, token_hash(token))
    if session is None or session.expires_at <= now():
        raise HTTPException(401, 'La sesión venció. Volvé a ingresar.')
    if request.method not in ('GET', 'HEAD', 'OPTIONS'):
        if not hmac.compare_digest(request.headers.get('X-CSRF-Token', ''), session.csrf_token):
            raise HTTPException(403, 'Token de seguridad inválido. Recargá la página.')
    return session
