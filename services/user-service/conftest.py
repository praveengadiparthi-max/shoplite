import os

# main.py reads these the moment it is imported, so set them FIRST.
# setdefault = "use this value only if it isn't already set" (CI sets its own).
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://postgres:test@localhost:5433/postgres")
os.environ.setdefault("JWT_SECRET", "test-only-secret-not-used-anywhere-real-0123456789")

import pytest
from fastapi.testclient import TestClient
from main import app


@pytest.fixture(scope="session")
def client():
    # "with" runs the app's startup code (creates the users table), and shutdown at the end
    with TestClient(app) as c:
        yield c