import sqlite3
from app.security import hash_password

from app.repositories import (
    AccountRepository,
    TransactionRepository,
    IdempotencyRepository,
    UserRepository,
)

from app.exceptions import (
    SameAccountError,
    AccountNotFoundError,
    InsufficientFundsError,
    UsernameTakenError,
    InvalidCredentialsError,
    IdempotencyKeyMismatchError,
)

from app.security import verify_password, create_access_token


class WalletService:
    def __init__(self, conn):
        self.conn = conn
        self.accounts = AccountRepository(conn)
        self.transactions = TransactionRepository(conn)
        self.idempotency = IdempotencyRepository(conn)
        self.users = UserRepository(conn)

    def open_account(self, owner, user_id):
        account = self.accounts.create(owner, user_id)
        self.conn.commit()
        return account

    def get_account(self, account_id, user_id):
        account = self.accounts.get_for_user(account_id, user_id)
        if account is None:
            raise AccountNotFoundError("Account not found")
        return account

    def deposit(self, account_id, amount, user_id):
        try:
            self.get_account(account_id, user_id)
            self.accounts.change_balance(account_id, amount)
            self.transactions.add(account_id, None, "deposit", amount)
            self.conn.commit()

        except Exception:
            self.conn.rollback()
            raise

        return self.accounts.get(account_id)

    def _stored_response(self, idempotency_key, request):
        stored = self.idempotency.get(idempotency_key)
        if stored is None:
            return None
        if stored["request"] != request:
            raise IdempotencyKeyMismatchError(
                "Idempotency-Key was already used with a different request"
            )
        return stored["response"]

    def transfer(self, from_id, to_id, amount, user_id, idempotency_key=None):
        request = {"from_account_id": from_id, "to_account_id": to_id, "amount": amount}

        if idempotency_key is not None:
            idempotency_key = f"{user_id}:{idempotency_key}"

        if idempotency_key is not None:
            response = self._stored_response(idempotency_key, request)
            if response is not None:
                return response

        try:
            if from_id == to_id:
                raise SameAccountError("Cannot transfer to the same account")

            source = self.accounts.get_for_user(from_id, user_id)
            if source is None:
                raise AccountNotFoundError("Source account not found")

            target = self.accounts.get(to_id)
            if target is None:
                raise AccountNotFoundError("Target account not found")

            withdrawn = self.accounts.withdraw(from_id, amount)
            if not withdrawn:
                raise InsufficientFundsError("Insufficient funds")

            self.accounts.change_balance(to_id, amount)
            self.transactions.add(from_id, to_id, "transfer_out", -amount)
            self.transactions.add(to_id, from_id, "transfer_in", amount)

            result = self.accounts.get(from_id)

            if idempotency_key is not None:
                self.idempotency.save(idempotency_key, request, result)

            self.conn.commit()

        except sqlite3.IntegrityError:
            self.conn.rollback()
            if idempotency_key is not None:
                response = self._stored_response(idempotency_key, request)
                if response is not None:
                    return response
            raise

        except Exception:
            self.conn.rollback()
            raise

        except Exception:
            self.conn.rollback()
            raise

        return result

    def get_transactions(self, account_id, user_id):
        self.get_account(account_id, user_id)
        return self.transactions.list_for_account(account_id)

    def register(self, username, password):
        password_hash = hash_password(password)

        try:
            user = self.users.create(username, password_hash)
            self.conn.commit()

        except sqlite3.IntegrityError:
            self.conn.rollback()
            raise UsernameTakenError("Username is already taken")

        return user

    def login(self, username, password):
        user = self.users.get_by_username(username)

        if user is None or not verify_password(password, user["password_hash"]):
            raise InvalidCredentialsError("Invalid username or password")

        return create_access_token(user["id"])
