import math
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from ..models import Property, UtilityTool, utcnow
from ..responses import raise_error
from . import occult
from .common import iso_or_none
from .properties import is_public_property, public_property_dto

DEFAULT_UPDATED_AT = datetime(2026, 12, 15, 0, 0, 0)
UNIVERSAL_NOTE = (
    "Kết quả chỉ mang tính tham khảo, dựa trên các giả định hiển thị kèm theo; "
    "không thay thế tư vấn tài chính, pháp lý hoặc thuế chính thức."
)
OCCULT_NOTE = (
    "Nội dung phong thủy và tử vi mang tính tham khảo, giải trí. "
    "Không cam kết tài lộc, sức khỏe hay kết quả giao dịch. "
    "Dữ liệu năm sinh/ngày sinh chỉ dùng để tính kết quả và không lưu vào analytics."
)
YEAR_RANGE = [occult.MIN_YEAR, occult.MAX_YEAR]

DEFAULT_UTILITY_TOOLS: dict[str, dict] = {
    "loan": {
        "name": "Tính vay trả góp mua nhà",
        "description": "Ước tính khoản trả hàng tháng theo dư nợ giảm dần.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "interest_method": "Dư nợ giảm dần (annuity)",
            "default_annual_interest_rate": 8.5,
            "default_term_months": 240,
            "note": UNIVERSAL_NOTE,
        },
    },
    "loan-schedule": {
        "name": "Lịch trả nợ vay mua nhà",
        "description": "Lập bảng gốc, lãi và dư nợ còn lại từng tháng theo dư nợ giảm dần.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "interest_method": "Dư nợ giảm dần (gốc đều)",
            "default_annual_interest_rate": 8.5,
            "default_term_months": 240,
            "max_schedule_months": 24,
            "note": UNIVERSAL_NOTE,
        },
    },
    "transfer-tax": {
        "name": "Ước tính thuế phí sang tên",
        "description": "Ước tính lệ phí trước bạ, thuế thu nhập cá nhân và phí liên quan khi chuyển nhượng.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "transfer_registration_fee_rate": 0.005,
            "personal_income_tax_rate": 0.02,
            "notary_fee_rate": 0.001,
            "land_registration_fee_vnd": 500000,
            "declared_value_basis": "Giá trị hợp đồng/chuyển nhượng nhập vào",
            "note": UNIVERSAL_NOTE,
        },
    },
    "price-per-m2": {
        "name": "Tính giá mỗi m²",
        "description": "Quy đổi giá bán và diện tích ra đơn giá mỗi m².",
        "formula_version": "2026-12-15",
        "assumptions": {
            "price_unit": "tỷ",
            "area_unit": "m²",
            "note": UNIVERSAL_NOTE,
        },
    },
    "rental-yield": {
        "name": "Tính lợi suất cho thuê",
        "description": "Ước tính lợi suất gộp, lợi suất ròng và thời gian hoàn vốn.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "vacancy_rate": 0.05,
            "operating_expense_rate": 0.05,
            "monthly_rent_unit": "triệu",
            "property_price_unit": "tỷ",
            "note": UNIVERSAL_NOTE,
        },
    },
    "construction-cost": {
        "name": "Ước tính chi phí xây dựng",
        "description": "Ước tính chi phí xây thô và hoàn thiện theo diện tích sàn và gói xây dựng.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "rates_vnd_per_m2": {
                "basic": 5000000,
                "standard": 7000000,
                "premium": 10000000,
            },
            "package_labels": {
                "basic": "Cơ bản",
                "standard": "Tiêu chuẩn",
                "premium": "Cao cấp",
            },
            "note": UNIVERSAL_NOTE,
        },
    },
    "affordability": {
        "name": "Tính khả năng vay mua nhà",
        "description": "Ước tính khoản vay tối đa theo thu nhập, nợ hiện có, vốn tự có, lãi suất và thời hạn.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "default_dti_ratio": 0.5,
            "default_annual_interest_rate": 8.5,
            "default_term_months": 240,
            "monthly_income_unit": "triệu",
            "savings_unit": "tỷ",
            "note": UNIVERSAL_NOTE,
        },
    },
    "commission": {
        "name": "Tính hoa hồng và chi phí đăng tin",
        "description": "Tính hoa hồng môi giới theo giá bán, thưởng nóng và trừ chi phí đăng tin, quảng cáo.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "default_commission_rate": 1.5,
            "sale_price_unit": "tỷ",
            "bonus_unit": "triệu",
            "cost_unit": "triệu",
            "note": UNIVERSAL_NOTE,
        },
    },
    "ad-copy": {
        "name": "Tạo tiêu đề và caption tin đăng",
        "description": "Tạo tiêu đề và caption gợi ý từ loại hình, khu vực, diện tích, giá và điểm nổi bật.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "client_side_primary": True,
            "note": UNIVERSAL_NOTE,
        },
    },
    "compare-assets": {
        "name": "So sánh tài sản",
        "description": "So sánh 2–4 tài sản theo giá, diện tích, giá/m² và lợi suất cho thuê dự kiến.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "min_assets": 2,
            "max_assets": 4,
            "price_unit": "tỷ",
            "monthly_rent_unit": "triệu",
            "note": UNIVERSAL_NOTE,
        },
    },
    "legal-checklist": {
        "name": "Checklist pháp lý trước khi đăng bán",
        "description": "Danh sách kiểm tra sổ hồng, quy hoạch, thế chấp, chủ sở hữu, hiện trạng và đặt cọc.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "items": [
                "Xác minh chủ sở hữu và giấy tờ tùy thân",
                "Kiểm tra sổ hồng/sổ đỏ và tình trạng thế chấp",
                "Tra quy hoạch, lộ giới và tranh chấp",
                "Kiểm tra hiện trạng thực tế và ranh đất",
                "Rà soát hợp đồng đặt cọc và điều kiện sang tên",
            ],
            "note": UNIVERSAL_NOTE,
        },
    },
    "house-direction": {
        "name": "Hướng nhà theo tuổi (Bát trạch)",
        "description": "Tính cung mệnh và 8 hướng Bát trạch theo năm sinh, giới tính.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "year_range": YEAR_RANGE,
            "genders": ["male", "female"],
            "east_group_kua": [1, 3, 4, 9],
            "note": OCCULT_NOTE,
        },
    },
    "menh-ngu-hanh": {
        "name": "Mệnh ngũ hành theo năm sinh",
        "description": "Tra can chi và mệnh nạp âm theo năm sinh (Kim, Mộc, Thủy, Hỏa, Thổ).",
        "formula_version": "2026-12-15",
        "assumptions": {
            "year_range": YEAR_RANGE,
            "note": OCCULT_NOTE,
        },
    },
    "tuoi-mua-nha": {
        "name": "Xem tuổi mua nhà, xây nhà",
        "description": "Kiểm tra Kim Lâu, Hoang Ốc, Tam Tai theo năm sinh và năm dự định.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "year_range": YEAR_RANGE,
            "age_formula": "Năm dự định - năm sinh + 1",
            "kim_lau_remainders": [1, 3, 6, 8],
            "hoang_oc_good": ["Nhất Cát", "Nhì Nghi", "Tứ Tấn Tài"],
            "note": OCCULT_NOTE,
        },
    },
    "compass": {
        "name": "La bàn hướng nhà",
        "description": "Đổi góc la bàn (0–360°) sang 8 hướng Bắc, Đông Bắc, Đông, …",
        "formula_version": "2026-12-15",
        "assumptions": {
            "sector_degrees": 45,
            "note": OCCULT_NOTE,
        },
    },
    "lo-ban": {
        "name": "Thước Lỗ Ban",
        "description": "Tra cung Tài, Bệnh, Ly, Nghĩa, Quan, Kiếp, Hại, Bản theo hệ thước Lỗ Ban.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "rulers_cm": [42.9, 38.8, 52.2],
            "ruler_labels": [item["label"] for item in occult.LO_BAN_RULERS],
            "default_ruler_cm": 42.9,
            "good_cungs": ["Tài", "Nghĩa", "Quan", "Bản"],
            "note": OCCULT_NOTE,
        },
    },
    "bo-tri-nha": {
        "name": "Bố trí cửa, bếp, phòng ngủ (tham khảo)",
        "description": "Gợi ý vị trí cửa chính, bếp, phòng ngủ, bàn làm việc theo cung mệnh Bát trạch.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "year_range": YEAR_RANGE,
            "placement_stars": {
                "Cửa chính": "Sinh Khí",
                "Bếp": "Thiên Y",
                "Phòng ngủ": "Diên Niên",
                "Bàn làm việc": "Phục Vị",
            },
            "note": OCCULT_NOTE,
        },
    },
    "lunar-date": {
        "name": "Lịch âm dương",
        "description": "Đổi ngày dương sang âm và ngày âm sang dương, kèm can chi ngày.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "timezone": "Asia/Ho_Chi_Minh (UTC+7)",
            "year_range": YEAR_RANGE,
            "leap_month_policy": "Âm → dương dùng tháng thường; ngày trong tháng nhuận cần đối chiếu lịch chính thức.",
            "note": OCCULT_NOTE,
        },
    },
    "good-days": {
        "name": "Ngày tốt động thổ, nhập trạch, ký hợp đồng",
        "description": "Tra can chi, trực ngày và gợi ý nhóm việc phù hợp theo ngày dương lịch.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "timezone": "Asia/Ho_Chi_Minh (UTC+7)",
            "default_days": 7,
            "max_days": 31,
            "good_officers": ["Trừ", "Định", "Chấp", "Thành", "Khai"],
            "note": OCCULT_NOTE,
        },
    },
    "auspicious-hours": {
        "name": "Giờ hoàng đạo theo ngày",
        "description": "Tra 6 khung giờ hoàng đạo theo can chi ngày.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "good_god_offsets": [0, 1, 4, 5, 7, 10],
            "stars": ["Thanh Long", "Minh Đường", "Kim Quỹ", "Thiên Đức", "Ngọc Đường", "Tư Mệnh"],
            "note": OCCULT_NOTE,
        },
    },
    "couple-age": {
        "name": "Xem tuổi vợ chồng",
        "description": "So sánh can chi, nạp âm và cung mệnh của hai người theo năm sinh.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "year_range": YEAR_RANGE,
            "relation_basis": "Ngũ hành nạp âm: tương sinh thuận, tương khắc cần cân bằng, chỉ tham khảo văn hóa.",
            "note": OCCULT_NOTE,
        },
    },
    "cung-menh": {
        "name": "Tra cung mệnh, can chi",
        "description": "Tra can chi, nạp âm và cung mệnh Bát trạch theo năm sinh và giới tính.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "year_range": YEAR_RANGE,
            "note": OCCULT_NOTE,
        },
    },
    "sao-han": {
        "name": "Sao hạn theo năm",
        "description": "Tra sao hạn theo tuổi mụ, năm xem và giới tính.",
        "formula_version": "2026-12-15",
        "assumptions": {
            "year_range": YEAR_RANGE,
            "stars_male": list(occult.SAO_NAM),
            "stars_female": list(occult.SAO_NU),
            "good_stars": ["Thái Dương", "Thái Âm", "Mộc Đức", "Thủy Diệu"],
            "note": OCCULT_NOTE,
        },
    },
    "la-so": {
        "name": "Lá số tử vi cơ bản",
        "description": "Tổng hợp can chi, nạp âm, cung mệnh và sao hạn theo năm (bản cơ bản).",
        "formula_version": "2026-12-15",
        "assumptions": {
            "year_range": YEAR_RANGE,
            "scope": "Chỉ tổng hợp thông tin năm sinh, không phải lá số 12 cung đầy đủ.",
            "note": OCCULT_NOTE,
        },
    },
}

