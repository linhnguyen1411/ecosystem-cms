# Tài liệu chuẩn House & Life

Đây là nguồn sự thật duy nhất về giao tiếp giữa CMS chung House & Life và các trang vệ tinh.
Khi code, prompt cũ, demo, ghi chú cũ hoặc tài liệu vệ tinh mâu thuẫn với bộ tài liệu này thì
tài liệu này thắng về contract; trạng thái triển khai thật vẫn phải kiểm chứng bằng code, test
và response thật.

## Đọc gì trước

1. [Kiến trúc giao tiếp CMS ↔ vệ tinh](architecture/cms-satellite-communication.md) — sơ đồ tổng thể,
   trách nhiệm từng bên, phạm vi hiện tại.
2. [HLCP v1 README](contracts/hlcp-v1/README.md) — hợp đồng House & Life Communication Protocol v1 (`hlcp/1`).
3. [Kiểm toán hiện trạng](implementation/current-state-audit.md) — cái gì thật sự đang chạy và lệch chuẩn ở đâu.

## Cấu trúc thư mục

| Thư mục | Nội dung |
| --- | --- |
| `architecture/` | Kiến trúc, registry dịch vụ, ranh giới dữ liệu, bảo mật/quyền riêng tư, versioning, observability, ADR |
| `contracts/hlcp-v1/` | Hợp đồng hlcp/1: JSON Schema (máy kiểm tra), OpenAPI, ví dụ payload, giải thích từng endpoint |
| `registries/` | Danh mục đăng ký: dịch vụ, event, metric, placement, object type |
| `implementation/` | Kế hoạch chuyển đổi, checklist onboarding, contract testing, rollout/rollback, kiểm toán hiện trạng |

## Luồng nguồn sự thật

- **Máy kiểm tra**: `contracts/hlcp-v1/schemas/*.schema.json` và `contracts/hlcp-v1/openapi.yaml`.
- **Danh mục phải khớp schema**: `registries/*.md` (service key, event name, metric, placement code, object type).
- **Giải thích**: các file Markdown còn lại. Markdown không chép lại toàn bộ schema; khi mô tả
  trường dữ liệu thì dẫn chiếu tới file schema tương ứng.
- **Kiểm chứng tự động**: `backend/tests/test_hlcp_contract.py` chạy khi pytest (xem
  [contract-testing.md](implementation/contract-testing.md)).

## Quy tắc bất biến

- Sáu service key duy nhất: `houseandlife`, `bds`, `varena`, `iqkids`, `nongsan`, `giaitri`.
  Không alias, không nhận song song mã cũ (`farm`, `game`, `entertainment`).
- Mọi sự kiện mới bắt buộc có `event_id` (UUID v4) để chống trùng.
- Không thêm endpoint, event, placement, metric hoặc cơ chế auth riêng ngoài chuẩn nếu chưa cập nhật
  docs, schema, catalog và contract test trong cùng thay đổi.
- Thay đổi phá vỡ tương thích phải tăng major version của giao thức và có kế hoạch deprecation.
- Tài liệu không chứa secret, token, mật khẩu hoặc dữ liệu cá nhân.
- Không deploy production, không đổi DNS/nginx/domain, không sửa database production, không xóa dữ
  liệu và không commit/push khi chưa được duyệt riêng.

## Các tài liệu liên quan ngoài bộ chuẩn

- `docs/rag/` — tài liệu sản phẩm/knowledge của CMS.
- `docs/refactor/` — ghi chú refactor và chính sách lưu trữ dữ liệu cũ.
