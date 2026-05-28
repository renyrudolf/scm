from httpx import AsyncClient


def skus(payload: dict) -> list[str]:
    return [item["sku"] for item in payload["items"]]


async def test_auth_me_returns_current_user(client: AsyncClient) -> None:
    response = await client.get("/auth/me")

    assert response.status_code == 200
    assert response.json() == {"username": "admin", "role": "admin"}


async def test_search_without_filters_returns_paginated_items(client: AsyncClient) -> None:
    response = await client.post("/items/search", json={})

    assert response.status_code == 200
    body = response.json()
    assert skus(body) == ["A1", "A2", "B1"]
    assert body["page"] == 1
    assert body["page_size"] == 50
    assert body["total_items"] == 3
    assert body["total_pages"] == 1
    assert body["sort_by"] == "id"


async def test_search_combines_structured_filters_with_and(client: AsyncClient) -> None:
    response = await client.post(
        "/items/search",
        json={
            "filters": [
                {"field": "status", "op": "=", "value": "pending"},
                {"field": "warehouse_id", "op": "=", "value": 1},
            ]
        },
    )

    assert response.status_code == 200
    assert skus(response.json()) == ["A1"]


async def test_search_supports_like_and_in_filters(client: AsyncClient) -> None:
    response = await client.post(
        "/items/search",
        json={
            "filters": [
                {"field": "sku", "op": "like", "value": "A%"},
                {"field": "status", "op": "in", "value": ["pending", "done"]},
            ]
        },
    )

    assert response.status_code == 200
    assert skus(response.json()) == ["A1", "A2"]


async def test_search_paginates_results(client: AsyncClient) -> None:
    response = await client.post("/items/search", json={"page": 2, "page_size": 1})

    assert response.status_code == 200
    body = response.json()
    assert skus(body) == ["A2"]
    assert body["page"] == 2
    assert body["page_size"] == 1
    assert body["total_items"] == 3
    assert body["total_pages"] == 3


async def test_search_sorts_results(client: AsyncClient) -> None:
    response = await client.post(
        "/items/search",
        json={"sort_by": "created_at", "sort_dir": "desc"},
    )

    assert response.status_code == 200
    assert skus(response.json()) == ["B1", "A2", "A1"]


async def test_search_rejects_unknown_columns(client: AsyncClient) -> None:
    response = await client.post(
        "/items/search",
        json={"filters": [{"field": "deleted_at", "op": "is null"}]},
    )

    assert response.status_code == 400
    assert "columna" in response.json()["detail"]


async def test_search_rejects_unknown_operators(client: AsyncClient) -> None:
    response = await client.post(
        "/items/search",
        json={"filters": [{"field": "status", "op": "contains", "value": "pending"}]},
    )

    assert response.status_code == 400
    assert "operador" in response.json()["detail"]


async def test_search_rejects_sql_injection_shaped_value(client: AsyncClient) -> None:
    response = await client.post(
        "/items/search",
        json={"filters": [{"field": "warehouse_id", "op": "=", "value": "1 OR 1=1"}]},
    )

    assert response.status_code == 400
    assert "entero" in response.json()["detail"]


async def test_search_rejects_excessive_page_size(client: AsyncClient) -> None:
    response = await client.post("/items/search", json={"page_size": 501})

    assert response.status_code == 400
    assert "page_size" in response.json()["detail"]


async def test_search_rejects_invalid_sort(client: AsyncClient) -> None:
    response = await client.post("/items/search", json={"sort_by": "deleted_at"})

    assert response.status_code == 400
    assert "Ordenacion" in response.json()["detail"]