TOOL_SLUGS = {
    "loan": "tinh-lai-vay",
    "loan-schedule": "lich-tra-no",
    "transfer-tax": "thue-phi-sang-ten",
    "price-per-m2": "gia-m2",
    "rental-yield": "loi-suat-cho-thue",
    "construction-cost": "chi-phi-xay-nha",
    "affordability": "kha-nang-vay",
    "commission": "hoa-hong-sale",
    "ad-copy": "tao-tieu-de-tin",
    "compare-assets": "bang-so-sanh",
    "legal-checklist": "checklist-phap-ly",
    "house-direction": "huong-nha-theo-tuoi",
    "menh-ngu-hanh": "menh-ngu-hanh",
    "tuoi-mua-nha": "tuoi-mua-nha",
    "compass": "la-ban-huong-nha",
    "lo-ban": "thuoc-lo-ban",
    "bo-tri-nha": "bo-tri-nha",
    "lunar-date": "lich-am-duong",
    "good-days": "ngay-tot",
    "auspicious-hours": "gio-hoang-dao",
    "couple-age": "xem-tuoi-vo-chong",
    "cung-menh": "cung-menh",
    "sao-han": "sao-han",
    "la-so": "la-so-tu-vi",
}
TOOL_KEY_ALIASES = {slug: key for key, slug in TOOL_SLUGS.items()}
TOOL_KEY_ALIASES.update({key: key for key in DEFAULT_UTILITY_TOOLS})
NON_OCCULT_TOOL_KEYS = frozenset(
    {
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
    }
)
OCCULT_TOOL_KEYS = frozenset(
    key for key in DEFAULT_UTILITY_TOOLS if key not in NON_OCCULT_TOOL_KEYS
)


def resolve_tool_key(key: str) -> str:
    return TOOL_KEY_ALIASES.get(str(key or "").strip(), str(key or "").strip())


def _default_row(key: str) -> UtilityTool:
    spec = DEFAULT_UTILITY_TOOLS[key]
    return UtilityTool(
        key=key,
        name=spec["name"],
        description=spec["description"],
        formula_version=spec["formula_version"],
        assumptions=dict(spec["assumptions"]),
        status="active",
        updated_at=DEFAULT_UPDATED_AT,
    )


def get_utility_row(db: Session, key: str) -> UtilityTool | None:
    key = resolve_tool_key(key)
    if key not in DEFAULT_UTILITY_TOOLS:
        return None
    row = db.query(UtilityTool).filter(UtilityTool.key == key).first()
    return row or _default_row(key)


def list_utility_rows(db: Session, *, include_inactive: bool = False) -> list[UtilityTool]:
    rows = {row.key: row for row in db.query(UtilityTool).all()}
    result = []
    for key in DEFAULT_UTILITY_TOOLS:
        row = rows.get(key) or _default_row(key)
        if include_inactive or row.status == "active":
            result.append(row)
    return result


def serialize_utility(row: UtilityTool) -> dict:
    return {
        "key": row.key,
        "slug": TOOL_SLUGS.get(row.key, row.key),
        "name": row.name,
        "description": row.description,
        "formula_version": row.formula_version,
        "assumptions": row.assumptions or {},
        "status": row.status,
        "updated_at": iso_or_none(row.updated_at),
        "inputs": _tool_inputs(row.key),
    }


