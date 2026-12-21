import hashlib
import hmac
import os
import secrets
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session
from .db import get_db
from .models import Token, User, now

bearer = HTTPBearer(auto_error=False)

def password_hash(password: str) -> str:
    salt = secrets.token_hex(16)
    key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return salt + ":" + key.hex()

def verify_password(password: str, stored: str) -> bool:
    try:
        salt, expected = stored.split(":")
        key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
        return hmac.compare_digest(key.hex(), expected)
    except ValueError:
        return False

def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

def issue_token(db: Session, user: User) -> str:
    secret = secrets.token_urlsafe(32)
    db.add(Token(digest=digest(secret), user_id=user.id, expires_at=now()+int(os.getenv("TOKEN_TTL_SECONDS", "86400"))))
    return secret

def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    # Lock the user row for every authenticated transaction; serializes cart and checkout.
    # SQLite needs an immediate write transaction because it lacks SELECT FOR UPDATE.
    if not credentials:
        raise HTTPException(401, "Bearer token required", headers={"WWW-Authenticate": "Bearer"})
    if db.bind.dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    session = db.get(Token, digest(credentials.credentials))
    if not session or session.expires_at <= now():
        raise HTTPException(401, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
    user = db.scalar(select(User).where(User.id == session.user_id).with_for_update())
    if not user:
        raise HTTPException(401, "Unknown user")
    return user
