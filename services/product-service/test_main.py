from fastapi.testclient import TestClient
from main import app

client = TestClient(app)          # a fake browser that talks to your app


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_list_products():
    r = client.get("/products")
    assert r.status_code == 200
    assert len(r.json()) == 3


def test_product_not_found():
    r = client.get("/products/999")
    assert r.status_code == 404


def test_get_one_product():
    r = client.get("/products/2")       # product number 2
    assert r.status_code == 200         # 200 = OK
    assert r.json()["name"] == "Mouse"  # product 2 is the Mouse