def _tool_inputs(key: str) -> list[dict]:
    if key == "loan":
        return [
            {"name": "loan_amount", "label": "Số tiền vay (tỷ)", "type": "number", "required": True},
            {"name": "annual_interest_rate", "label": "Lãi suất năm (%)", "type": "number", "required": False},
            {"name": "term_months", "label": "Thời hạn vay (tháng)", "type": "integer", "required": False},
        ]
    if key == "loan-schedule":
        return [
            {"name": "loan_amount", "label": "Số tiền vay (tỷ)", "type": "number", "required": True},
            {"name": "annual_interest_rate", "label": "Lãi suất năm (%)", "type": "number", "required": False},
            {"name": "term_months", "label": "Thời hạn vay (tháng)", "type": "integer", "required": False},
        ]
    if key == "affordability":
        return [
            {"name": "monthly_income", "label": "Thu nhập hàng tháng (triệu)", "type": "number", "required": True},
            {"name": "monthly_debt", "label": "Trả nợ hiện có mỗi tháng (triệu)", "type": "number", "required": False},
            {"name": "savings", "label": "Vốn tự có (tỷ)", "type": "number", "required": False},
            {"name": "annual_interest_rate", "label": "Lãi suất năm (%)", "type": "number", "required": False},
            {"name": "term_months", "label": "Thời hạn vay (tháng)", "type": "integer", "required": False},
            {"name": "dti", "label": "Tỷ lệ DTI (0–1)", "type": "number", "required": False},
        ]
    if key == "commission":
        return [
            {"name": "sale_price", "label": "Giá bán (tỷ)", "type": "number", "required": True},
            {"name": "commission_rate", "label": "Tỷ lệ hoa hồng (%)", "type": "number", "required": False},
            {"name": "bonus", "label": "Thưởng nóng (triệu)", "type": "number", "required": False},
            {"name": "ad_cost", "label": "Chi phí đăng tin, quảng cáo (triệu)", "type": "number", "required": False},
            {"name": "other_cost", "label": "Chi phí khác (triệu)", "type": "number", "required": False},
        ]
    if key == "ad-copy":
        return [
            {"name": "property_type", "label": "Loại hình (Nhà phố, Đất nền, Căn hộ…)", "type": "string", "required": False},
            {"name": "area_name", "label": "Khu vực/đường", "type": "string", "required": False},
            {"name": "area_m2", "label": "Diện tích (m²)", "type": "number", "required": False},
            {"name": "price", "label": "Giá (tỷ)", "type": "number", "required": False},
            {"name": "highlight", "label": "Điểm nổi bật", "type": "string", "required": False},
        ]
    if key == "compare-assets":
        return [
            {"name": "assets", "label": "Danh sách tài sản (tên, giá tỷ, diện tích m², tiền thuê triệu)", "type": "array", "required": True},
        ]
    if key == "legal-checklist":
        return [
            {"name": "checked", "label": "Danh sách mục đã kiểm tra", "type": "array", "required": False},
        ]
    if key == "transfer-tax":
        return [
            {"name": "price", "label": "Giá chuyển nhượng (tỷ)", "type": "number", "required": True},
        ]
    if key == "price-per-m2":
        return [
            {"name": "price", "label": "Giá bán (tỷ)", "type": "number", "required": True},
            {"name": "area_m2", "label": "Diện tích (m²)", "type": "number", "required": True},
        ]
    if key == "rental-yield":
        return [
            {"name": "price", "label": "Giá mua (tỷ)", "type": "number", "required": True},
            {"name": "monthly_rent", "label": "Tiền thuê mỗi tháng (triệu)", "type": "number", "required": True},
        ]
    if key == "construction-cost":
        return [
            {"name": "area_m2", "label": "Diện tích một sàn (m²)", "type": "number", "required": True},
            {"name": "floors", "label": "Số tầng", "type": "integer", "required": False},
            {"name": "package", "label": "Gói xây dựng (basic/standard/premium)", "type": "string", "required": False},
        ]
    if key in ("house-direction", "bo-tri-nha", "cung-menh"):
        return [
            {"name": "birth_year", "label": "Năm sinh (âm lịch)", "type": "integer", "required": True},
            {"name": "gender", "label": "Giới tính (male/female)", "type": "string", "required": False},
        ]
    if key == "menh-ngu-hanh":
        return [
            {"name": "birth_year", "label": "Năm sinh (âm lịch)", "type": "integer", "required": True},
        ]
    if key == "tuoi-mua-nha":
        return [
            {"name": "birth_year", "label": "Năm sinh (âm lịch)", "type": "integer", "required": True},
            {"name": "target_year", "label": "Năm dự định mua/xây", "type": "integer", "required": True},
        ]
    if key == "compass":
        return [
            {"name": "degrees", "label": "Góc la bàn (độ)", "type": "number", "required": True},
        ]
    if key == "lo-ban":
        return [
            {"name": "cm", "label": "Kích thước đo được (cm)", "type": "number", "required": True},
            {"name": "ruler_cm", "label": "Hệ thước Lỗ Ban (42.9/38.8/52.2 cm)", "type": "number", "required": False},
        ]
    if key == "lunar-date":
        return [
            {"name": "mode", "label": "Chế độ đổi (solar/lunar)", "type": "string", "required": False},
            {"name": "solar_date", "label": "Ngày dương lịch (YYYY-MM-DD)", "type": "string", "required": False},
            {"name": "lunar_year", "label": "Năm âm lịch", "type": "integer", "required": False},
            {"name": "lunar_month", "label": "Tháng âm lịch", "type": "integer", "required": False},
            {"name": "lunar_day", "label": "Ngày âm lịch", "type": "integer", "required": False},
        ]
    if key in ("good-days", "auspicious-hours"):
        inputs = [
            {"name": "date", "label": "Ngày dương lịch (YYYY-MM-DD)", "type": "string", "required": key == "auspicious-hours"},
        ]
        if key == "good-days":
            inputs.append({"name": "days", "label": "Số ngày xem (1–31)", "type": "integer", "required": False})
        return inputs
    if key == "couple-age":
        return [
            {"name": "year_a", "label": "Năm sinh người thứ nhất", "type": "integer", "required": True},
            {"name": "gender_a", "label": "Giới tính người thứ nhất (male/female)", "type": "string", "required": False},
            {"name": "year_b", "label": "Năm sinh người thứ hai", "type": "integer", "required": True},
            {"name": "gender_b", "label": "Giới tính người thứ hai (male/female)", "type": "string", "required": False},
        ]
    if key in ("sao-han", "la-so"):
        return [
            {"name": "birth_year", "label": "Năm sinh (âm lịch)", "type": "integer", "required": True},
            {"name": "target_year", "label": "Năm xem", "type": "integer", "required": True},
            {"name": "gender", "label": "Giới tính (male/female)", "type": "string", "required": False},
        ]
    return []


def _number(inputs: dict, key: str, label: str, *, required: bool = True, default: float | None = None) -> float | None:
    raw = inputs.get(key)
    if raw in (None, ""):
        if required and default is None:
            raise_error(400, f"Vui lòng nhập {label.lower()}.")
        return default
    try:
        value = float(str(raw).replace(",", "."))
    except (TypeError, ValueError):
        raise_error(400, f"{label} phải là số hợp lệ.")
    if value <= 0:
        raise_error(400, f"{label} phải lớn hơn 0.")
    return value


def _merge_assumptions(row: UtilityTool, key: str) -> dict:
    merged = dict(DEFAULT_UTILITY_TOOLS[key]["assumptions"])
    if isinstance(row.assumptions, dict):
        merged.update(row.assumptions)
    return merged


def _infer_matching_properties(
    db: Session,
    inputs: dict,
    *,
    budget_max_hint: float | None = None,
    limit: int = 6,
) -> list[dict]:
    area_text = str(
        inputs.get("preferred_area")
        or inputs.get("area_name")
        or inputs.get("city")
        or ""
    ).strip().lower()
    prop_type = str(inputs.get("property_type") or "").strip().lower()
    budget_max = budget_max_hint
    for key in ("budget_max", "price", "property_price"):
        if budget_max is None and inputs.get(key) not in (None, ""):
            try:
                budget_max = float(str(inputs.get(key)).replace(",", "."))
            except ValueError:
                budget_max = None
    candidates: list[tuple[int, Property]] = []
    for prop in db.query(Property).all():
        if not is_public_property(prop):
            continue
        score = 0
        if budget_max and budget_max > 0:
            price = float(prop.price or 0)
            if price > budget_max * 1.1:
                continue
            if price <= budget_max:
                score += 30
        if area_text:
            haystack = " ".join(
                str(value or "").lower()
                for value in (prop.area_name, prop.district, prop.ward, prop.location, prop.market_zone)
            )
            if area_text in haystack:
                score += 30
        if prop_type:
            if prop_type in str(prop.property_type or "").lower() or str(prop.property_type or "").lower() in prop_type:
                score += 20
        if not area_text and not prop_type and not budget_max:
            score = 1
        if score > 0:
            candidates.append((score, prop))
    candidates.sort(key=lambda item: (-item[0], float(item[1].price or 0), item[1].id))
    return [public_property_dto(db, prop) for _score, prop in candidates[:limit]]


