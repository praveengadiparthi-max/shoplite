import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from fastapi.middleware.cors import CORSMiddleware
import bcrypt
import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

# Required: crash at startup if missing ("fail fast")
DATABASE_URL = os.environ["DATABASE_URL"]
JWT_SECRET = os.environ["JWT_SECRET"]
JWT_ALGORITHM = "HS256"
TOKEN_MINUTES = 60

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
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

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


# ---------- Login (step 4) ----------

class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


@app.post("/login", response_model=TokenOut)
def login(req: LoginRequest):
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT id, password_hash FROM users WHERE email = :email"),
            {"email": req.email},
        ).first()

    # Same error for "no such user" and "wrong password",
    # so nobody can use this to discover which emails are registered.
    if row is None or not bcrypt.checkpw(req.password.encode(), row.password_hash.encode()):
        raise HTTPException(status_code=401, detail="invalid email or password")

    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(row.id),                              # user id (must be a string)
        "iat": now,                                      # issued at
        "exp": now + timedelta(minutes=TOKEN_MINUTES),   # expires
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
    return {"access_token": token}
    

bearer = HTTPBearer()  # reads the "Authorization: Bearer <token>" header


def current_user_id(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> int:
    try:
        payload = jwt.decode(creds.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="invalid token")
    return int(payload["sub"])


@app.get("/me", response_model=UserOut)
def me(user_id: int = Depends(current_user_id)):
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT id, email FROM users WHERE id = :id"),
            {"id": user_id},
        ).first()
    if row is None:
        raise HTTPException(status_code=401, detail="user no longer exists")
    return {"id": row.id, "email": row.email}