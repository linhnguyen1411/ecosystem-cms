from app.models import AnalyticsEvent, AuditLog

from .conftest import auth_headers, make_user


def _create_property(client, headers, **overrides):
    payload = {
        "title": "Lô đất Nam Hòa Xuân",
        "price": 4.5,
        "area": 120,
        "type": "Đất nền",
        "location": "Nam Hòa Xuân, Cẩm Lệ, Đà Nẵng",
        "description": "Lô đất đẹp",
        "images": "https://cdn.example.com/cover.jpg",
        "project_name": "Nam Hòa Xuân",
    }
    payload.update(overrides)
    res = client.post("/api/properties", headers=headers, json=payload)
    assert res.status_code == 200, res.text
    return res.json()["data"]


def test_public_utilities_list_detail_calculate_validation_and_analytics(client, db_session):
    listed = client.get("/api/public/utilities")
    assert listed.status_code == 200
    tools = listed.json()["data"]
    assert [item["key"] for item in tools] == [
        "loan",
        "loan-schedule",
        "transfer-tax",
        "price-per-m2",
        "rental-yield",
        "construction-cost",
        "affordability",
        "commission",
        "ad-copy",
        "compare-assets",
        "legal-checklist",
        "house-direction",
        "menh-ngu-hanh",
        "tuoi-mua-nha",
        "compass",
        "lo-ban",
        "bo-tri-nha",
        "lunar-date",
        "good-days",
        "auspicious-hours",
        "couple-age",
        "cung-menh",
        "sao-han",
        "la-so",
    ]
    for item in tools:
        assert item["formula_version"] == "2026-12-15"
        assert item["updated_at"] == "2026-12-15T00:00:00Z"
        assert item["assumptions"]["note"]
        assert item["inputs"]

    detail = client.get("/api/public/utilities/loan")
    assert detail.status_code == 200
    detail_data = detail.json()["data"]
    assert detail_data["hotline"] == "0947 92 43 43"
    assert detail_data["assumptions"]["default_annual_interest_rate"] == 8.5
    assert detail_data["assumptions"]["default_term_months"] == 240

    unknown = client.get("/api/public/utilities/unknown-tool")
    assert unknown.status_code == 404
    assert unknown.json()["message"] == "Không tìm thấy tiện ích."

    # Loan with explicit rate/term.
    loan = client.post(
        "/api/public/utilities/loan/calculate",
        json={"inputs": {"loan_amount": 1, "annual_interest_rate": 10, "term_months": 12}},
    )
    assert loan.status_code == 200, loan.text
    loan_data = loan.json()["data"]
    assert loan_data["inputs"] == {
        "loan_amount": 1.0,
        "annual_interest_rate": 10.0,
        "term_months": 12,
    }
    assert loan_data["result"]["principal_vnd"] == 1_000_000_000
    # Annuity: P*r*(1+r)^n / ((1+r)^n - 1), r = 10%/12, n = 12.
    monthly_rate = 10 / 100 / 12
    factor = (1 + monthly_rate) ** 12
    expected_monthly = 1_000_000_000 * monthly_rate * factor / (factor - 1)
    assert loan_data["result"]["monthly_payment_vnd"] == round(expected_monthly)
    assert loan_data["result"]["total_payment_vnd"] == round(expected_monthly * 12)
    assert loan_data["result"]["total_interest_vnd"] == round(expected_monthly * 12) - 1_000_000_000

    loan_default = client.post("/api/public/utilities/loan/calculate", json={"loan_amount": 2})
    assert loan_default.status_code == 200
    assert loan_default.json()["data"]["inputs"]["annual_interest_rate"] == 8.5
    assert loan_default.json()["data"]["inputs"]["term_months"] == 240

    transfer = client.post("/api/public/utilities/transfer-tax/calculate", json={"price": 5})
    assert transfer.status_code == 200, transfer.text
    transfer_result = transfer.json()["data"]["result"]
    assert transfer_result["transfer_registration_fee_vnd"] == 25_000_000
    assert transfer_result["personal_income_tax_vnd"] == 100_000_000
    assert transfer_result["notary_fee_vnd"] == 5_000_000
    assert transfer_result["land_registration_fee_vnd"] == 500_000
    assert transfer_result["total_fees_vnd"] == 130_500_000
    assert transfer_result["total_fees_million"] == 130.5

    per_m2 = client.post(
        "/api/public/utilities/price-per-m2/calculate",
        json={"price": 3, "area_m2": 100},
    )
    assert per_m2.status_code == 200, per_m2.text
    assert per_m2.json()["data"]["result"]["price_per_m2_vnd"] == 30_000_000
    assert per_m2.json()["data"]["result"]["price_per_m2_million"] == 30.0

    rental = client.post(
        "/api/public/utilities/rental-yield/calculate",
        json={"price": 4, "monthly_rent": 15},
    )
    assert rental.status_code == 200, rental.text
    rental_result = rental.json()["data"]["result"]
    assert rental_result["gross_annual_rent_million"] == 180.0
    assert rental_result["annual_cost_million"] == 18.0
    assert rental_result["net_annual_rent_million"] == 162.0
    assert rental_result["gross_yield_percent"] == 4.5
    assert rental_result["net_yield_percent"] == 4.05
    assert rental_result["payback_years"] == 24.69

    construction = client.post(
        "/api/public/utilities/construction-cost/calculate",
        json={"area_m2": 100, "floors": 3, "package": "premium"},
    )
    assert construction.status_code == 200, construction.text
    construction_result = construction.json()["data"]["result"]
    assert construction_result["total_floor_area_m2"] == 300.0
    assert construction_result["rate_vnd_per_m2"] == 10_000_000
    assert construction_result["total_cost_vnd"] == 3_000_000_000
    assert construction_result["total_cost_billion"] == 3.0
    assert construction_result["package_label"] == "Cao cấp"

    construction_default = client.post(
        "/api/public/utilities/construction-cost/calculate", json={"area_m2": 50}
    )
    assert construction_default.status_code == 200
    default_result = construction_default.json()["data"]["result"]
    assert default_result["package"] == "standard"
    assert default_result["total_floor_area_m2"] == 50.0
    assert default_result["rate_vnd_per_m2"] == 7_000_000

    # Input validation messages.
    missing = client.post("/api/public/utilities/loan/calculate", json={})
    assert missing.status_code == 400
    assert "Vui lòng nhập" in missing.json()["message"]

    bad_number = client.post(
        "/api/public/utilities/price-per-m2/calculate",
        json={"price": "abc", "area_m2": 100},
    )
    assert bad_number.status_code == 400
    assert bad_number.json()["message"] == "Giá bán phải là số hợp lệ."

    non_positive = client.post(
        "/api/public/utilities/price-per-m2/calculate",
        json={"price": 3, "area_m2": -5},
    )
    assert non_positive.status_code == 400
    assert non_positive.json()["message"] == "Diện tích phải lớn hơn 0."

    bad_term = client.post(
        "/api/public/utilities/loan/calculate",
        json={"loan_amount": 1, "term_months": 601},
    )
    assert bad_term.status_code == 400
    assert bad_term.json()["message"] == "Thời hạn vay phải từ 1 đến 600 tháng."

    bad_package = client.post(
        "/api/public/utilities/construction-cost/calculate",
        json={"area_m2": 100, "package": "luxury"},
    )
    assert bad_package.status_code == 400
    assert bad_package.json()["message"] == "Gói xây dựng không hợp lệ."

    events = db_session.query(AnalyticsEvent).filter(AnalyticsEvent.event_type == "utility_use").all()
    assert len(events) == 7
    loan_events = [event for event in events if event.entity_id == "loan"]
    assert len(loan_events) == 2
    assert loan_events[0].entity_type == "utility"
    assert loan_events[0].meta["formula_version"] == "2026-12-15"
    assert loan_events[0].meta["inputs"]["loan_amount"] == 1.0


