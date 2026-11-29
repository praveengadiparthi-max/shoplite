import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from sqlalchemy import create_engine, text

# Required: crash at startup if missing ("fail fast")
DATABASE_URL = os.environ["DATABASE_URL"]

engine = create_engine(DATABASE_URL)

CREATE_USERS_TABLE = """
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT now()
)
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs once when the service starts
    with engine.begin() as conn:
        conn.execute(text(CREATE_USERS_TABLE))
    yield


app = FastAPI(title="user-service", lifespan=lifespan)


@app.get("/health")
def health():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": "ok"}
    except Exception:
        raise HTTPException(status_code=503, detail="database unavailable")