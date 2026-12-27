import pytest
from fastapi.testclient import TestClient
from app.main import app
from app import database
from concurrent.futures import ThreadPoolExecutor
from app.security import SECRET_KEY, ALGORITHM
import jwt


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "test.db"))
    database.init_db()
    return TestClient(app)


@pytest.fixture
def two_accounts(auth_client):
    auth_client.post("/accounts", json={"owner": "Hila"})
    auth_client.post("/accounts", json={"owner": "Dana"})
    auth_client.post("/accounts/1/deposits", json={"amount": 5000})
    return auth_client


@pytest.fixture
def auth_headers(client):
    client.post("/users", json={"username": "hila", "password": "gdfnjgfdsg4434fdfdf3"})
    login = client.post(
        "/login", json={"username": "hila", "password": "gdfnjgfdsg4434fdfdf3"}
    )

    token = login.json()["access_token"]

    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def auth_client(client):
    client.post("/users", json={"username": "hila", "password": "gdfnjgfdsg4434fdfdf3"})
    login = client.post(
        "/login", json={"username": "hila", "password": "gdfnjgfdsg4434fdfdf3"}
    )

    token = login.json()["access_token"]

    client.headers["Authorization"] = f"Bearer {token}"

    return client


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_account(auth_client):
    response = auth_client.post("/accounts", json={"owner": "Hila"})
    assert response.status_code == 201
    assert response.json() == {"id": 1, "owner": "Hila", "balance": 0}


def test_get_account(auth_client):
    auth_client.post("/accounts", json={"owner": "Hila"})

    response = auth_client.get("/accounts/1")
    assert response.status_code == 200
    assert response.json() == {"id": 1, "owner": "Hila", "balance": 0}


def test_get_missing_account(auth_client):
    response = auth_client.get("/accounts/99")
    assert response.status_code == 404
    assert response.json() == {"detail": "Account not found"}


def test_deposit(auth_client):
    auth_client.post("/accounts", json={"owner": "Hila"})
    response = auth_client.post("/accounts/1/deposits", json={"amount": 5000})
    assert response.status_code == 200
    assert response.json() == {"id": 1, "owner": "Hila", "balance": 5000}


def test_deposit_negative_amount(auth_client):
    auth_client.post("/accounts", json={"owner": "Hila"})
    response = auth_client.post("/accounts/1/deposits", json={"amount": -500})
    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "greater_than"


def test_deposit_missing_account(auth_client):
    auth_client.post("/accounts", json={"owner": "Hila"})
    response = auth_client.post("/accounts/99/deposits", json={"amount": 5000})
    assert response.status_code == 404
    assert response.json() == {"detail": "Account not found"}


def test_transfer(two_accounts):
    response = two_accounts.post(
        "/transfers", json={"from_account_id": 1, "to_account_id": 2, "amount": 3000}
    )
    assert response.status_code == 200
    assert response.json() == {"id": 1, "owner": "Hila", "balance": 2000}

    response_2 = two_accounts.get("/accounts/2")
    assert response_2.json() == {"id": 2, "owner": "Dana", "balance": 3000}


def test_transfer_same_account(two_accounts):
    response = two_accounts.post(
        "/transfers", json={"from_account_id": 1, "to_account_id": 1, "amount": 500}
    )
    assert response.status_code == 400
    assert response.json() == {"detail": "Cannot transfer to the same account"}

    response_2 = two_accounts.get("/accounts/1")
    assert response_2.json() == {"id": 1, "owner": "Hila", "balance": 5000}


def test_transfer_missing_source(two_accounts):
    response = two_accounts.post(
        "/transfers", json={"from_account_id": 99, "to_account_id": 1, "amount": 500}
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "Source account not found"}

    response_2 = two_accounts.get("/accounts/1")
    assert response_2.json() == {"id": 1, "owner": "Hila", "balance": 5000}


def test_transfer_missing_target(two_accounts):
    response = two_accounts.post(
        "/transfers", json={"from_account_id": 1, "to_account_id": 99, "amount": 500}
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "Target account not found"}

    response_2 = two_accounts.get("/accounts/1")
    assert response_2.json() == {"id": 1, "owner": "Hila", "balance": 5000}


def test_transfer_insufficient_funds(two_accounts):
    response = two_accounts.post(
        "/transfers", json={"from_account_id": 1, "to_account_id": 2, "amount": 8000}
    )
    assert response.status_code == 400
    assert response.json() == {"detail": "Insufficient funds"}

    response_2 = two_accounts.get("/accounts/1")
    response_3 = two_accounts.get("/accounts/2")
    assert response_2.json() == {"id": 1, "owner": "Hila", "balance": 5000}
    assert response_3.json() == {"id": 2, "owner": "Dana", "balance": 0}


