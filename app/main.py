from fastapi import FastAPI, Request, Header, Depends
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, ConfigDict, StringConstraints
from typing import Annotated
from app.database import init_db, get_connection
from app.exceptions import (
    AccountNotFoundError,
    SameAccountError,
    InsufficientFundsError,
    UsernameTakenError,
    InvalidCredentialsError,
    NotAuthenticatedError,
    IdempotencyKeyMismatchError,
)
from app.services import WalletService
from app.security import decode_access_token

app = FastAPI()
init_db()


@app.exception_handler(SameAccountError)
def same_account_handler(request: Request, exc: SameAccountError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(AccountNotFoundError)
def not_found_handler(request: Request, exc: AccountNotFoundError):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(InsufficientFundsError)
def insufficient_funds_handler(request: Request, exc: InsufficientFundsError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(UsernameTakenError)
def username_taken_handler(request: Request, exc: UsernameTakenError):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(InvalidCredentialsError)
def invalid_credentials_handler(request: Request, exc: InvalidCredentialsError):
    return JSONResponse(status_code=401, content={"detail": str(exc)})


@app.exception_handler(NotAuthenticatedError)
def not_authenticated_handler(request: Request, exc: InvalidCredentialsError):
    return JSONResponse(status_code=401, content={"detail": str(exc)})


@app.exception_handler(IdempotencyKeyMismatchError)
def idempotency_mismatch_handler(request: Request, exc: IdempotencyKeyMismatchError):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


class AccountCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    owner: str = Field(min_length=1, max_length=50)


class DepositCreate(BaseModel):
    amount: int = Field(gt=0, strict=True)


class TransferCreate(BaseModel):
    from_account_id: int = Field(gt=0, strict=True)
    to_account_id: int = Field(gt=0, strict=True)
    amount: int = Field(gt=0, strict=True)


class UserCreate(BaseModel):
    username: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=30)
    ]
    password: str = Field(min_length=15, max_length=128)


class LoginRequest(BaseModel):
    username: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=30)
    ]
    password: str


bearer = HTTPBearer(auto_error=False)


def get_current_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
):
    if credentials is None:
        raise NotAuthenticatedError("Not authenticated")

    return decode_access_token(credentials.credentials)


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/accounts", status_code=201)
def create_account(data: AccountCreate, user_id: int = Depends(get_current_user_id)):
    conn = get_connection()
    service = WalletService(conn)
    try:
        return service.open_account(data.owner, user_id)
    finally:
        conn.close()


@app.get("/accounts/{account_id}")
def get_account(account_id: int, user_id: int = Depends(get_current_user_id)):
    conn = get_connection()
    service = WalletService(conn)

    try:
        return service.get_account(account_id, user_id)

    finally:
        conn.close()


@app.post("/accounts/{account_id}/deposits")
def create_deposit(
    account_id: int, data: DepositCreate, user_id: int = Depends(get_current_user_id)
):
    conn = get_connection()
    service = WalletService(conn)

    try:
        return service.deposit(account_id, data.amount, user_id)

    finally:
        conn.close()


@app.post("/transfers")
def create_transfer(
    data: TransferCreate,
    idempotency_key: str | None = Header(default=None),
    user_id: int = Depends(get_current_user_id),
):
    conn = get_connection()
    service = WalletService(conn)

    try:
        return service.transfer(
            data.from_account_id,
            data.to_account_id,
            data.amount,
            user_id=user_id,
            idempotency_key=idempotency_key,
        )

    finally:
        conn.close()


@app.get("/accounts/{account_id}/transactions")
def get_transactions(account_id: int, user_id: int = Depends(get_current_user_id)):
    conn = get_connection()
    service = WalletService(conn)
    try:
        return service.get_transactions(account_id, user_id)

    finally:
        conn.close()


@app.post("/users", status_code=201)
def create_user(data: UserCreate):
    conn = get_connection()
    service = WalletService(conn)
    try:
        return service.register(data.username, data.password)
    finally:
        conn.close()


@app.post("/login")
def user_login(data: LoginRequest):
    conn = get_connection()
    service = WalletService(conn)
    try:
        return {
            "access_token": service.login(data.username, data.password),
            "token_type": "bearer",
        }

    finally:
        conn.close()


@app.get("/me")
def me(user_id: int = Depends(get_current_user_id)):
    return {"id": user_id}
