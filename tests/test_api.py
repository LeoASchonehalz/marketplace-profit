import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from conftest import LINKS_FILE, ML_FILE, PRODUCTS_FILE, SHOPEE_FILE
from sales_profit.api.app import create_app

pytestmark = pytest.mark.db
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def client(session, db_engine):
    # `session` empties the tables; the app opens its own sessions.
    app = create_app(sessionmaker(db_engine, expire_on_commit=False))
    with TestClient(app) as client:
        yield client


def upload_orders(client, marketplace, path):
    with open(path, "rb") as f:
        return client.post("/api/imports/orders", data={"marketplace": marketplace}, files=[("files", (path.name, f, XLSX))])


@pytest.fixture
def loaded(client):
    with open(PRODUCTS_FILE, "rb") as f:
        assert client.post("/api/imports/products", files={"file": ("custos.csv", f, "text/csv")}).status_code == 200
    assert upload_orders(client, "mercadolivre", ML_FILE).status_code == 200
    assert upload_orders(client, "shopee", SHOPEE_FILE).status_code == 200
    return client


def pair(report, sku, marketplace):
    return next(
        r["summary"] for r in report["by_product_marketplace"]
        if r["product"]["id"] == sku and r["marketplace"] == marketplace
    )


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_marketplaces(client):
    assert {m["id"] for m in client.get("/api/marketplaces").json()} == {"shopee", "mercadolivre"}


def test_upload_twice_does_not_duplicate(loaded):
    result = upload_orders(loaded, "shopee", SHOPEE_FILE).json()
    assert result == [{"file_name": SHOPEE_FILE.name, "new_orders": 0, "updated_orders": 0, "unchanged_orders": 6}]
    assert len(loaded.get("/api/imports").json()) == 3


def test_report_money_is_exact_string(loaded):
    report = loaded.get("/api/report").json()
    mug = pair(report, "CAN-350", "mercadolivre")
    assert mug["revenue"] == "199.50"
    assert mug["profit"] == "60.44"
    assert mug["margin_percent"] == "30.30"
    assert report["filters"]["tax_rate_percent"] == "6.00"


def test_pending_cost_is_null_not_zero(loaded):
    lamp = pair(loaded.get("/api/report").json(), "LUM-USB", "shopee")
    assert lamp["profit"] is None
    assert lamp["product_cost"] is None
    assert lamp["pending_units"] == 1


def test_unlinked_listing_then_manual_link(loaded):
    report = loaded.get("/api/report").json()
    assert [l["external_id"] for l in report["unlinked_listings"]] == ["FONEX-PRETO"]
    assert [l["external_id"] for l in loaded.get("/api/listings?unlinked=true").json()] == ["FONEX-PRETO"]

    response = loaded.put("/api/listings/shopee/FONEX-PRETO/link", json={"sku": "FONE-X-PT"})
    assert response.status_code == 200
    assert response.json()["link_source"] == "manual"

    report = loaded.get("/api/report").json()
    assert report["unlinked_listings"] == []
    assert pair(report, "FONE-X-PT", "shopee")["profit"] == "39.11"
    assert pair(report, "FONE-X-PT", "shopee")["returns_loss"] == "20.00"


def test_filters(loaded):
    report = loaded.get(
        "/api/report", params={"marketplace": "shopee", "product": "CAN-350", "start": "2026-11-01", "end": "2026-11-05"}
    ).json()
    assert [m["marketplace"] for m in report["by_marketplace"]] == ["shopee"]
    assert report["total"]["revenue"] == "85.80"  # only order 2611FICT01
    assert report["total"]["cancelled_orders"] == 0
    assert [m["month"] for m in report["by_month"]] == ["2026-11"]


def test_tax_rate_parameter(loaded):
    mug = pair(loaded.get("/api/report", params={"tax_rate": "0"}).json(), "CAN-350", "mercadolivre")
    assert mug["tax"] == "0.00"
    assert mug["profit"] == "72.41"
    assert loaded.get("/api/report", params={"tax_rate": "100"}).status_code == 422


def test_products(loaded):
    products = {p["sku"]: p for p in loaded.get("/api/products").json()}
    assert products["CAN-350"]["current_cost"] == "14.0000"
    assert products["LUM-USB"]["cost_pending"] is True


def test_invalid_inputs(client):
    assert upload_orders(client, "amazon", SHOPEE_FILE).status_code == 422
    assert "marketplace desconhecido" in upload_orders(client, "amazon", SHOPEE_FILE).json()["detail"]
    # A Shopee file sent as Mercado Livre: header not found.
    assert upload_orders(client, "mercadolivre", SHOPEE_FILE).status_code == 422
    with open(LINKS_FILE, "rb") as f:
        bad = client.post("/api/imports/orders", data={"marketplace": "shopee"}, files=[("files", ("x.txt", f, "text/plain"))])
    assert bad.status_code == 422
    assert client.put("/api/listings/shopee/NAO/link", json={"sku": "X"}).status_code == 404
