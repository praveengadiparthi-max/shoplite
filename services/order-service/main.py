import os
from contextlib import asynccontextmanager

import httpx
import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text

PRODUCT_SERVICE_URL = os.getenv("PRODUCT_SERVICE_URL", "http://localhost:8001")
DATABASE_URL = os.environ["DATABASE_URL"]   # required: fail fast if missing
JWT_SECRET = os.environ["JWT_SECRET"]       # same secret as user-service
JWT_ALGORITHM = "HS256"

engine = create_engine(DATABASE_URL, pool_pre_ping=True)

# Two tables: one row per order, one row per product inside an order.
# No foreign key to "users": that table belongs to user-service.
CREATE_TABLES = [
    """
    CREATE TABLE IF NOT EXISTS orders (
        id SERIAL PRIMARY KEY,
        user_id INTEGER NOT NULL,
        total NUMERIC(10, 2) NOT NULL,
        created_at TIMESTAMPTZ DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS order_items (
        id SERIAL PRIMARY KEY,
        order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
        product_id INTEGER NOT NULL,
        product_name TEXT NOT NULL,
        unit_price NUMERIC(10, 2) NOT NULL,
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        line_total NUMERIC(10, 2) NOT NULL
    )
    """,
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs once at startup: create the tables if they don't exist yet
    with engine.begin() as conn:
        for sql in CREATE_TABLES:
            conn.execute(text(sql))
    yield


app = FastAPI(title="order-service", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- Request models ----------
class OrderItemRequest(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)


class OrderRequest(BaseModel):
    items: list[OrderItemRequest] = Field(min_length=1)   # at least one item


# ---------- Auth ----------
bearer = HTTPBearer()


def current_user_id(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> int:
    """Check the token's signature with the shared secret. No call to user-service needed."""
    try:
        payload = jwt.decode(creds.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="invalid token")
    return int(payload["sub"])


# ---------- Helpers ----------
def fetch_product(product_id: int) -> dict:
    """Ask product-service for one product (name + current price)."""
    try:
        resp = httpx.get(f"{PRODUCT_SERVICE_URL}/products/{product_id}", timeout=3.0)
    except httpx.RequestError:
        raise HTTPException(status_code=503, detail="product-service is unavailable")
    if resp.status_code == 404:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found")
    return resp.json()


def item_dict(row) -> dict:
    return {
        "product_id": row["product_id"],
        "product_name": row["product_name"],
        "unit_price": float(row["unit_price"]),
        "quantity": row["quantity"],
        "line_total": float(row["line_total"]),
    }


def order_dict(row, items) -> dict:
    return {
        "id": row.id,
        "user_id": row.user_id,
        "total": float(row.total),
        "created_at": row.created_at.isoformat(),
        "items": [item_dict(i) for i in items],
    }


# ---------- Routes ----------
@app.get("/health")
def health():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": "ok"}
    except Exception:
        raise HTTPException(status_code=503, detail="database unavailable")


@app.get("/orders")
def list_orders(user_id: int = Depends(current_user_id)):
    with engine.connect() as conn:
        orders = conn.execute(
            text("SELECT id, user_id, total, created_at FROM orders "
                 "WHERE user_id = :uid ORDER BY id DESC"),
            {"uid": user_id},
        ).all()
        items = conn.execute(
            text("SELECT oi.order_id, oi.product_id, oi.product_name, oi.unit_price, "
                 "oi.quantity, oi.line_total "
                 "FROM order_items oi JOIN orders o ON o.id = oi.order_id "
                 "WHERE o.user_id = :uid ORDER BY oi.id"),
            {"uid": user_id},
        ).mappings().all()

    # Group the items under their order
    items_by_order = {}
    for item in items:
        items_by_order.setdefault(item["order_id"], []).append(item)
    return [order_dict(o, items_by_order.get(o.id, [])) for o in orders]


@app.post("/orders", status_code=201)
def create_order(req: OrderRequest, user_id: int = Depends(current_user_id)):
    # 1. Look up every product first (name + price come from product-service, not the client)
    lines = []
    for item in req.items:
        product = fetch_product(item.product_id)
        lines.append({
            "product_id": product["id"],
            "product_name": product["name"],
            "unit_price": product["price"],
            "quantity": item.quantity,
            "line_total": round(product["price"] * item.quantity, 2),
        })
    total = round(sum(line["line_total"] for line in lines), 2)

    # 2. Save the order and all its items in ONE transaction: all or nothing
    with engine.begin() as conn:
        order = conn.execute(
            text("INSERT INTO orders (user_id, total) VALUES (:uid, :total) "
                 "RETURNING id, user_id, total, created_at"),
            {"uid": user_id, "total": total},
        ).one()
        for line in lines:
            conn.execute(
                text("INSERT INTO order_items "
                     "(order_id, product_id, product_name, unit_price, quantity, line_total) "
                     "VALUES (:order_id, :product_id, :product_name, :unit_price, :quantity, :line_total)"),
                {"order_id": order.id, **line},
            )
    return order_dict(order, lines)