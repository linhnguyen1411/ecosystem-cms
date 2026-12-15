"""Pure deterministic formulas ported from src/features/tools/formulas.ts.

No I/O, no persistence: every helper returns plain dicts so API/UI can show
how a result was derived. Lunar dates use Vietnamese calendar (UTC+7).
"""

from __future__ import annotations

import math
from datetime import date, timedelta

GENDERS = ("male", "female")

CAN = ("Giáp", "Ất", "Bính", "Đinh", "Mậu", "Kỷ", "Canh", "Tân", "Nhâm", "Quý")
CHI = ("Tý", "Sửu", "Dần", "Mão", "Thìn", "Tỵ", "Ngọ", "Mùi", "Thân", "Dậu", "Tuất", "Hợi")
CAN_ELEMENT = ("Mộc", "Mộc", "Hỏa", "Hỏa", "Thổ", "Thổ", "Kim", "Kim", "Thủy", "Thủy")
CHI_ELEMENT = ("Thủy", "Thổ", "Mộc", "Mộc", "Thổ", "Hỏa", "Hỏa", "Thổ", "Kim", "Kim", "Thổ", "Thủy")

NAP_AM_PAIRS = (
    ("Hải Trung Kim", "Kim"),
    ("Lô Trung Hỏa", "Hỏa"),
    ("Đại Lâm Mộc", "Mộc"),
    ("Lộ Bàng Thổ", "Thổ"),
    ("Kiếm Phong Kim", "Kim"),
    ("Sơn Đầu Hỏa", "Hỏa"),
    ("Giản Hạ Thủy", "Thủy"),
    ("Thành Đầu Thổ", "Thổ"),
    ("Bạch Lạp Kim", "Kim"),
    ("Dương Liễu Mộc", "Mộc"),
    ("Tuyền Trung Thủy", "Thủy"),
    ("Ốc Thượng Thổ", "Thổ"),
    ("Tích Lịch Hỏa", "Hỏa"),
    ("Tùng Bách Mộc", "Mộc"),
    ("Trường Lưu Thủy", "Thủy"),
    ("Sa Trung Kim", "Kim"),
    ("Sơn Hạ Hỏa", "Hỏa"),
    ("Bình Địa Mộc", "Mộc"),
    ("Bích Thượng Thổ", "Thổ"),
    ("Kim Bạch Kim", "Kim"),
    ("Phúc Đăng Hỏa", "Hỏa"),
    ("Thiên Hà Thủy", "Thủy"),
    ("Đại Trạch Thổ", "Thổ"),
    ("Thoa Xuyến Kim", "Kim"),
    ("Tang Đố Mộc", "Mộc"),
    ("Đại Khê Thủy", "Thủy"),
    ("Sa Trung Thổ", "Thổ"),
    ("Thiên Thượng Hỏa", "Hỏa"),
    ("Thạch Lựu Mộc", "Mộc"),
    ("Đại Hải Thủy", "Thủy"),
)

KUA_LABELS = {1: "Khảm", 2: "Khôn", 3: "Chấn", 4: "Tốn", 6: "Càn", 7: "Đoài", 8: "Cấn", 9: "Ly"}