def _calculate_loan(inputs: dict, assumptions: dict) -> dict:
    loan_amount = _number(inputs, "loan_amount", "Số tiền vay")
    rate = _number(
        inputs,
        "annual_interest_rate",
        "Lãi suất năm",
        required=False,
        default=float(assumptions.get("default_annual_interest_rate", 8.5)),
    )
    term_raw = inputs.get("term_months")
    if term_raw in (None, ""):
        term_months = int(assumptions.get("default_term_months", 240))
    else:
        try:
            term_months = int(float(str(term_raw)))
        except (TypeError, ValueError):
            raise_error(400, "Thời hạn vay phải là số tháng hợp lệ.")
        if term_months < 1 or term_months > 600:
            raise_error(400, "Thời hạn vay phải từ 1 đến 600 tháng.")
    if rate is None or rate < 0:
        raise_error(400, "Lãi suất năm phải là số không âm.")
    principal_vnd = loan_amount * 1_000_000_000
    monthly_rate = rate / 100.0 / 12.0
    if monthly_rate == 0:
        monthly_payment = principal_vnd / term_months
    else:
        factor = (1 + monthly_rate) ** term_months
        monthly_payment = principal_vnd * monthly_rate * factor / (factor - 1)
    total_payment = monthly_payment * term_months
    total_interest = total_payment - principal_vnd
    return {
        "inputs": {
            "loan_amount": loan_amount,
            "annual_interest_rate": rate,
            "term_months": term_months,
        },
        "result": {
            "principal_vnd": round(principal_vnd),
            "monthly_payment_vnd": round(monthly_payment),
            "monthly_payment_million": round(monthly_payment / 1_000_000, 2),
            "total_payment_vnd": round(total_payment),
            "total_interest_vnd": round(total_interest),
            "total_interest_million": round(total_interest / 1_000_000, 2),
        },
    }


def _calculate_transfer_tax(inputs: dict, assumptions: dict) -> dict:
    price = _number(inputs, "price", "Giá chuyển nhượng")
    value_vnd = price * 1_000_000_000
    registration_fee = round(value_vnd * float(assumptions.get("transfer_registration_fee_rate", 0.005)))
    income_tax = round(value_vnd * float(assumptions.get("personal_income_tax_rate", 0.02)))
    notary_fee = round(value_vnd * float(assumptions.get("notary_fee_rate", 0.001)))
    land_fee = round(float(assumptions.get("land_registration_fee_vnd", 500000)))
    total = registration_fee + income_tax + notary_fee + land_fee
    return {
        "inputs": {"price": price},
        "result": {
            "transfer_value_vnd": round(value_vnd),
            "transfer_registration_fee_vnd": registration_fee,
            "personal_income_tax_vnd": income_tax,
            "notary_fee_vnd": notary_fee,
            "land_registration_fee_vnd": land_fee,
            "total_fees_vnd": total,
            "total_fees_million": round(total / 1_000_000, 2),
        },
    }


def _calculate_price_per_m2(inputs: dict, assumptions: dict) -> dict:
    price = _number(inputs, "price", "Giá bán")
    area = _number(inputs, "area_m2", "Diện tích")
    price_vnd = price * 1_000_000_000
    price_per_m2_vnd = price_vnd / area
    return {
        "inputs": {"price": price, "area_m2": area},
        "result": {
            "price_vnd": round(price_vnd),
            "price_per_m2_vnd": round(price_per_m2_vnd),
            "price_per_m2_million": round(price_per_m2_vnd / 1_000_000, 2),
        },
    }


def _calculate_rental_yield(inputs: dict, assumptions: dict) -> dict:
    price = _number(inputs, "price", "Giá mua")
    monthly_rent = _number(inputs, "monthly_rent", "Tiền thuê mỗi tháng")
    price_million = price * 1000.0
    gross_annual = monthly_rent * 12.0
    vacancy_rate = float(assumptions.get("vacancy_rate", 0.05))
    expense_rate = float(assumptions.get("operating_expense_rate", 0.05))
    annual_cost = gross_annual * (vacancy_rate + expense_rate)
    net_annual = max(0.0, gross_annual - annual_cost)
    gross_yield = gross_annual / price_million * 100.0 if price_million > 0 else 0.0
    net_yield = net_annual / price_million * 100.0 if price_million > 0 else 0.0
    payback_years = (price_million / net_annual) if net_annual > 0 else None
    return {
        "inputs": {"price": price, "monthly_rent": monthly_rent},
        "result": {
            "gross_annual_rent_million": round(gross_annual, 2),
            "annual_cost_million": round(annual_cost, 2),
            "net_annual_rent_million": round(net_annual, 2),
            "gross_yield_percent": round(gross_yield, 2),
            "net_yield_percent": round(net_yield, 2),
            "payback_years": round(payback_years, 2) if payback_years is not None else None,
        },
    }


def _calculate_construction_cost(inputs: dict, assumptions: dict) -> dict:
    area = _number(inputs, "area_m2", "Diện tích một sàn")
    floors_raw = inputs.get("floors")
    if floors_raw in (None, ""):
        floors = 1
    else:
        try:
            floors = int(float(str(floors_raw)))
        except (TypeError, ValueError):
            raise_error(400, "Số tầng phải là số nguyên hợp lệ.")
        if floors < 1 or floors > 100:
            raise_error(400, "Số tầng phải từ 1 đến 100.")
    package = str(inputs.get("package") or "standard").strip().lower()
    rates = assumptions.get("rates_vnd_per_m2") or {}
    if package not in rates:
        raise_error(400, "Gói xây dựng không hợp lệ.")
    rate = float(rates[package])
    total_area = area * floors
    total_vnd = total_area * rate
    labels = assumptions.get("package_labels") or {}
    return {
        "inputs": {"area_m2": area, "floors": floors, "package": package},
        "result": {
            "package": package,
            "package_label": labels.get(package, package),
            "total_floor_area_m2": round(total_area, 2),
            "rate_vnd_per_m2": round(rate),
            "total_cost_vnd": round(total_vnd),
            "total_cost_billion": round(total_vnd / 1_000_000_000, 3),
        },
    }


COMPASS_SECTORS = (
    {"name": "Bắc", "range": "337,5° – 22,5°"},
    {"name": "Đông Bắc", "range": "22,5° – 67,5°"},
    {"name": "Đông", "range": "67,5° – 112,5°"},
    {"name": "Đông Nam", "range": "112,5° – 157,5°"},
    {"name": "Nam", "range": "157,5° – 202,5°"},
    {"name": "Tây Nam", "range": "202,5° – 247,5°"},
    {"name": "Tây", "range": "247,5° – 292,5°"},
    {"name": "Tây Bắc", "range": "292,5° – 337,5°"},
)
PLACEMENT_STARS = (
    ("Cửa chính", "Sinh Khí"),
    ("Bếp", "Thiên Y"),
    ("Phòng ngủ", "Diên Niên"),
    ("Bàn làm việc", "Phục Vị"),
)


def _pick(inputs: dict, *keys, default=None):
    for key in keys:
        if key in inputs and inputs[key] not in (None, ""):
            return inputs[key]
    return default


def _parse_float(raw, label: str) -> float:
    try:
        value = float(str(raw).strip().replace(",", "."))
    except (TypeError, ValueError):
        raise_error(400, f"{label} phải là số hợp lệ.")
    if not math.isfinite(value):
        raise_error(400, f"{label} phải là số hợp lệ.")
    return value


def _int_input(
    inputs: dict,
    keys: tuple[str, ...],
    missing: str,
    invalid: str,
    *,
    required: bool = True,
    default: int | None = None,
) -> int | None:
    raw = _pick(inputs, *keys)
    if raw is None:
        if required:
            raise_error(400, missing)
        return default
    try:
        value = float(str(raw).strip().replace(",", "."))
    except (TypeError, ValueError):
        raise_error(400, invalid)
    if not math.isfinite(value):
        raise_error(400, invalid)
    return int(round(value))


def _birth_year(inputs: dict, keys: tuple[str, ...] = ("birth_year", "year", "birthYear"), missing: str = "Vui lòng nhập năm sinh.") -> int:
    value = _int_input(inputs, keys, missing, "Năm sinh phải là số hợp lệ.")
    if value < occult.MIN_YEAR or value > occult.MAX_YEAR:
        raise_error(400, "Năm sinh phải từ 1900 đến 2100.")
    return value


