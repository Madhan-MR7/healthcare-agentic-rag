"""
auth.py — JWT authentication for the healthcare RAG backend.

Responsible for:
  - hashing / verifying passwords (passlib + bcrypt)
  - issuing JWT access tokens on signup/login
  - decoding tokens and resolving the current user on protected routes

This module is deliberately small and framework-light — no LangChain,
matches the rest of the project's raw-Python style.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from passlib.context import CryptContext

import config
import mongo_db

# --- password hashing -------------------------------------------------

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# bcrypt silently ignores/truncates or errors past 72 bytes depending on
# backend version. Truncate consistently *before* hashing so the same
# rule applies on both signup (hash) and login (verify) — if these ever
# drifted apart, a long password would hash fine but fail to verify.
_BCRYPT_MAX_BYTES = 72


def _truncate_for_bcrypt(password: str) -> str:
    encoded = password.encode("utf-8")[:_BCRYPT_MAX_BYTES]
    # Avoid cutting a multi-byte UTF-8 character in half.
    return encoded.decode("utf-8", errors="ignore")


def hash_password(plain_password: str) -> str:
    return pwd_context.hash(_truncate_for_bcrypt(plain_password))


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(_truncate_for_bcrypt(plain_password), hashed_password)


# --- token creation / decoding -----------------------------------------

bearer_scheme = HTTPBearer(auto_error=False)


def create_access_token(user_id: str, email: str) -> str:
    """Issue a signed JWT for a user. Payload keeps only what's needed
    to identify the user — never put the password hash in here."""
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=config.JWT_EXPIRE_MINUTES)
    payload = {
        "sub": user_id,
        "email": email,
        "iat": now,
        "exp": expires_at,
    }
    return jwt.encode(payload, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(token, config.JWT_SECRET, algorithms=[config.JWT_ALGORITHM])
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )


# --- FastAPI dependency --------------------------------------------------

async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> dict:
    """Protected-route dependency. Resolves the JWT in the Authorization
    header to a real user document in Mongo. Raises 401 on any failure
    (missing header, bad/expired token, or the user no longer existing)."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    user = mongo_db.get_user_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    return user