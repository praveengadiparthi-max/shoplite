import os

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://postgres:test@localhost:5433/postgres")
os.environ.setdefault("JWT_SECRET", "test-only-secret-not-used-anywhere-real-0123456789")

import jwt
import pytest
from fastapi.testclient import TestClient
import main


@pytest.fixture(scope="session")
def client():
    with TestClient(main.app) as c:   # runs startup: creates the orders tables
        yield c


@pytest.fixture
def auth():
    # make a real token the same way user-service would, for user id 42
    token = jwt.encode({"sub": "42"}, os.environ["JWT_SECRET"], algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def fake_products(monkeypatch):
    # Replace the call to product-service with a fake ("mock"),
    # so these tests don't need product-service running.
    catalog = {1: {"id": 1, "name": "Keyboard", "price": 49.99},
               2: {"id": 2, "name": "Mouse", "price": 19.99}}

    def fake_fetch(product_id):
        from fastapi import HTTPException
        if product_id not in catalog:
            raise HTTPException(status_code=404, detail=f"Product {product_id} not found")
        return catalog[product_id]

    monkeypatch.setattr(main, "fetch_product", fake_fetch)