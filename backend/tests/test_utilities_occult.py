from app.models import AnalyticsEvent, AuditLog
from app.services import occult

from .conftest import auth_headers, make_user


OCCULT_KEYS = [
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


def test_lunar_calendar_known_dates_and_roundtrip():
    assert occult.lunar_from_solar(2025, 1, 29) == {"year": 2025, "month": 1, "day": 1, "leap": False}
    assert occult.lunar_from_solar(2026, 2, 17) == {"year": 2026, "month": 1, "day": 1, "leap": False}
    assert occult.lunar_from_solar(2024, 2, 10) == {"year": 2024, "month": 1, "day": 1, "leap": False}
    assert occult.lunar_from_solar(2023, 2, 20) == {"year": 2023, "month": 2, "day": 1, "leap": False}
    assert occult.lunar_from_solar(2023, 3, 22) == {"year": 2023, "month": 2, "day": 1, "leap": True}
    assert occult.lunar_from_solar(2025, 7, 25) == {"year": 2025, "month": 6, "day": 1, "leap": True}
    assert occult.lunar_from_solar(2026, 12, 15) == {"year": 2026, "month": 11, "day": 7, "leap": False}

    # Lunar -> solar uses the regular month first and ignores leap months.
    assert occult.lunar_to_solar_any(2025, 1, 1) == {"year": 2025, "month": 1, "day": 29, "leap": False}
    assert occult.lunar_to_solar_any(2023, 2, 1) == {"year": 2023, "month": 2, "day": 20, "leap": False}
    assert occult.lunar_to_solar_any(2026, 11, 7) == {"year": 2026, "month": 12, "day": 15, "leap": False}


def test_day_can_chi_matches_legacy_frontend_formula():
    # Legacy dayCanChi uses floor(UTC-midnight days + 2440587.5): 2025-01-29 = Mậu Tuất.
    assert occult.day_can_chi(2025, 1, 29)["label"] == "Mậu Tuất"
    assert occult.day_can_chi(2026, 12, 15)["label"] == "Quý Hợi"


def test_occult_tool_catalog_and_slug_aliases(client):
    listed = client.get("/api/public/utilities")
    assert listed.status_code == 200
    tools = listed.json()["data"]
    assert len(tools) == 24
    by_key = {item["key"]: item for item in tools}
    for key in OCCULT_KEYS:
        assert key in by_key
        assert by_key[key]["formula_version"] == "2026-12-15"
        assert "tham khảo" in by_key[key]["assumptions"]["note"]
        assert by_key[key]["inputs"]
    assert by_key["house-direction"]["slug"] == "huong-nha-theo-tuoi"
    assert by_key["lunar-date"]["slug"] == "lich-am-duong"
    assert by_key["la-so"]["slug"] == "la-so-tu-vi"

    detail = client.get("/api/public/utilities/huong-nha-theo-tuoi")
    assert detail.status_code == 200
    data = detail.json()["data"]
    assert data["key"] == "house-direction"
    assert data["slug"] == "huong-nha-theo-tuoi"
    assert data["hotline"] == "0947 92 43 43"
    assert "UTC+7" not in str(data["assumptions"])
    lunar_detail = client.get("/api/public/utilities/lich-am-duong")
    assert lunar_detail.status_code == 200
    assert "UTC+7" in str(lunar_detail.json()["data"]["assumptions"])


def test_occult_calculators_happy_paths(client):
    house = client.post(
        "/api/public/utilities/huong-nha-theo-tuoi/calculate",
        json={"inputs": {"birth_year": 1990, "gender": "male"}},
    )
    assert house.status_code == 200, house.text
    house_data = house.json()["data"]
    assert house_data["tool_key"] == "house-direction"
    result = house_data["result"]
    assert result["kua"] == 1
    assert result["kua_label"] == "Khảm"
    assert result["group"] == "Đông tứ mệnh"
    assert len(result["directions"]) == 8
    assert len(result["good_directions"]) == 4
    assert result["good_directions"][0] == {
        "direction": "Đông Nam",
        "star": "Sinh Khí",
        "quality": "good",
    }
    assert house_data["inputs"] == {"birth_year": 1990, "gender": "male"}

    menh = client.post("/api/public/utilities/menh-ngu-hanh/calculate", json={"birth_year": 1990})
    assert menh.status_code == 200, menh.text
    menh_result = menh.json()["data"]["result"]
    assert menh_result["can_chi"]["label"] == "Canh Ngọ"
    assert menh_result["nap_am"] == {"name": "Lộ Bàng Thổ", "element": "Thổ"}
    assert menh_result["can_element"] == "Kim"
    assert menh_result["chi_element"] == "Hỏa"

    tuoi = client.post(
        "/api/public/utilities/tuoi-mua-nha/calculate",
        json={"birth_year": 1990, "target_year": 2026},
    )
    assert tuoi.status_code == 200, tuoi.text
    tuoi_result = tuoi.json()["data"]["result"]
    assert tuoi_result["age"] == 37
    assert tuoi_result["kim_lau"] is True
    assert tuoi_result["hoang_oc"] == {"good": True, "label": "Nhất Cát", "remainder": 1}
    assert tuoi_result["tam_tai"] is False

    compass = client.post("/api/public/utilities/compass/calculate", json={"degrees": 45})
    assert compass.status_code == 200, compass.text
    compass_result = compass.json()["data"]["result"]
    assert compass_result["direction"] == "Đông Bắc"
    assert len(compass_result["sectors"]) == 8
    wrap = client.post("/api/public/utilities/compass/calculate", json={"degrees": -45})
    assert wrap.json()["data"]["result"]["degrees"] == 315.0
    assert wrap.json()["data"]["result"]["direction"] == "Tây Bắc"

    lo_ban = client.post("/api/public/utilities/lo-ban/calculate", json={"cm": 82})
    assert lo_ban.status_code == 200, lo_ban.text
    lo_ban_result = lo_ban.json()["data"]["result"]
    assert lo_ban_result["ruler_cm"] == 42.9
    assert lo_ban_result["cung"] == "Bản"
    assert lo_ban_result["good"] is True
    assert lo_ban_result["good_label"] == "Cung tốt"

    placement = client.post(
        "/api/public/utilities/bo-tri-nha/calculate",
        json={"birth_year": 1990, "gender": "male"},
    )
    assert placement.status_code == 200, placement.text
    rows = placement.json()["data"]["result"]["rows"]
    assert [(row["label"], row["direction"]) for row in rows] == [
        ("Cửa chính", "Đông Nam"),
        ("Bếp", "Đông"),
        ("Phòng ngủ", "Nam"),
        ("Bàn làm việc", "Bắc"),
    ]

    lunar = client.post(
        "/api/public/utilities/lunar-date/calculate",
        json={"inputs": {"mode": "solar", "solar_date": "2025-01-29"}},
    )
    assert lunar.status_code == 200, lunar.text
    lunar_result = lunar.json()["data"]["result"]
    assert lunar_result["lunar"] == {"year": 2025, "month": 1, "day": 1, "leap": False}
    assert lunar_result["can_chi"]["label"] == "Mậu Tuất"

    lunar_back = client.post(
        "/api/public/utilities/lunar-date/calculate",
        json={"mode": "lunar", "lunar_year": 2025, "lunar_month": 1, "lunar_day": 1},
    )
    assert lunar_back.status_code == 200, lunar_back.text
    lunar_back_result = lunar_back.json()["data"]["result"]
    assert lunar_back_result["solar"]["iso"] == "2025-01-29"
    assert lunar_back_result["leap_note"] == "Dùng tháng thường (bỏ qua tháng nhuận)."

    leap_day = client.post(
        "/api/public/utilities/lunar-date/calculate",
        json={"mode": "solar", "solar_date": "2023-03-22"},
    )
    assert leap_day.status_code == 200
    assert leap_day.json()["data"]["result"]["lunar"] == {
        "year": 2023,
        "month": 2,
        "day": 1,
        "leap": True,
    }

    good_days = client.post(
        "/api/public/utilities/ngay-tot/calculate",
        json={"date": "2026-12-15", "days": 3},
    )
    assert good_days.status_code == 200, good_days.text
    good_days_result = good_days.json()["data"]["result"]
    assert len(good_days_result["days"]) == 3
    assert good_days_result["selected"]["date"] == "2026-12-15"
    assert good_days_result["selected"]["can_chi"]["label"] == "Quý Hợi"
    assert good_days_result["selected"]["officer"]["officer"] == "Bế"
    assert good_days_result["selected"]["officer"]["tasks"] == "Tránh việc lớn"

    hours = client.post(
        "/api/public/utilities/auspicious-hours/calculate",
        json={"date": "2026-12-15"},
    )
    assert hours.status_code == 200, hours.text
    hours_result = hours.json()["data"]["result"]
    assert hours_result["hour_count"] == 6
    assert [item["star"] for item in hours_result["hours"]] == [
        "Thanh Long",
        "Minh Đường",
        "Kim Quỹ",
        "Thiên Đức",
        "Ngọc Đường",
        "Tư Mệnh",
    ]

    couple = client.post(
        "/api/public/utilities/couple-age/calculate",
        json={"year_a": 1990, "gender_a": "male", "year_b": 1992, "gender_b": "female"},
    )
    assert couple.status_code == 200, couple.text
    couple_result = couple.json()["data"]["result"]
    assert couple_result["person_a"]["nap_am"]["name"] == "Lộ Bàng Thổ"
    assert couple_result["person_b"]["nap_am"]["name"] == "Kiếm Phong Kim"
    assert couple_result["relation"] == {"label": "Thổ sinh Kim", "tone": "good"}

    cung = client.post(
        "/api/public/utilities/cung-menh/calculate",
        json={"birth_year": 1990, "gender": "female"},
    )
    assert cung.status_code == 200, cung.text
    assert cung.json()["data"]["result"]["kua"] == {
        "kua": 8,
        "label": "Cấn",
        "group": "Tây tứ mệnh",
    }

    sao = client.post(
        "/api/public/utilities/sao-han/calculate",
        json={"birth_year": 1990, "target_year": 2026, "gender": "male"},
    )
    assert sao.status_code == 200, sao.text
    assert sao.json()["data"]["result"] == {"age": 37, "star": "La Hầu", "good": False}

    la_so = client.post(
        "/api/public/utilities/la-so/calculate",
        json={"birth_year": 1990, "target_year": 2026, "gender": "female"},
    )
    assert la_so.status_code == 200, la_so.text
    la_so_result = la_so.json()["data"]["result"]
    assert la_so_result["kua"]["label"] == "Cấn"
    assert la_so_result["sao_han"] == {"age": 37, "star": "Kế Đô", "good": False}
    assert la_so_result["can_chi"]["label"] == "Canh Ngọ"


def test_occult_validation_and_privacy_redaction(client, db_session):
    cases = [
        ("house-direction", {}, "Vui lòng nhập năm sinh."),
        ("house-direction", {"birth_year": 1800}, "Năm sinh phải từ 1900 đến 2100."),
        ("house-direction", {"birth_year": 1990, "gender": "khac"}, "Giới tính phải là male hoặc female."),
        ("menh-ngu-hanh", {"birth_year": "abc"}, "Năm sinh phải là số hợp lệ."),
        ("tuoi-mua-nha", {"birth_year": 1990}, "Vui lòng nhập năm dự định mua/xây."),
        (
            "tuoi-mua-nha",
            {"birth_year": 1990, "target_year": 1985},
            "Năm dự định phải lớn hơn hoặc bằng năm sinh.",
        ),
        ("compass", {}, "Vui lòng nhập góc la bàn."),
        ("compass", {"degrees": "abc"}, "Góc la bàn phải là số hợp lệ."),
        ("lo-ban", {"cm": 0}, "Kích thước đo được phải lớn hơn 0."),
        ("lo-ban", {"cm": 82, "ruler_cm": 0}, "Hệ thước Lỗ Ban phải lớn hơn 0."),
        ("lunar-date", {}, "Vui lòng nhập ngày dương lịch (YYYY-MM-DD)."),
        ("lunar-date", {"solar_date": "29/01/2025"}, "Ngày dương lịch không hợp lệ (định dạng YYYY-MM-DD)."),
        ("lunar-date", {"mode": "khac"}, "Chế độ đổi phải là solar hoặc lunar."),
        (
            "lunar-date",
            {"mode": "lunar", "lunar_year": 2025, "lunar_month": 13, "lunar_day": 1},
            "Tháng âm lịch phải từ 1 đến 12.",
        ),
        (
            "lunar-date",
            {"mode": "lunar", "lunar_year": 2025, "lunar_month": 1, "lunar_day": 31},
            "Ngày âm lịch phải từ 1 đến 30.",
        ),
        ("good-days", {"date": "2026-12-15", "days": 0}, "Số ngày phải từ 1 đến 31."),
        ("auspicious-hours", {}, "Vui lòng nhập ngày dương lịch (YYYY-MM-DD)."),
        ("couple-age", {"year_a": 1990}, "Vui lòng nhập năm sinh người thứ hai."),
        ("sao-han", {"birth_year": 1990, "target_year": 1980}, "Năm xem phải lớn hơn hoặc bằng năm sinh."),
    ]
    for key, payload, message in cases:
        res = client.post(f"/api/public/utilities/{key}/calculate", json=payload)
        assert res.status_code == 400, (key, payload, res.text)
        assert res.json()["message"] == message, (key, payload, res.json())

    res = client.post(
        "/api/public/utilities/huong-nha-theo-tuoi/calculate",
        json={"inputs": {"birth_year": 1990, "gender": "male"}, "session_id": "sess-occult"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["data"]["result"]["kua"] == 1

    event = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_type == "utility_use", AnalyticsEvent.session_id == "sess-occult")
        .one()
    )
    assert event.entity_id == "house-direction"
    assert event.page_path == "/tien-ich/huong-nha-theo-tuoi"
    assert event.meta["tool_key"] == "house-direction"
    assert event.meta["formula_version"] == "2026-12-15"
    # Birth data must not be stored in analytics metadata.
    assert event.meta["inputs"] == {"redacted": True}


def test_admin_occult_tool_update_via_slug_alias(client, db_session, admin_headers):
    member = make_user(db_session, email="util-occult-member@example.com", role="member")
    assert (
        client.put(
            "/api/utilities/huong-nha-theo-tuoi",
            headers=auth_headers(member),
            json={"name": "Hack"},
        ).status_code
        == 403
    )

    listed = client.get("/api/utilities", headers=admin_headers)
    assert listed.status_code == 200
    assert len(listed.json()["data"]) == 24

    updated = client.put(
        "/api/utilities/huong-nha-theo-tuoi",
        headers=admin_headers,
        json={
            "formula_version": "2026-12-16",
            "assumptions": {"note": "Bản thử nghiệm tham khảo."},
        },
    )
    assert updated.status_code == 200, updated.text
    data = updated.json()["data"]
    assert data["key"] == "house-direction"
    assert data["slug"] == "huong-nha-theo-tuoi"
    assert data["formula_version"] == "2026-12-16"
    assert data["assumptions"]["note"] == "Bản thử nghiệm tham khảo."
    assert data["assumptions"]["year_range"] == [1900, 2100]

    calc = client.post(
        "/api/public/utilities/house-direction/calculate",
        json={"birth_year": 1990, "gender": "male"},
    )
    assert calc.status_code == 200
    assert calc.json()["data"]["formula_version"] == "2026-12-16"
    assert calc.json()["data"]["notes"] == "Bản thử nghiệm tham khảo."

    logs = (
        db_session.query(AuditLog)
        .filter(AuditLog.entity_type == "utility_tool", AuditLog.entity_id == "house-direction")
        .all()
    )
    assert len(logs) == 1
    assert logs[0].action == "update"
    assert logs[0].after["formula_version"] == "2026-12-16"