BAT_TRACH_TABLE = {
    1: (("Đông Nam", "Sinh Khí"), ("Đông", "Thiên Y"), ("Nam", "Diên Niên"), ("Bắc", "Phục Vị"),
        ("Tây Nam", "Tuyệt Mệnh"), ("Đông Bắc", "Ngũ Quỷ"), ("Tây Bắc", "Lục Sát"), ("Tây", "Họa Hại")),
    2: (("Đông Bắc", "Sinh Khí"), ("Tây", "Thiên Y"), ("Tây Bắc", "Diên Niên"), ("Tây Nam", "Phục Vị"),
        ("Bắc", "Tuyệt Mệnh"), ("Đông", "Ngũ Quỷ"), ("Nam", "Lục Sát"), ("Đông Nam", "Họa Hại")),
    3: (("Nam", "Sinh Khí"), ("Bắc", "Thiên Y"), ("Đông Nam", "Diên Niên"), ("Đông", "Phục Vị"),
        ("Tây", "Tuyệt Mệnh"), ("Tây Bắc", "Ngũ Quỷ"), ("Đông Bắc", "Lục Sát"), ("Tây Nam", "Họa Hại")),
    4: (("Bắc", "Sinh Khí"), ("Nam", "Thiên Y"), ("Đông", "Diên Niên"), ("Đông Nam", "Phục Vị"),
        ("Đông Bắc", "Tuyệt Mệnh"), ("Tây Nam", "Ngũ Quỷ"), ("Tây", "Lục Sát"), ("Tây Bắc", "Họa Hại")),
    6: (("Tây", "Sinh Khí"), ("Đông Bắc", "Thiên Y"), ("Tây Nam", "Diên Niên"), ("Tây Bắc", "Phục Vị"),
        ("Nam", "Tuyệt Mệnh"), ("Đông", "Ngũ Quỷ"), ("Bắc", "Lục Sát"), ("Đông Nam", "Họa Hại")),
    7: (("Tây Bắc", "Sinh Khí"), ("Tây Nam", "Thiên Y"), ("Đông Bắc", "Diên Niên"), ("Tây", "Phục Vị"),
        ("Đông", "Tuyệt Mệnh"), ("Nam", "Ngũ Quỷ"), ("Đông Nam", "Lục Sát"), ("Bắc", "Họa Hại")),
    8: (("Tây Nam", "Sinh Khí"), ("Tây Bắc", "Thiên Y"), ("Tây", "Diên Niên"), ("Đông Bắc", "Phục Vị"),
        ("Đông Nam", "Tuyệt Mệnh"), ("Bắc", "Ngũ Quỷ"), ("Đông", "Lục Sát"), ("Nam", "Họa Hại")),
    9: (("Đông", "Sinh Khí"), ("Đông Nam", "Thiên Y"), ("Bắc", "Diên Niên"), ("Nam", "Phục Vị"),
        ("Tây Bắc", "Tuyệt Mệnh"), ("Tây", "Ngũ Quỷ"), ("Tây Nam", "Lục Sát"), ("Đông Bắc", "Họa Hại")),
}

COMPASS_DIRECTIONS = ("Bắc", "Đông Bắc", "Đông", "Đông Nam", "Nam", "Tây Nam", "Tây", "Tây Bắc")

LO_BAN_RULERS = (
    {"value": 42.9, "label": "42,9 cm — Thông thủy"},
    {"value": 38.8, "label": "38,8 cm — Âm phần"},
    {"value": 52.2, "label": "52,2 cm — Dương trạch"},
)
LO_BAN_CUNG = ("Tài", "Bệnh", "Ly", "Nghĩa", "Quan", "Kiếp", "Hại", "Bản")
LO_BAN_GOOD = frozenset({0, 3, 4, 7})

DAY_OFFICERS = ("Kiến", "Trừ", "Mãn", "Bình", "Định", "Chấp", "Phá", "Nguy", "Thành", "Thâu", "Khai", "Bế")
GOOD_OFFICERS = frozenset({1, 4, 5, 8, 10})

OFFICER_TASKS = {
    "Kiến": "Khởi công, động thổ",
    "Trừ": "Dọn dẹp, chữa bệnh",
    "Mãn": "Cúng lễ, nhập trạch",
    "Bình": "Ký hợp đồng, giao dịch",
    "Định": "Nhập trạch, ký kết",
    "Chấp": "Động thổ, xây dựng",
    "Phá": "Hạn chế việc lớn",
    "Nguy": "Tránh khởi công",
    "Thành": "Nhập trạch, khai trương",
    "Thâu": "Thu tiền, mua bán",
    "Khai": "Ký hợp đồng, xuất hành",
    "Bế": "Tránh việc lớn",
}

