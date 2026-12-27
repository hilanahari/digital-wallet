# Digital Wallet API

A REST API for a digital wallet, built with FastAPI and SQLite. Users can open accounts, deposit money and transfer between accounts, with authentication, per-user authorization and protection against double-spending from retries and concurrent requests.

## Features

- User registration and login with JWT access tokens
- Accounts owned by users. Each user can only see and use their own accounts
- Deposits and transfers between accounts, with a full transaction history
- Idempotent transfers: a retried request with the same `Idempotency-Key` is executed only once
- Safe under concurrent requests: two simultaneous transfers can never overdraw an account
- 34 automated tests

## Tech stack

- **Python** and **FastAPI**
- **SQLite** (with `sqlite3`, no ORM)
- **Pydantic** for request validation
- **pwdlib** (Argon2) for password hashing
- **PyJWT** for access tokens
- **pytest** for tests
- **Docker**

## Design decisions

**Layered architecture.** The code is split into three layers. `main.py` handles HTTP only: request models, status codes and error handlers. `services.py` holds the business rules and owns the transaction (commit or rollback). `repositories.py` contains SQL only. Each layer can be read and tested on its own.

**Atomic balance check.** A transfer does not read the balance, check it in Python and then update it. Two concurrent requests could both pass the check before either one writes (a check-then-act race). Instead, the check and the update are one SQL statement:

```sql
UPDATE accounts SET balance = balance - ? WHERE id = ? AND balance >= ?
```

If no row was updated (`rowcount == 0`), there was not enough money. A `CHECK (balance >= 0)` constraint in the table is a second safety net.

**Transactions.** Every money movement (balance changes, transaction history rows and the stored idempotency response) happens in one database transaction. Either all of it is saved or none of it is.

**Idempotency keys.** Clients can send an `Idempotency-Key` header with a transfer. The first request is executed and its response is stored in the same transaction. A retry with the same key returns the stored response without moving money again. Keys are scoped per user, so two users who pick the same key don't see each other's responses.

**Passwords.** Passwords are never stored. They are hashed with Argon2, which adds a random salt per user and is deliberately slow, to resist rainbow tables and brute force. Password rules follow NIST SP 800-63B: at least 15 characters, and spaces are allowed (passphrases).

**404 instead of 403.** Requesting another user's account returns 404, exactly like an account that doesn't exist. That way users can't discover which account ids exist. For the same reason, a failed login returns the same message whether the username or the password was wrong.

**Let the database decide.** Duplicate usernames are caught by a `UNIQUE` constraint at insert time, not by a separate "does it exist?" query first. A pre-check would have the same race as the balance check.

**Integer amounts.** Amounts are stored as integers (the smallest currency unit), to avoid floating-point rounding errors with money.

## Getting started

**1. Clone and create a virtual environment**

```bash
git clone https://github.com/hilanahari/digital-wallet.git
cd digital-wallet
python -m venv venv
```

Activate it:

```bash
source venv/Scripts/activate   # Windows (Git Bash)
venv\Scripts\activate          # Windows (cmd)
source venv/bin/activate       # macOS / Linux
```

**2. Install dependencies**

```bash
pip install -r requirements.txt
```

**3. Create a `.env` file**

Copy `.env.example` to `.env`, and replace the value with a random key:

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

`.env` is in `.gitignore` and must never be committed.

**4. Run the server**

```bash
fastapi dev app/main.py
```

Open http://127.0.0.1:8000/docs for the interactive API docs.

## Run with Docker

Create the `.env` file as described in step 3 above, then:

```bash
docker build -t digital-wallet .
docker run -p 8000:8000 --env-file .env digital-wallet
```

Open http://localhost:8000/docs.

The secret key is passed at runtime with `--env-file` and is not stored in the image. The SQLite database lives inside the container, so its data is lost when the container is removed.

## API

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/health` | No | Health check |
| POST | `/users` | No | Register (201, or 409 if the username is taken) |
| POST | `/login` | No | Returns a JWT access token |
| GET | `/me` | Yes | The current user's id |
| POST | `/accounts` | Yes | Open an account |
| GET | `/accounts/{account_id}` | Yes | Account details and balance |
| POST | `/accounts/{account_id}/deposits` | Yes | Deposit money |
| GET | `/accounts/{account_id}/transactions` | Yes | Transaction history |
| POST | `/transfers` | Yes | Transfer from your account to any account. Optional `Idempotency-Key` header |

Authenticated endpoints expect the header:

```
Authorization: Bearer <access_token>
```

## Running tests

Create the `.env` file first (step 3 of Getting started). The app reads `SECRET_KEY` when it starts, so the tests fail without it.

```bash
pytest
```

The tests use a temporary database for each test, so they never touch `wallet.db`.

## Project structure

```
app/
  main.py          HTTP layer: endpoints, request models, error handlers, auth dependency
  services.py      Business rules and transactions (WalletService)
  repositories.py  SQL queries (accounts, transactions, users, idempotency keys)
  database.py      Connection and table creation
  security.py      Password hashing and JWT tokens
  exceptions.py    Domain errors, mapped to HTTP status codes in main.py
tests/
  test_api.py      API tests
```