def test_utility_matching_and_compare_properties(client, db_session, admin_headers):
    cheap = _create_property(client, admin_headers, title="Đất Xuân A", price=3.0, area=100)
    mid = _create_property(client, admin_headers, title="Đất Xuân B", price=4.5, area=150)
    far = _create_property(client, admin_headers, title="Đất Xuân C xa", price=8.0, area=200)
    hidden = _create_property(client, admin_headers, title="Đất Xuân ẩn", price=3.5, status="hidden")
    _create_property(
        client,
        admin_headers,
        title="Nhà Hòa Khánh",
        price=3.2,
        area=90,
        type="Nhà phố",
        area_name="Hòa Khánh",
        location="Hòa Khánh, Liên Chiểu, Đà Nẵng",
    )

    calc = client.post(
        "/api/public/utilities/loan/calculate",
        json={
            "inputs": {
                "loan_amount": 4.5,
                "preferred_area": "Nam Hòa Xuân",
                "property_type": "Đất nền",
            }
        },
    )
    assert calc.status_code == 200, calc.text
    matching = calc.json()["data"]["matching_properties"]
    assert [item["id"] for item in matching[:2]] == [cheap["id"], mid["id"]]
    matched_ids = {item["id"] for item in matching}
    assert far["id"] not in matched_ids
    assert hidden["id"] not in matched_ids

    # Construction cost without explicit budget still filters by area/type inputs.
    construction = client.post(
        "/api/public/utilities/construction-cost/calculate",
        json={"area_m2": 100, "preferred_area": "Hòa Khánh"},
    )
    assert construction.status_code == 200
    assert [item["title"] for item in construction.json()["data"]["matching_properties"]] == [
        "Nhà Hòa Khánh"
    ]

    compared = client.post(
        "/api/public/utilities/compare-properties",
        json={"property_ids": [cheap["id"], mid["id"]]},
    )
    assert compared.status_code == 200, compared.text
    data = compared.json()["data"]
    assert [item["id"] for item in data["properties"]] == [cheap["id"], mid["id"]]
    assert data["properties"][0]["price_per_m2_vnd"] == 30_000_000
    assert data["properties"][1]["price_per_m2_vnd"] == 30_000_000
    assert data["cheapest"]["property_id"] == cheap["id"]
    assert data["lowest_price_per_m2"]["price_per_m2_vnd"] == 30_000_000

    alias = client.post(
        "/api/public/utilities/compare-properties",
        json={"property_a_id": cheap["slug"], "property_b_id": mid["id"]},
    )
    assert alias.status_code == 200
    assert [item["id"] for item in alias.json()["data"]["properties"]] == [cheap["id"], mid["id"]]

    too_few = client.post(
        "/api/public/utilities/compare-properties", json={"property_ids": [cheap["id"]]}
    )
    assert too_few.status_code == 400
    assert too_few.json()["message"] == "Vui lòng chọn ít nhất 2 bất động sản để so sánh."

    with_hidden = client.post(
        "/api/public/utilities/compare-properties",
        json={"property_ids": [cheap["id"], hidden["id"]]},
    )
    assert with_hidden.status_code == 404
    assert with_hidden.json()["message"] == "Không tìm thấy bất động sản."


