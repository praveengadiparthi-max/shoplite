import os

import httpx
import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

PRODUCT_SERVICE_URL = os.getenv("PRODUCT_SERVICE_URL", "http://localhost:8001")
JWT_SECRET = os.environ["JWT_SECRET"]   # same secret as user-service
JWT_ALGORITHM = "HS256"

app = FastAPI(title="order-service")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class OrderRequest(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)


class Order(BaseModel):
    id: int
    user_id: int          # NEW: who placed the order
    product_id: int
    product_name: str
    quantity: int
    total: float


orders = []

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


# ---------- Routes ----------
@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/orders")
def list_orders(user_id: int = Depends(current_user_id)):
    # Only return the orders that belong to the logged-in user
    return [o for o in orders if o.user_id == user_id]


@app.post("/orders", status_code=201)
def create_order(req: OrderRequest, user_id: int = Depends(current_user_id)):
    url = f"{PRODUCT_SERVICE_URL}/products/{req.product_id}"
    try:
        resp = httpx.get(url, timeout=3.0)
    except httpx.RequestError:
        raise HTTPException(status_code=503, detail="product-service is unavailable")

    if resp.status_code == 404:
        raise HTTPException(status_code=404, detail="Product not found")

    product = resp.json()
    order = Order(
        id=len(orders) + 1,
        user_id=user_id,
        product_id=product["id"],
        product_name=product["name"],
        quantity=req.quantity,
        total=round(product["price"] * req.quantity, 2),
    )
    orders.append(order)
    return order