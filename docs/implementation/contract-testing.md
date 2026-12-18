# Contract testing và kiểm chứng tài liệu

Mục tiêu: JSON Schema, OpenAPI, ví dụ, catalog và tài liệu luôn khớp nhau và không chứa secret/PII.
`backend/tests/test_hlcp_contract.py` chạy cùng pytest backend để kiểm tra tự động.

## Chạy test

```bash
cd backend
PYTHONUTF8=1 python -m pytest -q
```

Hoặc chỉ contract test:

```bash
cd backend
PYTHONUTF8=1 python -m pytest -q tests/test_hlcp_contract.py
```

Phụ thuộc dev (khai trong `backend/requirements-dev.txt`): `pytest>=8.0`, `httpx>=0.27`,
`jsonschema>=4.20`, `PyYAML>=6.0`. Trên Windows nên đặt `PYTHONUTF8=1` để tránh lỗi encode tiếng Việt.

## Contract test kiểm tra gì

1. **JSON Schema hợp lệ**: cả 8 file trong `docs/contracts/hlcp-v1/schemas/` parse được và
   `Draft202012Validator.check_schema()` không lỗi; mọi `$ref` nội bộ phân giải được.
2. **Ví dụ validate schema**: 8 file trong `docs/contracts/hlcp-v1/examples/` validate với
   `analytics-event.schema.json` (dùng `FormatChecker` cho `date-time`/`uuid` nếu có; pattern UUID v4
   được schema kiểm tra).
3. **OpenAPI hợp lệ**: `openapi.yaml` parse YAML, đúng `openapi: 3.1.0`, có `info`/`paths`; mọi
   `$ref` trỏ tới file schema local tồn tại và resolve được (gồm cả `$ref` tương đối giữa các schema
   như batch → event); mọi operation trả lỗi tham chiếu tới `error.schema.json`.
4. **Code ↔ schema**: enum `service_key` trong các schema và trong
   `backend/app/services/services_registry.py` (`SERVICE_KEYS`) khớp chính xác 6 mã; thứ tự/không
   chứa mã cũ `farm`, `game`, `entertainment`; placement catalog khớp template trong
   `deal_vault.py`; OpenAPI dùng đúng path chuẩn.
5. **Liên kết nội bộ**: mọi link Markdown dạng `[...](...)` trỏ tới file local trong `docs/` (hoặc
   trong repo) tồn tại.
6. **Từ khóa/cấu trúc chuẩn**: các file docs/registries có đủ mã/dịch vụ bắt buộc; event trong
   event-catalog khớp danh sách event chuẩn tối thiểu; không còn mã placement `farm:`/`game:`.
7. **Quét an toàn**: không có mẫu giống secret thật (khóa private/PEM, `sk-...`, token dài, mật
   khẩu, chuỗi kết nối có mật khẩu), không có số điện thoại Việt Nam 10 số thật, số CCCD 9–12 số,
   email thật trong `docs/` (cho phép ví dụ rõ ràng như `example`/`anon-...`).

## Kiểm chứng thủ công bổ sung (đã chạy trong vòng docs)

- Parse toàn bộ 8 schema + 8 ví dụ + OpenAPI bằng Python (`json`, `yaml`, `jsonschema`).
- Kiểm tra không còn tham chiếu service key cũ ngoài nơi hợp lệ (migration mapping, test chặn mã cũ,
  subdomain `game.houseandlife.vn`, tên file asset/CSS).
- Rà soát chéo service key, endpoint, event name, placement code giữa Markdown ↔ schema ↔ OpenAPI ↔
  catalog.
- Chạy toàn bộ pytest backend sau thay đổi service key: xanh (chi tiết trong báo cáo bàn giao).

## Khi thêm/sửa contract

- Sửa schema/OpenAPI/catalog/docs trong **cùng một thay đổi**; chạy lại contract test.
- Thêm ví dụ mới vào `examples/` và thêm assert trong contract test nếu cần.
- Thay đổi phá vỡ tương thích: đọc [versioning-deprecation.md](../architecture/versioning-deprecation.md),
  tạo version mới thay vì sửa nghĩa schema cũ.
- Không để test chỉ kiểm tra sự tồn tại của file; test phải khẳng định nội dung khớp chuẩn.

## Kiểm thử phía vệ tinh (khi triển khai)

Ngoài contract test của CMS, mỗi vệ tinh cần test:

- Payload SDK sinh ra (browser/server) validate với `analytics-event.schema.json`.
- Manifest/health/summary validate schema tương ứng.
- Fallback khi CMS offline/timeout/5xx, placement rỗng/tắt, config lỗi.
- Retry an toàn (cùng `event_id` → `duplicate`), rate limit 429, origin bị chặn.
- Loại traffic smoke/staging/demo khỏi số thật.
