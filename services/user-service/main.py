import os
from contextlib import asynccontextmanager

import bcrypt
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

# Required: crash at startup if missing ("fail fast")
DATABASE_URL = os.environ["DATABASE_URL"]

engine = create_engine(DATABASE_URL, pool_pre_ping=True)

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


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)


class UserOut(BaseModel):
    id: int
    email: str


@app.post("/register", status_code=201, response_model=UserOut)
def register(req: RegisterRequest):
    password_hash = bcrypt.hashpw(req.password.encode(), bcrypt.gensalt()).decode()
    try:
        with engine.begin() as conn:
            row = conn.execute(
                text(
                    "INSERT INTO users (email, password_hash) "
                    "VALUES (:email, :password_hash) RETURNING id, email"
                ),
                {"email": req.email, "password_hash": password_hash},
            ).one()
    except IntegrityError:
        raise HTTPException(status_code=409, detail="email already registered")
    return {"id": row.id, "email": row.email}
