def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200


def test_orders_need_a_token(client):
    r = client.get("/orders")
    assert r.status_code == 401


def test_create_and_list_order(client, auth, fake_products):
    body = {"items": [{"product_id": 1, "quantity": 2}, {"product_id": 2, "quantity": 1}]}
    r = client.post("/orders", json=body, headers=auth)
    assert r.status_code == 201
    order = r.json()
    assert order["total"] == 119.97          # 2 x 49.99 + 1 x 19.99
    assert len(order["items"]) == 2

    r = client.get("/orders", headers=auth)
    assert r.status_code == 200
    assert any(o["id"] == order["id"] for o in r.json())


def test_unknown_product(client, auth, fake_products):
    r = client.post("/orders", json={"items": [{"product_id": 999, "quantity": 1}]}, headers=auth)
    assert r.status_code == 404


def test_quantity_must_be_positive(client, auth, fake_products):
    r = client.post("/orders", json={"items": [{"product_id": 1, "quantity": 0}]}, headers=auth)
    assert r.status_code == 422