def test_admin_utility_update_assumptions_status_and_audit(client, db_session, admin_headers):
    member = make_user(db_session, email="util-member@example.com", role="member")
    assert client.get("/api/utilities", headers=auth_headers(member)).status_code == 403
    assert (
        client.put("/api/utilities/loan", headers=auth_headers(member), json={"name": "Hack"}).status_code
        == 403
    )

    listed = client.get("/api/utilities", headers=admin_headers)
    assert listed.status_code == 200
    assert len(listed.json()["data"]) == 24

    updated = client.put(
        "/api/utilities/loan",
        headers=admin_headers,
        json={
            "name": "Tính vay mua nhà",
            "formula_version": "2026-12-16",
            "assumptions": {"default_annual_interest_rate": 9, "default_term_months": 180},
        },
    )
    assert updated.status_code == 200, updated.text
    updated_data = updated.json()["data"]
    assert updated_data["name"] == "Tính vay mua nhà"
    assert updated_data["formula_version"] == "2026-12-16"
    assert updated_data["assumptions"]["default_annual_interest_rate"] == 9
    assert updated_data["assumptions"]["default_term_months"] == 180
    # Existing assumptions that were not overridden are preserved.
    assert updated_data["assumptions"]["interest_method"] == "Dư nợ giảm dần (annuity)"
    assert updated_data["assumptions"]["note"]
    assert updated_data["updated_at"] != "2026-12-15T00:00:00Z"

    calc = client.post("/api/public/utilities/loan/calculate", json={"loan_amount": 2})
    assert calc.status_code == 200
    assert calc.json()["data"]["formula_version"] == "2026-12-16"
    assert calc.json()["data"]["assumptions"]["default_annual_interest_rate"] == 9
    assert calc.json()["data"]["inputs"]["annual_interest_rate"] == 9.0
    assert calc.json()["data"]["inputs"]["term_months"] == 180

    unknown = client.put("/api/utilities/unknown", headers=admin_headers, json={"name": "X"})
    assert unknown.status_code == 404

    deactivated = client.put(
        "/api/utilities/loan", headers=admin_headers, json={"status": "inactive"}
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["data"]["status"] == "inactive"
    public_keys = [item["key"] for item in client.get("/api/public/utilities").json()["data"]]
    assert "loan" not in public_keys
    assert len(public_keys) == 23
    assert client.get("/api/public/utilities/loan").status_code == 404
    assert (
        client.post("/api/public/utilities/loan/calculate", json={"loan_amount": 1}).status_code == 404
    )

    logs = (
        db_session.query(AuditLog)
        .filter(AuditLog.entity_type == "utility_tool", AuditLog.entity_id == "loan")
        .all()
    )
    assert len(logs) == 2
    assert all(log.action == "update" for log in logs)
    assert logs[0].after["formula_version"] == "2026-12-16"