def _target_year(
    inputs: dict,
    keys: tuple[str, ...],
    birth_year: int,
    *,
    missing: str = "Vui lòng nhập năm xem.",
    not_before_message: str = "Năm xem phải lớn hơn hoặc bằng năm sinh.",
) -> int:
    value = _int_input(inputs, keys, missing, "Năm xem phải là số hợp lệ.")
    if value < occult.MIN_YEAR or value > occult.MAX_YEAR:
        raise_error(400, "Năm xem phải từ 1900 đến 2100.")
    if value < birth_year:
        raise_error(400, not_before_message)
    return value


def _gender(inputs: dict, keys: tuple[str, ...] = ("gender", "gender_a"), default: str = "male") -> str:
    raw = _pick(inputs, *keys)
    if raw is None:
        return default
    value = str(raw).strip().lower()
    mapping = {
        "male": "male", "nam": "male", "m": "male",
        "female": "female", "nữ": "female", "nu": "female", "f": "female",
    }
    if value not in mapping:
        raise_error(400, "Giới tính phải là male hoặc female.")
    return mapping[value]


def _parse_solar_date(inputs: dict, *, default_today: bool = False) -> date:
    raw = _pick(inputs, "solar_date", "date", "solar", "ngay", "solarDate")
    if raw is not None:
        if isinstance(raw, (int, float)):
            raise_error(400, "Ngày dương lịch không hợp lệ (định dạng YYYY-MM-DD).")
        text = str(raw).strip()
        try:
            parsed = date.fromisoformat(text)
        except ValueError:
            raise_error(400, "Ngày dương lịch không hợp lệ (định dạng YYYY-MM-DD).")
        if parsed.year < occult.MIN_YEAR or parsed.year > occult.MAX_YEAR:
            raise_error(400, "Năm phải từ 1900 đến 2100.")
        return parsed
    year_raw = _pick(inputs, "year", "solar_year", "solarYear")
    month_raw = _pick(inputs, "month", "solar_month", "solarMonth")
    day_raw = _pick(inputs, "day", "solar_day", "solarDay")
    if year_raw is None and month_raw is None and day_raw is None:
        if default_today:
            today = date.today()
            if today.year < occult.MIN_YEAR or today.year > occult.MAX_YEAR:
                raise_error(400, "Năm phải từ 1900 đến 2100.")
            return today
        raise_error(400, "Vui lòng nhập ngày dương lịch (YYYY-MM-DD).")
    if year_raw is None or month_raw is None or day_raw is None:
        raise_error(400, "Vui lòng nhập đủ ngày, tháng, năm dương lịch.")
    year = _int_input(inputs, ("year", "solar_year", "solarYear"), "Vui lòng nhập ngày dương lịch (YYYY-MM-DD).", "Ngày dương lịch không hợp lệ.")
    month = _int_input(inputs, ("month", "solar_month", "solarMonth"), "Vui lòng nhập đủ ngày, tháng, năm dương lịch.", "Ngày dương lịch không hợp lệ.")
    day = _int_input(inputs, ("day", "solar_day", "solarDay"), "Vui lòng nhập đủ ngày, tháng, năm dương lịch.", "Ngày dương lịch không hợp lệ.")
    if year < occult.MIN_YEAR or year > occult.MAX_YEAR:
        raise_error(400, "Năm phải từ 1900 đến 2100.")
    try:
        return date(year, month, day)
    except ValueError:
        raise_error(400, "Ngày dương lịch không hợp lệ.")


def _lunar_parts(inputs: dict) -> tuple[int, int, int]:
    missing = "Vui lòng nhập ngày âm lịch (năm, tháng, ngày)."
    year = _int_input(inputs, ("lunar_year", "lunarYear", "nam_am"), missing, "Năm âm lịch phải là số hợp lệ.")
    month = _int_input(inputs, ("lunar_month", "lunarMonth", "thang_am"), missing, "Tháng âm lịch phải là số hợp lệ.")
    day = _int_input(inputs, ("lunar_day", "lunarDay", "ngay_am"), missing, "Ngày âm lịch phải là số hợp lệ.")
    if year < occult.MIN_YEAR or year > occult.MAX_YEAR:
        raise_error(400, "Năm âm lịch phải từ 1900 đến 2100.")
    if month < 1 or month > 12:
        raise_error(400, "Tháng âm lịch phải từ 1 đến 12.")
    if day < 1 or day > 30:
        raise_error(400, "Ngày âm lịch phải từ 1 đến 30.")
    return year, month, day


def _calculate_house_direction(inputs: dict, assumptions: dict) -> dict:
    birth_year = _birth_year(inputs)
    gender = _gender(inputs)
    kua = occult.cung_phi(birth_year, gender)
    directions = occult.bat_trach_directions(kua["kua"])
    return {
        "inputs": {"birth_year": birth_year, "gender": gender},
        "result": {
            "kua": kua["kua"],
            "kua_label": kua["label"],
            "group": kua["group"],
            "directions": directions,
            "good_directions": [item for item in directions if item["quality"] == "good"],
        },
    }


def _calculate_menh_ngu_hanh(inputs: dict, assumptions: dict) -> dict:
    birth_year = _birth_year(inputs)
    info = occult.can_chi_year(birth_year)
    nap = occult.nap_am(birth_year)
    return {
        "inputs": {"birth_year": birth_year},
        "result": {
            "birth_year": birth_year,
            "can_chi": info,
            "nap_am": nap,
            "can_element": occult.CAN_ELEMENT[info["can_index"]],
            "chi_element": occult.CHI_ELEMENT[info["chi_index"]],
        },
    }


def _calculate_tuoi_mua_nha(inputs: dict, assumptions: dict) -> dict:
    birth_year = _birth_year(inputs)
    target_year = _target_year(
        inputs,
        ("target_year", "year", "targetYear", "nam_du_dinh"),
        birth_year,
        missing="Vui lòng nhập năm dự định mua/xây.",
        not_before_message="Năm dự định phải lớn hơn hoặc bằng năm sinh.",
    )
    age = target_year - birth_year + 1
    info = occult.can_chi_year(birth_year)
    return {
        "inputs": {"birth_year": birth_year, "target_year": target_year},
        "result": {
            "birth_year": birth_year,
            "target_year": target_year,
            "age": age,
            "can_chi": info,
            "kim_lau": occult.kim_lau(age),
            "hoang_oc": occult.hoang_oc(age),
            "tam_tai": occult.tam_tai(info["chi_index"], target_year),
        },
    }


def _calculate_compass(inputs: dict, assumptions: dict) -> dict:
    raw = _pick(inputs, "degrees", "degree", "goc", "angle")
    if raw is None:
        raise_error(400, "Vui lòng nhập góc la bàn.")
    degrees = _parse_float(raw, "Góc la bàn")
    normalized = occult.direction_from_degrees(degrees)
    return {
        "inputs": {"degrees": degrees},
        "result": {
            "input_degrees": degrees,
            "degrees": normalized["degrees"],
            "direction": normalized["direction"],
            "sectors": list(COMPASS_SECTORS),
        },
    }


def _calculate_lo_ban(inputs: dict, assumptions: dict) -> dict:
    cm = _number(inputs, "cm", "Kích thước đo được")
    ruler_raw = _pick(inputs, "ruler_cm", "ruler", "he_thuoc")
    if ruler_raw is None:
        ruler = float(assumptions.get("default_ruler_cm", 42.9))
    else:
        ruler = _parse_float(ruler_raw, "Hệ thước Lỗ Ban")
        if ruler <= 0:
            raise_error(400, "Hệ thước Lỗ Ban phải lớn hơn 0.")
    measurement = occult.lo_ban_measurement(cm, ruler)
    measurement["good_label"] = "Cung tốt" if measurement["good"] else "Cung cần thận trọng"
    return {
        "inputs": {"cm": cm, "ruler_cm": ruler},
        "result": measurement,
    }


def _calculate_bo_tri_nha(inputs: dict, assumptions: dict) -> dict:
    birth_year = _birth_year(inputs)
    gender = _gender(inputs)
    kua = occult.cung_phi(birth_year, gender)
    directions = occult.bat_trach_directions(kua["kua"])
    rows = []
    for label, star in PLACEMENT_STARS:
        direction = next((item["direction"] for item in directions if item["star"] == star), "—")
        rows.append({"label": label, "direction": direction, "star": star})
    return {
        "inputs": {"birth_year": birth_year, "gender": gender},
        "result": {
            "kua": kua["kua"],
            "kua_label": kua["label"],
            "group": kua["group"],
            "rows": rows,
        },
    }


