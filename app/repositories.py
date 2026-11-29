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

    def create(self, owner):
        cur = self.conn.execute("INSERT INTO accounts (owner) VALUES (?)", (owner,))

        return self.get(cur.lastrowid)

    def change_balance(self, account_id, amount):
        self.conn.execute(
            "UPDATE accounts SET balance = balance + ? WHERE id = ?",
            (amount, account_id),
        )


class TransactionRepository:
    def __init__(self, conn):
        self.conn = conn

    def add(self, account_id, counterparty_id, type_, amount):
        self.conn.execute(
            "INSERT INTO transactions (account_id, counterparty_id, type, amount) VALUES (?, ?, ?, ?)",
            (account_id, counterparty_id, type_, amount),
        )

    

    

    