def test_transactions_history(two_accounts):
    two_accounts.post(
        "/transfers", json={"from_account_id": 1, "to_account_id": 2, "amount": 3000}
    )
    response = two_accounts.get("/accounts/1/transactions")

    data = response.json()
    summary = [(t["type"], t["amount"], t["counterparty_id"]) for t in data]

    assert response.status_code == 200
    assert summary == [("deposit", 5000, None), ("transfer_out", -3000, 2)]


def test_transactions_empty(auth_client):
    auth_client.post("/accounts", json={"owner": "Test"})
    response = auth_client.get("/accounts/1/transactions")

    assert response.status_code == 200
    assert response.json() == []


def test_transactions_missing_account(auth_client):
    response = auth_client.get("/accounts/99/transactions")
    assert response.status_code == 404
    assert response.json() == {"detail": "Account not found"}


def test_transactions_sum_equals_balance(two_accounts):
    two_accounts.post(
        "/transfers", json={"from_account_id": 1, "to_account_id": 2, "amount": 3000}
    )

    response_1 = two_accounts.get("/accounts/1/transactions")
    data = response_1.json()
    total = sum([t["amount"] for t in data])

    response_2 = two_accounts.get("/accounts/1")

    assert total == response_2.json()["balance"]


def test_transfer_same_key_runs_once(two_accounts):
    response_1 = two_accounts.post(
        "/transfers",
        json={"from_account_id": 1, "to_account_id": 2, "amount": 2000},
        headers={"Idempotency-Key": "abc"},
    )

    response_2 = two_accounts.post(
        "/transfers",
        json={"from_account_id": 1, "to_account_id": 2, "amount": 2000},
        headers={"Idempotency-Key": "abc"},
    )

    assert response_1.json() == response_2.json()
    assert response_2.status_code == 200
    assert response_2.json() == {"id": 1, "owner": "Hila", "balance": 3000}

    data = two_accounts.get("/accounts/1/transactions").json()
    outs = [t for t in data if t["type"] == "transfer_out"]
    assert len(outs) == 1


def test_transfer_different_keys_run_twice(two_accounts):
    response_1 = two_accounts.post(
        "/transfers",
        json={"from_account_id": 1, "to_account_id": 2, "amount": 2000},
        headers={"Idempotency-Key": "abc"},
    )

    response_2 = two_accounts.post(
        "/transfers",
        json={"from_account_id": 1, "to_account_id": 2, "amount": 2000},
        headers={"Idempotency-Key": "xyz"},
    )

    assert response_1.json() == {"id": 1, "owner": "Hila", "balance": 3000}
    assert response_2.json() == {"id": 1, "owner": "Hila", "balance": 1000}


def test_concurrent_transfers(two_accounts):
    def send():
        return two_accounts.post(
            "/transfers",
            json={"from_account_id": 1, "to_account_id": 2, "amount": 3000},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(send) for _ in range(2)]
        responses = [f.result() for f in futures]

    statuses = sorted(r.status_code for r in responses)

    assert statuses == [200, 400]

    assert two_accounts.get("/accounts/1").json()["balance"] == 2000
    assert two_accounts.get("/accounts/2").json()["balance"] == 3000


def test_register(client):
    response = client.post(
        "/users", json={"username": "hila", "password": "gdfnjgfdsg4434fdfdf3"}
    )
    assert response.status_code == 201
    assert response.json() == {"id": 1, "username": "hila"}


def test_register_duplicate_username(client):
    client.post("/users", json={"username": "hila", "password": "gdfnjgfdsg4434fdfdf3"})
    response = client.post(
        "/users", json={"username": "hila", "password": "gdfnjgfds34344434fdfdf3"}
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "Username is already taken"}


def test_register_strips_username(client):
    response = client.post(
        "/users", json={"username": "  hila  ", "password": "gdfnjgfdsg4434fdfdf3"}
    )
    assert response.json() == {"id": 1, "username": "hila"}


def test_login(client):
    client.post("/users", json={"username": "hila", "password": "gdfnjgfdsg4434fdfdf3"})

    response = client.post(
        "/login", json={"username": "hila", "password": "gdfnjgfdsg4434fdfdf3"}
    )

    assert response.status_code == 200

    token_encoded = response.json()["access_token"]
    token_decoded = jwt.decode(token_encoded, SECRET_KEY, algorithms=[ALGORITHM])

    assert response.json()["token_type"] == "bearer"
    assert token_decoded["sub"] == "1"