def _solar_payload(value: date) -> dict:
    return {"year": value.year, "month": value.month, "day": value.day, "iso": value.isoformat()}


def _calculate_lunar_date(inputs: dict, assumptions: dict) -> dict:
    mode_raw = str(_pick(inputs, "mode", "che_do", default="solar")).strip().lower()
    mode = {"solar": "solar", "duong": "solar", "lunar": "lunar", "am": "lunar"}.get(mode_raw)
    if not mode:
        raise_error(400, "Chế độ đổi phải là solar hoặc lunar.")
    if mode == "solar":
        solar = _parse_solar_date(inputs)
        lunar = occult.lunar_from_solar(solar.year, solar.month, solar.day)
        can_chi = occult.day_can_chi(solar.year, solar.month, solar.day)
        return {
            "inputs": {"mode": "solar", "solar_date": solar.isoformat()},
            "result": {
                "mode": "solar",
                "solar": _solar_payload(solar),
                "lunar": lunar,
                "can_chi": can_chi,
            },
        }
    lunar_year, lunar_month, lunar_day = _lunar_parts(inputs)
    converted = occult.lunar_to_solar_any(lunar_year, lunar_month, lunar_day)
    if not converted:
        raise_error(
            400,
            "Không tìm thấy ngày âm tương ứng. Kiểm tra lại ngày/tháng hoặc dùng chế độ Dương lịch → Âm lịch.",
        )
    solar = date(converted["year"], converted["month"], converted["day"])
    can_chi = occult.day_can_chi(solar.year, solar.month, solar.day)
    return {
        "inputs": {
            "mode": "lunar",
            "lunar_year": lunar_year,
            "lunar_month": lunar_month,
            "lunar_day": lunar_day,
        },
        "result": {
            "mode": "lunar",
            "lunar": {
                "year": lunar_year,
                "month": lunar_month,
                "day": lunar_day,
                "leap": converted.get("leap", False),
            },
            "solar": _solar_payload(solar),
            "can_chi": can_chi,
            "leap_note": "Dùng tháng thường (bỏ qua tháng nhuận).",
        },
    }


def _calculate_good_days(inputs: dict, assumptions: dict) -> dict:
    start = _parse_solar_date(inputs, default_today=True)
    default_days = int(assumptions.get("default_days", 7))
    max_days = int(assumptions.get("max_days", 31))
    days = _int_input(
        inputs,
        ("days", "so_ngay"),
        "Vui lòng nhập số ngày.",
        "Số ngày phải là số nguyên hợp lệ.",
        required=False,
        default=default_days,
    )
    if days < 1 or days > max_days:
        raise_error(400, f"Số ngày phải từ 1 đến {max_days}.")
    items = []
    for offset in range(days):
        current = start + timedelta(days=offset)
        lunar = occult.lunar_from_solar(current.year, current.month, current.day)
        can_chi = occult.day_can_chi(current.year, current.month, current.day)
        officer = occult.day_officer(can_chi["chi_index"], lunar["month"])
        items.append(
            {
                "date": current.isoformat(),
                "year": current.year,
                "month": current.month,
                "day": current.day,
                "lunar": lunar,
                "can_chi": can_chi,
                "officer": officer,
            }
        )
    return {
        "inputs": {"date": start.isoformat(), "days": days},
        "result": {
            "date": start.isoformat(),
            "days": items,
            "selected": items[0],
        },
    }


def _calculate_auspicious_hours(inputs: dict, assumptions: dict) -> dict:
    solar = _parse_solar_date(inputs)
    can_chi = occult.day_can_chi(solar.year, solar.month, solar.day)
    hours = occult.auspicious_hours(can_chi["chi_index"])
    return {
        "inputs": {"date": solar.isoformat()},
        "result": {
            "date": solar.isoformat(),
            "solar": _solar_payload(solar),
            "can_chi": can_chi,
            "hours": hours,
            "hour_count": len(hours),
        },
    }


def _person_summary(year: int, gender: str) -> dict:
    return {
        "birth_year": year,
        "gender": gender,
        "can_chi": occult.can_chi_year(year),
        "nap_am": occult.nap_am(year),
        "kua": occult.cung_phi(year, gender),
    }


def _calculate_couple_age(inputs: dict, assumptions: dict) -> dict:
    year_a = _birth_year(
        inputs,
        ("year_a", "person_a_birth_year", "birth_year_a", "yearA"),
        "Vui lòng nhập năm sinh người thứ nhất.",
    )
    year_b = _birth_year(
        inputs,
        ("year_b", "person_b_birth_year", "birth_year_b", "yearB"),
        "Vui lòng nhập năm sinh người thứ hai.",
    )
    gender_a = _gender(inputs, ("gender_a", "person_a_gender", "genderA"))
    gender_b = _gender(inputs, ("gender_b", "person_b_gender", "genderB"), default="female")
    person_a = _person_summary(year_a, gender_a)
    person_b = _person_summary(year_b, gender_b)
    relation = occult.element_relation(person_a["nap_am"]["element"], person_b["nap_am"]["element"])
    return {
        "inputs": {
            "year_a": year_a,
            "gender_a": gender_a,
            "year_b": year_b,
            "gender_b": gender_b,
        },
        "result": {
            "person_a": person_a,
            "person_b": person_b,
            "relation": relation,
        },
    }


def _calculate_cung_menh(inputs: dict, assumptions: dict) -> dict:
    birth_year = _birth_year(inputs)
    gender = _gender(inputs)
    return {
        "inputs": {"birth_year": birth_year, "gender": gender},
        "result": {
            "birth_year": birth_year,
            "gender": gender,
            "can_chi": occult.can_chi_year(birth_year),
            "nap_am": occult.nap_am(birth_year),
            "kua": occult.cung_phi(birth_year, gender),
        },
    }


def _calculate_sao_han(inputs: dict, assumptions: dict) -> dict:
    birth_year = _birth_year(inputs)
    target_year = _target_year(
        inputs,
        ("target_year", "year", "targetYear", "view_year"),
        birth_year,
    )
    gender = _gender(inputs)
    result = occult.sao_han(birth_year, target_year, gender)
    return {
        "inputs": {"birth_year": birth_year, "target_year": target_year, "gender": gender},
        "result": result,
    }


def _calculate_la_so(inputs: dict, assumptions: dict) -> dict:
    birth_year = _birth_year(inputs)
    target_year = _target_year(
        inputs,
        ("target_year", "year", "targetYear", "view_year"),
        birth_year,
    )
    gender = _gender(inputs)
    sao = occult.sao_han(birth_year, target_year, gender)
    return {
        "inputs": {"birth_year": birth_year, "target_year": target_year, "gender": gender},
        "result": {
            "birth_year": birth_year,
            "target_year": target_year,
            "gender": gender,
            "can_chi": occult.can_chi_year(birth_year),
            "nap_am": occult.nap_am(birth_year),
            "kua": occult.cung_phi(birth_year, gender),
            "sao_han": sao,
        },
    }


def _nonneg(inputs: dict, keys: tuple[str, ...], label: str, default: float = 0.0) -> float:
    raw = _pick(inputs, *keys)
    if raw in (None, ""):
        return default
    value = _parse_float(raw, label)
    if value < 0:
        raise_error(400, f"{label} không được âm.")
    return value


def _loan_term(inputs: dict, assumptions: dict) -> int:
    term_raw = inputs.get("term_months")
    if term_raw in (None, ""):
        return int(assumptions.get("default_term_months", 240))
    try:
        term_months = int(float(str(term_raw)))
    except (TypeError, ValueError):
        raise_error(400, "Thời hạn vay phải là số tháng hợp lệ.")
    if term_months < 1 or term_months > 600:
        raise_error(400, "Thời hạn vay phải từ 1 đến 600 tháng.")
    return term_months


