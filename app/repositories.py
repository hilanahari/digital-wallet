import json


class AccountRepository:
    def __init__(self, conn):
        self.conn = conn

    def get(self, account_id):
        row = self.conn.execute(
            "SELECT id, owner, balance FROM accounts where id = ?", (account_id,)
        ).fetchone()

        if row is None:
            return None

        return dict(row)

    def create(self, owner, user_id):
        cur = self.conn.execute(
            "INSERT INTO accounts (owner, user_id) VALUES (?, ?)", (owner, user_id)
        )

        return self.get(cur.lastrowid)

    def change_balance(self, account_id, amount):
        self.conn.execute(
            "UPDATE accounts SET balance = balance + ? WHERE id = ?",
            (amount, account_id),
        )

    def withdraw(self, account_id, amount):
        cur = self.conn.execute(
            "UPDATE accounts SET balance = balance - ? WHERE id = ? AND balance >= ?",
            (amount, account_id, amount),
        )
        return cur.rowcount == 1

    def get_for_user(self, account_id, user_id):
        row = self.conn.execute(
            "SELECT id, owner, balance FROM accounts WHERE id = ? AND user_id = ?",
            (account_id, user_id),
        ).fetchone()

        if row is None:
            return None

        return dict(row)


class TransactionRepository:
    def __init__(self, conn):
        self.conn = conn

    def add(self, account_id, counterparty_id, type_, amount):
        self.conn.execute(
            "INSERT INTO transactions (account_id, counterparty_id, type, amount) VALUES (?, ?, ?, ?)",
            (account_id, counterparty_id, type_, amount),
        )

    def list_for_account(self, account_id):
        rows = self.conn.execute(
            "SELECT id, account_id, counterparty_id, type, amount, created_at FROM transactions where account_id = ? ORDER BY id",
            (account_id,),
        ).fetchall()

        return [dict(row) for row in rows]


class IdempotencyRepository:
    def __init__(self, conn):
        self.conn = conn

    def get(self, key):
        row = self.conn.execute(
            "SELECT request, response FROM idempotency_keys where key = ?",
            (key,),
        ).fetchone()

        if row is None:
            return None

        return {
            "request": json.loads(row["request"]),
            "response": json.loads(row["response"]),
        }

    def save(self, key, request, response):
        self.conn.execute(
            "INSERT INTO idempotency_keys (key, request, response) VALUES (?, ?, ?)",
            (key, json.dumps(request), json.dumps(response)),
        )


class UserRepository:
    def __init__(self, conn):
        self.conn = conn

    def create(self, username, password_hash):
        cur = self.conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (?,?)",
            (username, password_hash),
        )
        return {"id": cur.lastrowid, "username": username}

    def get_by_username(self, username):
        row = self.conn.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?",
            (username,),
        ).fetchone()

        if row is None:
            return None

        return dict(row)