HOUR_RANGES = (
    "23:00–00:59", "01:00–02:59", "03:00–04:59", "05:00–06:59",
    "07:00–08:59", "09:00–10:59", "11:00–12:59", "13:00–14:59",
    "15:00–16:59", "17:00–18:59", "19:00–20:59", "21:00–22:59",
)

GENERATES = {"Mộc": "Hỏa", "Hỏa": "Thổ", "Thổ": "Kim", "Kim": "Thủy", "Thủy": "Mộc"}
CONTROLS = {"Mộc": "Thổ", "Thổ": "Thủy", "Thủy": "Hỏa", "Hỏa": "Kim", "Kim": "Mộc"}

TAM_TAI_GROUPS = (
    (2, 3, 4),
    (11, 0, 1),
    (8, 9, 10),
    (5, 6, 7),
)

SAO_NAM = ("La Hầu", "Thổ Tú", "Thủy Diệu", "Thái Bạch", "Thái Dương", "Vân Hớn", "Kế Đô", "Thái Âm", "Mộc Đức")
SAO_NU = ("Kế Đô", "Vân Hớn", "Mộc Đức", "Thái Âm", "Thổ Tú", "La Hầu", "Thái Dương", "Thái Bạch", "Thủy Diệu")
SAO_GOOD = frozenset({"Thái Dương", "Thái Âm", "Mộc Đức", "Thủy Diệu"})

MIN_YEAR = 1900
MAX_YEAR = 2100
LUNAR_TIMEZONE = 7


def can_chi_year(year: int) -> dict:
    can_index = ((year - 4) % 10 + 10) % 10
    chi_index = ((year - 4) % 12 + 12) % 12
    return {
        "year": year,
        "can_index": can_index,
        "chi_index": chi_index,
        "can": CAN[can_index],
        "chi": CHI[chi_index],
        "label": f"{CAN[can_index]} {CHI[chi_index]}",
    }