def _calculate_loan_schedule(inputs: dict, assumptions: dict) -> dict:
    loan_amount = _number(inputs, "loan_amount", "Số tiền vay")
    rate = _nonneg(
        inputs,
        ("annual_interest_rate",),
        "Lãi suất năm",
        default=float(assumptions.get("default_annual_interest_rate", 8.5)),
    )
    term_months = _loan_term(inputs, assumptions)
    principal_vnd = loan_amount * 1_000_000_000
    monthly_principal = principal_vnd / term_months
    monthly_rate = rate / 100.0 / 12.0
    max_rows = int(assumptions.get("max_schedule_months", 24))
    balance = principal_vnd
    total_interest = 0.0
    schedule = []
    for month in range(1, term_months + 1):
        interest = balance * monthly_rate
        total_interest += interest
        principal = monthly_principal if month < term_months else balance
        payment = principal + interest
        closing = max(0.0, balance - principal)
        if month <= max_rows:
            schedule.append(
                {
                    "month": month,
                    "opening_balance_vnd": round(balance),
                    "principal_vnd": round(principal),
                    "interest_vnd": round(interest),
                    "payment_vnd": round(payment),
                    "closing_balance_vnd": round(closing),
                }
            )
        balance = closing
    first = schedule[0] if schedule else {
        "principal_vnd": 0,
        "interest_vnd": 0,
        "payment_vnd": 0,
    }
    return {
        "inputs": {
            "loan_amount": loan_amount,
            "annual_interest_rate": rate,
            "term_months": term_months,
        },
        "result": {
            "principal_vnd": round(principal_vnd),
            "monthly_principal_vnd": round(monthly_principal),
            "first_payment_vnd": round(first["payment_vnd"]),
            "first_interest_vnd": round(first["interest_vnd"]),
            "total_interest_vnd": round(total_interest),
            "total_interest_million": round(total_interest / 1_000_000, 2),
            "schedule": schedule,
            "truncated": term_months > max_rows,
        },
    }


def _calculate_affordability(inputs: dict, assumptions: dict) -> dict:
    monthly_income = _number(inputs, "monthly_income", "Thu nhập hàng tháng")
    monthly_debt = _nonneg(inputs, ("monthly_debt",), "Trả nợ hiện có mỗi tháng")
    savings = _nonneg(inputs, ("savings",), "Vốn tự có")
    rate = _nonneg(
        inputs,
        ("annual_interest_rate",),
        "Lãi suất năm",
        default=float(assumptions.get("default_annual_interest_rate", 8.5)),
    )
    term_months = _loan_term(inputs, assumptions)
    dti = _nonneg(inputs, ("dti", "dti_ratio"), "Tỷ lệ DTI", default=float(assumptions.get("default_dti_ratio", 0.5)))
    if dti > 1:
        raise_error(400, "Tỷ lệ DTI phải từ 0 đến 1.")
    disposable = max(0.0, monthly_income - monthly_debt)
    monthly_budget = disposable * dti * 1_000_000
    monthly_rate = rate / 100.0 / 12.0
    if monthly_rate == 0:
        max_loan = monthly_budget * term_months
    else:
        factor = (1 + monthly_rate) ** term_months
        max_loan = monthly_budget * (factor - 1) / (monthly_rate * factor)
    max_home = max_loan + savings * 1_000_000_000
    return {
        "inputs": {
            "monthly_income": monthly_income,
            "monthly_debt": monthly_debt,
            "savings": savings,
            "annual_interest_rate": rate,
            "term_months": term_months,
            "dti": dti,
        },
        "result": {
            "disposable_income_million": round(disposable, 2),
            "monthly_budget_vnd": round(monthly_budget),
            "monthly_budget_million": round(monthly_budget / 1_000_000, 2),
            "max_loan_vnd": round(max_loan),
            "max_loan_billion": round(max_loan / 1_000_000_000, 3),
            "max_home_price_vnd": round(max_home),
            "max_home_price_billion": round(max_home / 1_000_000_000, 3),
        },
    }


def _calculate_commission(inputs: dict, assumptions: dict) -> dict:
    sale_price = _number(inputs, "sale_price", "Giá bán")
    rate = _nonneg(
        inputs,
        ("commission_rate",),
        "Tỷ lệ hoa hồng",
        default=float(assumptions.get("default_commission_rate", 1.5)),
    )
    if rate > 100:
        raise_error(400, "Tỷ lệ hoa hồng phải từ 0 đến 100%.")
    bonus = _nonneg(inputs, ("bonus",), "Thưởng nóng")
    ad_cost = _nonneg(inputs, ("ad_cost",), "Chi phí đăng tin, quảng cáo")
    other_cost = _nonneg(inputs, ("other_cost",), "Chi phí khác")
    base_commission = sale_price * 1_000_000_000 * rate / 100.0
    total_commission = base_commission + bonus * 1_000_000
    total_cost = (ad_cost + other_cost) * 1_000_000
    net_income = total_commission - total_cost
    return {
        "inputs": {
            "sale_price": sale_price,
            "commission_rate": rate,
            "bonus": bonus,
            "ad_cost": ad_cost,
            "other_cost": other_cost,
        },
        "result": {
            "base_commission_vnd": round(base_commission),
            "total_commission_vnd": round(total_commission),
            "total_commission_million": round(total_commission / 1_000_000, 2),
            "total_cost_vnd": round(total_cost),
            "net_income_vnd": round(net_income),
            "net_income_million": round(net_income / 1_000_000, 2),
        },
    }


def _calculate_ad_copy(inputs: dict, assumptions: dict) -> dict:
    property_type = str(_pick(inputs, "property_type", "type", default="") or "").strip()
    area_name = str(_pick(inputs, "area_name", "area", "location", default="") or "").strip()
    area_m2 = _nonneg(inputs, ("area_m2",), "Diện tích")
    price = _nonneg(inputs, ("price",), "Giá")
    highlight = str(_pick(inputs, "highlight", "highlights", default="") or "").strip()
    if not any([property_type, area_name, area_m2, price, highlight]):
        raise_error(400, "Vui lòng nhập ít nhất một thông tin tài sản.")
    price_text = ""
    if price > 0:
        price_text = f"{price:g} tỷ".replace(".", ",")
    area_text = f"{area_m2:g} m²".replace(".", ",") if area_m2 > 0 else ""
    parts = [part for part in [property_type, area_name, area_text] if part]
    title = " - ".join(parts) if parts else "Tin bất động sản"
    if price_text:
        title = f"{title} - Giá {price_text}" if parts else f"Bán bất động sản - Giá {price_text}"
    if highlight:
        title = f"{title} - {highlight}"
    sentence_parts = []
    if property_type or area_name:
        sentence_parts.append(
            f"Cần bán {property_type or 'bất động sản'} tại {area_name or 'khu vực trung tâm'}."
        )
    if area_text:
        sentence_parts.append(f"Diện tích {area_text}.")
    if price_text:
        sentence_parts.append(f"Giá {price_text}, thương lượng nhẹ cho khách thiện chí.")
    if highlight:
        sentence_parts.append(f"Điểm nổi bật: {highlight}.")
    sentence_parts.append("Pháp lý rõ ràng, hỗ trợ xem nhà và thủ tục nhanh chóng.")
    return {
        "inputs": {
            "property_type": property_type,
            "area_name": area_name,
            "area_m2": area_m2,
            "price": price,
            "highlight": highlight,
        },
        "result": {
            "title": title[:180],
            "caption": " ".join(sentence_parts),
        },
    }


def _calculate_compare_assets(inputs: dict, assumptions: dict) -> dict:
    raw_assets = _pick(inputs, "assets", "items")
    if not isinstance(raw_assets, list) or len(raw_assets) < 2:
        raise_error(400, "Vui lòng nhập ít nhất 2 tài sản để so sánh.")
    rows = []
    for index, raw in enumerate(raw_assets[:4]):
        if not isinstance(raw, dict):
            raise_error(400, f"Tài sản thứ {index + 1} không hợp lệ.")
        price = _nonneg(raw, ("price",), f"Giá tài sản thứ {index + 1}")
        area = _nonneg(raw, ("area_m2", "area"), f"Diện tích tài sản thứ {index + 1}")
        monthly_rent = _nonneg(raw, ("monthly_rent", "rent"), f"Tiền thuê tài sản thứ {index + 1}")
        price_per_m2 = (price * 1000.0 / area) if area > 0 else None
        gross_yield = (monthly_rent * 12.0 / (price * 1000.0) * 100.0) if price > 0 and monthly_rent > 0 else None
        rows.append(
            {
                "name": str(raw.get("name") or f"Tài sản {index + 1}"),
                "price": price,
                "area_m2": area,
                "monthly_rent": monthly_rent,
                "price_per_m2_million": round(price_per_m2, 2) if price_per_m2 is not None else None,
                "gross_yield_percent": round(gross_yield, 2) if gross_yield is not None else None,
            }
        )
    with_m2 = [row for row in rows if row["price_per_m2_million"] is not None]
    with_yield = [row for row in rows if row["gross_yield_percent"] is not None]
    return {
        "inputs": {"assets": rows},
        "result": {
            "assets": rows,
            "lowest_price_per_m2": min(with_m2, key=lambda item: item["price_per_m2_million"])["name"] if with_m2 else None,
            "highest_yield": max(with_yield, key=lambda item: item["gross_yield_percent"])["name"] if with_yield else None,
        },
    }


