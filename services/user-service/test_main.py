import uuid


def new_email():
    # a different email every time, so tests never clash with each other
    return f"test-{uuid.uuid4().hex[:8]}@example.com"


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok"}


def test_register_login_me(client):
    email = new_email()

    r = client.post("/register", json={"email": email, "password": "password123"})
    assert r.status_code == 201
    assert r.json()["email"] == email

    r = client.post("/login", json={"email": email, "password": "password123"})
    assert r.status_code == 200
    token = r.json()["access_token"]

    r = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["email"] == email


def test_register_same_email_twice(client):
    email = new_email()
    client.post("/register", json={"email": email, "password": "password123"})
    r = client.post("/register", json={"email": email, "password": "password123"})
    assert r.status_code == 409


def test_register_short_password(client):
    r = client.post("/register", json={"email": new_email(), "password": "short"})
    assert r.status_code == 422


def test_login_wrong_password(client):
    email = new_email()
    client.post("/register", json={"email": email, "password": "password123"})
    r = client.post("/login", json={"email": email, "password": "WRONG-password"})
    assert r.status_code == 401


def test_me_with_bad_token(client):
    r = client.get("/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert r.status_code == 401