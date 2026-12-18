# House & Life CMS

CMS chung (phòng điều khiển) của House & Life: registry dịch vụ, dashboard, analytics tổng hợp, kho
deal/placement affiliate, config/feature flag, kế hoạch nội dung và landing House & Life. Các trang
vệ tinh (`bds`, `varena`, `iqkids`, `nongsan`, `giaitri`) giữ nghiệp vụ chi tiết và admin riêng.

- Backend: FastAPI + SQLAlchemy/Alembic + PostgreSQL (`backend/`)
- Admin: React + Vite (`src/`), build vào `dist/`
- Landing House & Life: SSR template + JS (`backend/app/templates/house_and_life.html`, `backend/app/static/house_and_life/`)

## Bắt buộc đọc trước khi sửa code

Trước khi sửa CMS hoặc bất kỳ trang vệ tinh nào, phải đọc:

1. [Kiến trúc giao tiếp CMS ↔ vệ tinh](docs/architecture/cms-satellite-communication.md)
2. [HLCP v1 README](docs/contracts/hlcp-v1/README.md)

Kiểm toán hiện trạng và kế hoạch chuyển đổi: [docs/implementation/current-state-audit.md](docs/implementation/current-state-audit.md),
[docs/implementation/migration-plan.md](docs/implementation/migration-plan.md). Mục lục đầy đủ:
[docs/README.md](docs/README.md).

## Quy tắc giao tiếp chuẩn (`hlcp/1`)

- Sáu service key duy nhất: `houseandlife`, `bds`, `varena`, `iqkids`, `nongsan`, `giaitri`.
  Không alias, không nhận song song mã cũ (`farm`, `game`, `entertainment`).
- JSON Schema, OpenAPI và contract test trong `docs/contracts/hlcp-v1/` là nguồn máy kiểm tra;
  Markdown chỉ giải thích.
- **Không thêm endpoint, event, placement, metric hay cơ chế auth riêng ngoài chuẩn** nếu chưa cập
  nhật docs, schema, catalog (`docs/registries/`) và contract test trong cùng thay đổi.
- Thay đổi phá vỡ tương thích phải tăng major version (`hlcp/2`, `/api/v2/...`) và có kế hoạch
  deprecation theo [versioning-deprecation.md](docs/architecture/versioning-deprecation.md).
- Endpoint legacy đang chạy (V-Arena) giữ làm adapter song song; chỉ gỡ khi log chứng minh không
  còn client gọi và số liệu đối chiếu khớp.
- Tài liệu, ví dụ, test **không chứa secret, token, mật khẩu hoặc dữ liệu cá nhân**.
- Không deploy production, không đổi DNS/nginx/domain, không sửa database production, không xóa dữ
  liệu, không commit/push khi chưa được duyệt riêng.

## Chạy test

```bash
cd backend
PYTHONUTF8=1 python -m pytest -q
```

Contract test tài liệu/chuẩn: `backend/tests/test_hlcp_contract.py` (cần `jsonschema>=4.20`,
`PyYAML>=6.0` trong `requirements-dev.txt`). Xem [contract-testing.md](docs/implementation/contract-testing.md).