def test_login_wrong_password(client):
    client.post("/users", json={"username": "hila", "password": "gdfnjgfdsg4434fdfdf3"})

    response = client.post(
        "/login", json={"username": "hila", "password": "gdfnjgfdss4434fdfdf3"}
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid username or password"}


def test_login_unknown_user(client):
    response = client.post(
        "/login", json={"username": "hila", "password": "gdfnjgfdss4434fdfdf3"}
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid username or password"}


def test_me(client, auth_headers):
    response = client.get("/me", headers=auth_headers)

    assert response.status_code == 200
    assert response.json() == {"id": 1}


def test_me_without_token(client):
    response = client.get("/me")

    assert response.status_code == 401
    assert response.json() == {"detail": "Not authenticated"}


def test_me_invalid_token(client):
    response = client.get("/me", headers={"Authorization": "Bearer not-a-real-token"})

    assert response.status_code == 401
    assert response.json() == {"detail": "Could not validate credentials"}


def login_as(client, username):
    client.post(
        "/users", json={"username": username, "password": "gdfnjgfdsg4434fdfdf3"}
    )
    login = client.post(
        "/login", json={"username": username, "password": "gdfnjgfdsg4434fdfdf3"}
    )

    token = login.json()["access_token"]

    return {"Authorization": f"Bearer {token}"}


def test_other_user_cannot_view_account(two_accounts):
    yossi = login_as(two_accounts, "yossi")

    response = two_accounts.get("/accounts/1", headers=yossi)

    assert response.status_code == 404
    assert response.json() == {"detail": "Account not found"}


def test_other_user_cannot_transfer_from_account(two_accounts):
    yossi = login_as(two_accounts, "yossi")

    response = two_accounts.post(
        "/transfers",
        json={"from_account_id": 1, "to_account_id": 2, "amount": 1000},
        headers=yossi,
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Source account not found"}

    balance = two_accounts.get("/accounts/1").json()["balance"]
    assert balance == 5000


def test_idempotency_key_is_per_user(two_accounts):
    yossi = login_as(two_accounts, "yossi")
    two_accounts.post("/accounts", json={"owner": "Yossi"}, headers=yossi)
    two_accounts.post("/accounts/3/deposits", json={"amount": 1000}, headers=yossi)

    two_accounts.post(
        "/transfers",
        json={"from_account_id": 1, "to_account_id": 2, "amount": 2000},
        headers={"Idempotency-Key": "abc"},
    )

    response = two_accounts.post(
        "/transfers",
        json={"from_account_id": 3, "to_account_id": 1, "amount": 200},
        headers={**yossi, "Idempotency-Key": "abc"},
    )

    assert response.status_code == 200
    assert response.json() == {"id": 3, "owner": "Yossi", "balance": 800}


def test_concurrent_requests_same_idempotency_key(two_accounts):
    def send():
        return two_accounts.post(
            "/transfers",
            json={"from_account_id": 1, "to_account_id": 2, "amount": 1000},
            headers={"Idempotency-Key": "k1"},
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(send) for _ in range(4)]
        responses = [f.result() for f in futures]

    assert [r.status_code for r in responses] == [200, 200, 200, 200]
    assert all(r.json() == responses[0].json() for r in responses)

    balance = two_accounts.get("/accounts/1").json()["balance"]
    assert balance == 4000


def test_idempotency_key_reused_with_different_amount(two_accounts):
    two_accounts.post(
        "/transfers",
        json={"from_account_id": 1, "to_account_id": 2, "amount": 1000},
        headers={"Idempotency-Key": "k1"},
    )

    response = two_accounts.post(
        "/transfers",
        json={"from_account_id": 1, "to_account_id": 2, "amount": 2000},
        headers={"Idempotency-Key": "k1"},
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": "Idempotency-Key was already used with a different request"
    }

    balance = two_accounts.get("/accounts/1").json()["balance"]
    assert balance == 4000


def test_concurrent_same_key_when_balance_covers_one_transfer(two_accounts):
    def send():
        return two_accounts.post(
            "/transfers",
            json={"from_account_id": 1, "to_account_id": 2, "amount": 5000},
            headers={"Idempotency-Key": "k1"},
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(send) for _ in range(4)]
        responses = [f.result() for f in futures]

    assert [r.status_code for r in responses] == [200, 200, 200, 200]
    assert all(r.json() == responses[0].json() for r in responses)

    balance = two_accounts.get("/accounts/1").json()["balance"]
    assert balance == 0