def nap_am(year: int) -> dict:
    cycle_index = ((year - 4) % 60 + 60) % 60
    name, element = NAP_AM_PAIRS[cycle_index // 2]
    return {"name": name, "element": element}


def reduce_digits(value: int) -> int:
    n = abs(int(value))
    while n >= 10:
        n = sum(int(ch) for ch in str(n))
    return n


def cung_phi(year: int, gender: str) -> dict:
    digit_sum = reduce_digits(year)
    kua = 11 - digit_sum if gender == "male" else 4 + digit_sum
    kua = reduce_digits(kua)
    if kua == 5:
        kua = 2 if gender == "male" else 8
    return {
        "kua": kua,
        "label": KUA_LABELS.get(kua, ""),
        "group": "Đông tứ mệnh" if kua in (1, 3, 4, 9) else "Tây tứ mệnh",
    }


def bat_trach_directions(kua: int) -> list[dict]:
    table = BAT_TRACH_TABLE.get(kua) or BAT_TRACH_TABLE[1]
    return [
        {"direction": direction, "star": star, "quality": "good" if index < 4 else "bad"}
        for index, (direction, star) in enumerate(table)
    ]


def direction_from_degrees(degrees: float) -> dict:
    normalized = ((float(degrees) % 360) + 360) % 360
    index = math.floor(normalized / 45 + 0.5) % 8
    return {"degrees": round(normalized, 4), "direction": COMPASS_DIRECTIONS[index]}


def lo_ban_measurement(cm: float, ruler: float = 42.9) -> dict:
    safe_ruler = float(ruler) if ruler and ruler > 0 else 42.9
    remainder = ((float(cm) % safe_ruler) + safe_ruler) % safe_ruler
    cung_size = safe_ruler / 8
    cung_index = int(math.floor(remainder / cung_size)) % 8
    return {
        "ruler_cm": safe_ruler,
        "cung": LO_BAN_CUNG[cung_index],
        "good": cung_index in LO_BAN_GOOD,
        "cung_index": cung_index,
        "position_in_cung_cm": round(remainder - cung_index * cung_size, 2),
    }


# ------------------------------ Lunar calendar ------------------------------
# Vietnamese lunar calendar (UTC+7), based on the astronomical algorithm by
# Ho Ngoc Duc. Pure math so tests and API stay deterministic across machines.

_TZ = LUNAR_TIMEZONE
_SYNODIC_MONTH = 29.530588853
_LUNAR_EPOCH = 2415021.076998695


def _int(value: float) -> int:
    return int(math.floor(value))


def jd_from_date(day: int, month: int, year: int) -> int:
    a = _int((14 - month) / 12)
    y = year + 4800 - a
    m = month + 12 * a - 3
    return (
        day
        + _int((153 * m + 2) / 5)
        + 365 * y
        + _int(y / 4)
        - _int(y / 100)
        + _int(y / 400)
        - 32045
    )


def jd_to_date(jd: int) -> tuple[int, int, int]:
    a = jd + 32044
    b = _int((4 * a + 3) / 146097)
    c = a - _int(146097 * b / 4)
    d = _int((4 * c + 3) / 1461)
    e = c - _int(1461 * d / 4)
    m = _int((5 * e + 2) / 153)
    day = e - _int((153 * m + 2) / 5) + 1
    month = m + 3 - 12 * _int(m / 10)
    year = 100 * b + d - 4800 + _int(m / 10)
    return day, month, year


def _new_moon(k: int) -> float:
    t = k / 1236.85
    t2 = t * t
    t3 = t2 * t
    dr = math.pi / 180
    jd1 = 2415020.75933 + _SYNODIC_MONTH * k + 0.0001178 * t2 - 0.000000155 * t3
    jd1 += 0.00033 * math.sin((166.56 + 132.87 * t - 0.009173 * t2) * dr)
    m = 359.2242 + 29.10535608 * k - 0.0000333 * t2 - 0.00000347 * t3
    mpr = 306.0253 + 385.81691806 * k + 0.0107306 * t2 + 0.00001236 * t3
    f = 21.2964 + 390.67050646 * k - 0.0016528 * t2 - 0.00000239 * t3
    c1 = (0.1734 - 0.000393 * t) * math.sin(m * dr) + 0.0021 * math.sin(2 * dr * m)
    c1 += -0.4068 * math.sin(mpr * dr) + 0.0161 * math.sin(2 * dr * mpr)
    c1 -= 0.0004 * math.sin(3 * dr * mpr)
    c1 += 0.0104 * math.sin(2 * dr * f) - 0.0051 * math.sin(dr * (m + mpr))
    c1 += -0.0074 * math.sin(dr * (m - mpr)) + 0.0004 * math.sin(dr * (2 * f + m))
    c1 += -0.0004 * math.sin(dr * (2 * f - m)) - 0.0006 * math.sin(dr * (2 * f + mpr))
    c1 += 0.0010 * math.sin(dr * (2 * f - mpr)) + 0.0005 * math.sin(dr * (2 * mpr + m))
    if t < -11:
        delta_t = 0.001 + 0.000839 * t + 0.0002261 * t2 - 0.00000845 * t3 - 0.000000081 * t * t3
    else:
        delta_t = -0.000278 + 0.000265 * t + 0.000262 * t2
    return jd1 + c1 - delta_t


def _sun_longitude(jdn: float) -> float:
    t = (jdn - 2451545.0) / 36525
    t2 = t * t
    dr = math.pi / 180
    m = 357.52910 + 35999.05030 * t - 0.0001559 * t2 - 0.00000048 * t * t2
    l0 = 280.46645 + 36000.76983 * t + 0.0003032 * t2
    dl = (1.914600 - 0.004817 * t - 0.000014 * t2) * math.sin(dr * m)
    dl += (0.019993 - 0.000101 * t) * math.sin(2 * dr * m) + 0.000290 * math.sin(3 * dr * m)
    l = (l0 + dl) * dr
    l -= math.pi * 2 * _int(l / (math.pi * 2))
    return l


def _new_moon_day(k: int) -> int:
    return _int(_new_moon(k) + 0.5 + _TZ / 24)


def _sun_longitude_at_day(day_number: int) -> int:
    angle = _sun_longitude(day_number - 0.5 - _TZ / 24)
    return _int(angle / math.pi * 6)


def _lunar_month_11(year: int) -> int:
    off = jd_from_date(31, 12, year) - 2415021
    k = _int(off / _SYNODIC_MONTH)
    nm = _new_moon_day(k)
    if _sun_longitude_at_day(nm) >= 9:
        nm = _new_moon_day(k - 1)
    return nm


def _leap_month_offset(a11: int) -> int:
    k = _int(0.5 + (a11 - _LUNAR_EPOCH) / _SYNODIC_MONTH)
    last = 0
    i = 1
    arc = _sun_longitude_at_day(_new_moon_day(k + i))
    while i < 14:
        last = arc
        i += 1
        arc = _sun_longitude_at_day(_new_moon_day(k + i))
        if arc == last:
            break
    return i - 1


def lunar_from_solar(year: int, month: int, day: int) -> dict:
    day_number = jd_from_date(day, month, year)
    k = _int((day_number - _LUNAR_EPOCH) / _SYNODIC_MONTH)
    month_start = _new_moon_day(k + 1)
    if month_start > day_number:
        month_start = _new_moon_day(k)
    a11 = _lunar_month_11(year)
    b11 = a11
    if a11 >= month_start:
        lunar_year = year
        a11 = _lunar_month_11(year - 1)
    else:
        lunar_year = year + 1
        b11 = _lunar_month_11(year + 1)
    lunar_day = day_number - month_start + 1
    diff = _int((month_start - a11) / 29)
    lunar_leap = False
    lunar_month = diff + 11
    if b11 - a11 > 365:
        leap_month_diff = _leap_month_offset(a11)
        if diff >= leap_month_diff:
            lunar_month = diff + 10
            if diff == leap_month_diff:
                lunar_leap = True
    if lunar_month > 12:
        lunar_month -= 12
    if lunar_month >= 11 and diff < 4:
        lunar_year -= 1
    return {"year": lunar_year, "month": lunar_month, "day": lunar_day, "leap": lunar_leap}


def solar_from_lunar(lunar_year: int, month: int, day: int, leap: bool = False) -> tuple[int, int, int] | None:
    if month < 11:
        a11 = _lunar_month_11(lunar_year - 1)
        b11 = _lunar_month_11(lunar_year)
    else:
        a11 = _lunar_month_11(lunar_year)
        b11 = _lunar_month_11(lunar_year + 1)
    k = _int(0.5 + (a11 - _LUNAR_EPOCH) / _SYNODIC_MONTH)
    off = month - 11
    if off < 0:
        off += 12
    if b11 - a11 > 365:
        leap_off = _leap_month_offset(a11)
        leap_month = leap_off - 2
        if leap_month < 0:
            leap_month += 12
        if leap and month != leap_month:
            return None
        if leap or off >= leap_off:
            off += 1
    month_start = _new_moon_day(k + off)
    d, m, y = jd_to_date(month_start + day - 1)
    candidate = date(y, m, d)
    if candidate.year < MIN_YEAR or candidate.year > MAX_YEAR:
        return None
    return d, m, y


def lunar_to_solar_any(year: int, month: int, day: int) -> dict | None:
    """Regular month first, then leap month if the regular candidate is invalid."""
    regular = solar_from_lunar(year, month, day, leap=False)
    if regular:
        d, m, y = regular
        check = lunar_from_solar(y, m, d)
        if check["year"] == year and check["month"] == month and check["day"] == day and not check["leap"]:
            return {"year": y, "month": m, "day": d, "leap": False}
    leap = solar_from_lunar(year, month, day, leap=True)
    if leap:
        d, m, y = leap
        check = lunar_from_solar(y, m, d)
        if check["year"] == year and check["month"] == month and check["day"] == day and check["leap"]:
            return {"year": y, "month": m, "day": d, "leap": True}
    return None


# ----------------------------- Days and hours -------------------------------


def day_can_chi(year: int, month: int, day: int) -> dict:
    # Legacy JS dayCanChi uses floor(UTC-midnight days + 2440587.5), one less than noon JDN.
    jdn = jd_from_date(day, month, year) - 1
    can_index = ((jdn + 10) % 10 + 10) % 10
    chi_index = ((jdn + 2) % 12 + 12) % 12
    return {
        "can_index": can_index,
        "chi_index": chi_index,
        "can": CAN[can_index],
        "chi": CHI[chi_index],
        "label": f"{CAN[can_index]} {CHI[chi_index]}",
    }


def day_officer(day_chi_index: int, lunar_month: int) -> dict:
    month_branch = (lunar_month + 1) % 12
    index = ((day_chi_index - month_branch) % 12 + 12) % 12
    officer = DAY_OFFICERS[index]
    return {
        "officer": officer,
        "index": index,
        "good": index in GOOD_OFFICERS,
        "tasks": OFFICER_TASKS[officer],
    }


def auspicious_hours(day_chi_index: int) -> list[dict]:
    start = (8 + 2 * (day_chi_index // 2)) % 12
    stars = ("Thanh Long", "Minh Đường", "Kim Quỹ", "Thiên Đức", "Ngọc Đường", "Tư Mệnh")
    hours = []
    for index, offset in enumerate((0, 1, 4, 5, 7, 10)):
        branch_index = (start + offset) % 12
        hours.append(
            {
                "branch": CHI[branch_index],
                "range": HOUR_RANGES[branch_index],
                "star": stars[index],
            }
        )
    return hours


def kim_lau(age: int) -> bool:
    return age % 9 in (1, 3, 6, 8)


def hoang_oc(age: int) -> dict:
    remainder = age % 6
    labels = ("Lục Hoang Ốc", "Nhất Cát", "Nhì Nghi", "Tam Địa Sát", "Tứ Tấn Tài", "Ngũ Thọ Tử")
    return {"good": remainder in (1, 2, 4), "label": labels[remainder], "remainder": remainder}


def tam_tai(birth_chi_index: int, target_year: int) -> bool:
    group_index = birth_chi_index % 4
    target_chi = can_chi_year(target_year)["chi_index"]
    return target_chi in TAM_TAI_GROUPS[group_index]


def sao_han(birth_year: int, target_year: int, gender: str) -> dict:
    age = target_year - birth_year + 1
    index = ((age - 1) % 9 + 9) % 9
    stars = SAO_NAM if gender == "male" else SAO_NU
    star = stars[index]
    return {"age": age, "star": star, "good": star in SAO_GOOD}


def element_relation(a: str, b: str) -> dict:
    if a == b:
        return {"label": f"Cùng hành {a}", "tone": "neutral"}
    if GENERATES.get(a) == b:
        return {"label": f"{a} sinh {b}", "tone": "good"}
    if GENERATES.get(b) == a:
        return {"label": f"{b} sinh {a}", "tone": "good"}
    if CONTROLS.get(a) == b:
        return {"label": f"{a} khắc {b}", "tone": "bad"}
    if CONTROLS.get(b) == a:
        return {"label": f"{b} khắc {a}", "tone": "bad"}
    return {"label": "Trung tính", "tone": "neutral"}


def date_range(start: date, days: int) -> list[date]:
    return [start + timedelta(days=offset) for offset in range(days)]
