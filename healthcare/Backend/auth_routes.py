"""
auth_routes.py — the three auth endpoints referenced in main.py's route
table: POST /auth/signup, POST /auth/login, GET /auth/me.

Drop this into main.py like:

    from auth_routes import router as auth_router
    app.include_router(auth_router)

Every other protected route in main.py (POST /chat, POST /chats, GET
/chats, GET /messages/{chat_id}) should depend on auth.get_current_user
and derive userId from the token — never from a client-supplied field.
"""

from fastapi import APIRouter, Depends, HTTPException, status

import auth
import mongo_db
from schemas import LoginRequest, SignupRequest, TokenResponse, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def signup(body: SignupRequest):
    try:
        user = mongo_db.create_user(
            email=body.email,
            password_hash=auth.hash_password(body.password),
            name=body.name,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))

    token = auth.create_access_token(user_id=user["id"], email=user["email"])
    return TokenResponse(access_token=token, user=UserOut(**user))


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest):
    doc = mongo_db.get_user_by_email(body.email)
    if doc is None or not auth.verify_password(body.password, doc["password_hash"]):
        # Same error for "no such user" and "wrong password" — don't leak
        # which one it was.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    user = mongo_db._serialize_user(doc)
    token = auth.create_access_token(user_id=user["id"], email=user["email"])
    return TokenResponse(access_token=token, user=UserOut(**user))


@router.get("/me", response_model=UserOut)
def me(current_user: dict = Depends(auth.get_current_user)):
    return UserOut(**current_user)