def _calculate_legal_checklist(inputs: dict, assumptions: dict) -> dict:
    template = assumptions.get("items")
    if not isinstance(template, list) or not template:
        template = DEFAULT_UTILITY_TOOLS["legal-checklist"]["assumptions"]["items"]
    raw_checked = _pick(inputs, "checked", "done", "items", default=[])
    checked_values = set()
    if isinstance(raw_checked, list):
        checked_values = {str(item) for item in raw_checked}
    elif isinstance(raw_checked, dict):
        checked_values = {str(key) for key, value in raw_checked.items() if value}
    items = []
    for index, label in enumerate(template):
        key = f"item-{index + 1}"
        text = str(label)
        items.append({"id": key, "label": text, "checked": key in checked_values or text in checked_values})
    return {
        "inputs": {"checked": sorted(checked_values)},
        "result": {
            "items": items,
            "checked_count": sum(1 for item in items if item["checked"]),
            "total_count": len(items),
            "complete": all(item["checked"] for item in items),
        },
    }


CALCULATORS = {
    "loan": _calculate_loan,
    "loan-schedule": _calculate_loan_schedule,
    "transfer-tax": _calculate_transfer_tax,
    "price-per-m2": _calculate_price_per_m2,
    "rental-yield": _calculate_rental_yield,
    "construction-cost": _calculate_construction_cost,
    "affordability": _calculate_affordability,
    "commission": _calculate_commission,
    "ad-copy": _calculate_ad_copy,
    "compare-assets": _calculate_compare_assets,
    "legal-checklist": _calculate_legal_checklist,
    "house-direction": _calculate_house_direction,
    "menh-ngu-hanh": _calculate_menh_ngu_hanh,
    "tuoi-mua-nha": _calculate_tuoi_mua_nha,
    "compass": _calculate_compass,
    "lo-ban": _calculate_lo_ban,
    "bo-tri-nha": _calculate_bo_tri_nha,
    "lunar-date": _calculate_lunar_date,
    "good-days": _calculate_good_days,
    "auspicious-hours": _calculate_auspicious_hours,
    "couple-age": _calculate_couple_age,
    "cung-menh": _calculate_cung_menh,
    "sao-han": _calculate_sao_han,
    "la-so": _calculate_la_so,
}


def calculate_utility(db: Session, key: str, inputs: dict) -> dict:
    key = resolve_tool_key(key)
    row = get_utility_row(db, key)
    if not row or row.status != "active":
        raise_error(404, "Không tìm thấy tiện ích.")
    if not isinstance(inputs, dict):
        inputs = {}
    assumptions = _merge_assumptions(row, key)
    calc = CALCULATORS[key](inputs, assumptions)
    budget_hint = None
    if key in ("loan", "price-per-m2", "transfer-tax"):
        raw_price = inputs.get("price") or inputs.get("loan_amount")
        try:
            budget_hint = float(str(raw_price)) if raw_price not in (None, "") else None
        except ValueError:
            budget_hint = None
    elif key == "rental-yield":
        try:
            budget_hint = float(str(inputs.get("price"))) if inputs.get("price") not in (None, "") else None
        except ValueError:
            budget_hint = None
    elif key == "construction-cost":
        try:
            budget_hint = float(str(inputs.get("budget_max"))) if inputs.get("budget_max") not in (None, "") else None
        except ValueError:
            budget_hint = None
    matching = _infer_matching_properties(db, inputs, budget_max_hint=budget_hint)
    return {
        "tool_key": key,
        "name": row.name,
        "description": row.description,
        "formula_version": row.formula_version,
        "assumptions": assumptions,
        "updated_at": iso_or_none(row.updated_at),
        "inputs": calc["inputs"],
        "result": calc["result"],
        "notes": assumptions.get("note"),
        "matching_properties": matching,
    }


def compare_properties(db: Session, property_ids: list[str]) -> dict:
    ids = [str(item).strip() for item in property_ids if str(item).strip()]
    if len(ids) < 2:
        raise_error(400, "Vui lòng chọn ít nhất 2 bất động sản để so sánh.")
    ids = list(dict.fromkeys(ids))[:4]
    rows = []
    for prop_id in ids:
        prop = db.query(Property).filter((Property.id == prop_id) | (Property.slug == prop_id)).first()
        if not prop:
            raise_error(404, "Không tìm thấy bất động sản.")
        if not is_public_property(prop):
            raise_error(404, "Không tìm thấy bất động sản.")
        rows.append(prop)
    metrics = []
    for prop in rows:
        price = float(prop.price or 0)
        area = float(prop.area_m2 or 0)
        price_per_m2 = round(price * 1_000_000_000 / area) if area > 0 else None
        metrics.append(
            {
                "id": prop.id,
                "slug": prop.slug,
                "title": prop.title,
                "price": price,
                "area_m2": area,
                "price_per_m2_vnd": price_per_m2,
                "property_type": prop.property_type,
                "transaction_type": prop.transaction_type,
                "legal_status": prop.legal_status,
                "direction": prop.direction,
                "road_width_m": float(prop.road_width_m) if prop.road_width_m is not None else None,
                "floors": prop.floors,
                "bedrooms": prop.bedrooms,
                "bathrooms": prop.bathrooms,
                "market_zone": prop.market_zone,
            }
        )
    by_price = min(metrics, key=lambda item: item["price"] if item["price"] > 0 else float("inf"))
    with_m2 = [item for item in metrics if item["price_per_m2_vnd"]]
    by_m2 = min(with_m2, key=lambda item: item["price_per_m2_vnd"]) if with_m2 else None
    return {
        "properties": metrics,
        "cheapest": {"property_id": by_price["id"], "price": by_price["price"]},
        "lowest_price_per_m2": (
            {"property_id": by_m2["id"], "price_per_m2_vnd": by_m2["price_per_m2_vnd"]}
            if by_m2
            else None
        ),
    }


def update_utility_tool(db: Session, key: str, body: dict) -> UtilityTool:
    key = resolve_tool_key(key)
    if key not in DEFAULT_UTILITY_TOOLS:
        raise_error(404, "Không tìm thấy tiện ích.")
    row = db.query(UtilityTool).filter(UtilityTool.key == key).first()
    defaults = DEFAULT_UTILITY_TOOLS[key]
    if not row:
        row = UtilityTool(
            key=key,
            name=defaults["name"],
            description=defaults["description"],
            formula_version=defaults["formula_version"],
            assumptions=dict(defaults["assumptions"]),
            status="active",
            updated_at=DEFAULT_UPDATED_AT,
        )
        db.add(row)
    if "name" in body and str(body.get("name") or "").strip():
        row.name = str(body["name"]).strip()
    if "description" in body:
        row.description = str(body.get("description") or "").strip() or None
    if "formula_version" in body and str(body.get("formula_version") or "").strip():
        row.formula_version = str(body["formula_version"]).strip()
    if "status" in body and str(body.get("status")) in ("active", "inactive"):
        row.status = str(body["status"])
    if isinstance(body.get("assumptions"), dict):
        merged = dict(defaults["assumptions"])
        if isinstance(row.assumptions, dict):
            merged.update(row.assumptions)
        merged.update(body["assumptions"])
        row.assumptions = merged
    row.updated_at = utcnow()
    db.flush()
    return row
