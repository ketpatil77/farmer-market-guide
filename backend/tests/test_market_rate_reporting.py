from datetime import UTC, datetime, timedelta, timezone

from app.core.storage import write_store


def test_valid_report_201(client, seed_users):
    response = client.post(
        "/api/market-rates",
        json={"user_id": "buyer-1", "crop": "Onion", "city": "Pune", "price_per_quintal": 1800},
    )
    assert response.status_code == 201


def test_duplicate_same_user_crop_city_under_1hr_429(client, seed_users):
    payload = {"user_id": "buyer-1", "crop": "Onion", "city": "Pune", "price_per_quintal": 1800}
    assert client.post("/api/market-rates", json=payload).status_code == 201
    response = client.post("/api/market-rates", json=payload)
    assert response.status_code == 429


def test_same_user_after_1hr_201(client, seed_users):
    old_time = (datetime.utcnow() - timedelta(hours=2)).isoformat()
    assert client.post(
        "/api/market-rates",
        json={"user_id": "buyer-1", "crop": "Onion", "city": "Pune", "price_per_quintal": 1700, "recorded_at": old_time},
    ).status_code == 201
    response = client.post(
        "/api/market-rates",
        json={"user_id": "buyer-1", "crop": "Onion", "city": "Pune", "price_per_quintal": 1800},
    )
    assert response.status_code == 201


def test_different_user_same_crop_city_under_1hr_201(client, seed_users):
    assert client.post(
        "/api/market-rates",
        json={"user_id": "buyer-1", "crop": "Onion", "city": "Pune", "price_per_quintal": 1700},
    ).status_code == 201
    response = client.post(
        "/api/market-rates",
        json={"user_id": "buyer-2", "crop": "Onion", "city": "Pune", "price_per_quintal": 1800},
    )
    assert response.status_code == 201


def test_price_outlier_gt_50000_400(client, seed_users):
    response = client.post(
        "/api/market-rates",
        json={"user_id": "buyer-1", "crop": "Onion", "city": "Pune", "price_per_quintal": 50001},
    )
    assert response.status_code == 400


def test_average_of_3_reports_correct(client, seed_users):
    client.post("/api/market-rates", json={"user_id": "buyer-1", "crop": "Onion", "city": "Pune", "price_per_quintal": 1500})
    client.post("/api/market-rates", json={"user_id": "buyer-2", "crop": "Onion", "city": "Pune", "price_per_quintal": 1800})
    client.post("/api/market-rates", json={"user_id": "farmer-1", "crop": "Onion", "city": "Pune", "price_per_quintal": 2100})
    response = client.get("/api/market-rates", params={"crop": "Onion", "city": "Pune"})
    assert response.status_code == 200
    assert response.json()["average_price_per_quintal"] == 1800.0


def test_reports_older_than_7_days_excluded_from_average(client, seed_users):
    old_date = (datetime.utcnow() - timedelta(days=8)).isoformat()
    client.post(
        "/api/market-rates",
        json={"user_id": "buyer-1", "crop": "Onion", "city": "Pune", "price_per_quintal": 1000, "recorded_at": old_date},
    )
    client.post(
        "/api/market-rates",
        json={"user_id": "buyer-2", "crop": "Onion", "city": "Pune", "price_per_quintal": 2000},
    )
    response = client.get("/api/market-rates", params={"crop": "Onion", "city": "Pune"})
    assert response.json()["average_price_per_quintal"] == 2000.0


def test_offset_timestamp_and_legacy_utc_can_be_compared(client, seed_users):
    payload = {"user_id": "buyer-1", "crop": "Onion", "city": "Pune", "price_per_quintal": 1800}
    now = datetime.now(UTC).replace(microsecond=0)
    old_utc = (now - timedelta(minutes=20)).replace(tzinfo=None)
    assert client.post("/api/market-rates", json={**payload, "recorded_at": old_utc.isoformat()}).status_code == 201

    # The offset representation is later, but within the same reporting window.
    offset = timezone(timedelta(hours=5, minutes=30))
    reported = now.astimezone(offset)
    assert client.post("/api/market-rates", json={**payload, "recorded_at": reported.isoformat()}).status_code == 429
    distinct = client.post(
        "/api/market-rates",
        json={**payload, "user_id": "buyer-2", "recorded_at": reported.isoformat()},
    )
    assert distinct.status_code == 201
    assert distinct.json()["recorded_at"] == now.replace(tzinfo=None).isoformat()

    response = client.get("/api/market-rates", params={"crop": "Onion", "city": "Pune"})
    assert response.status_code == 200
    assert response.json()["average_price_per_quintal"] == 1800.0
    assert [row["user_id"] for row in response.json()["items"]] == ["buyer-2", "buyer-1"]


def test_price_history_sorts_legacy_offset_rows_by_instant(client):
    write_store("market_rates.json", [
        {"crop": "Onion", "city": "Pune", "price_per_quintal": 2000, "recorded_at": "2026-01-01T08:00:00"},
        {"crop": "Onion", "city": "Pune", "price_per_quintal": 1800, "recorded_at": "2026-01-01T09:00:00+05:30"},
    ])
    response = client.get("/api/analytics/price-history/Onion")
    assert response.status_code == 200
    assert [row["price"] for row in response.json()] == [1800, 2000]
