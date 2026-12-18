# Hướng dẫn cho agent làm việc trong repo House & Life CMS

## Bắt buộc đọc trước khi sửa CMS hoặc vệ tinh

Trước khi sửa bất kỳ code nào liên quan CMS/vệ tinh, phải đọc:

1. `docs/architecture/cms-satellite-communication.md`
2. `docs/contracts/hlcp-v1/README.md`

Sau đó tham chiếu catalog liên quan trong `docs/registries/`, schema trong
`docs/contracts/hlcp-v1/schemas/`, OpenAPI `docs/contracts/hlcp-v1/openapi.yaml`, và trạng thái
hiện trạng ở `docs/implementation/current-state-audit.md`.

## Quy tắc contract

- **Không thêm endpoint, event, placement, metric hoặc cơ chế auth riêng ngoài chuẩn** nếu chưa cập
  nhật docs, JSON Schema/OpenAPI, catalog (`docs/registries/*.md`) và contract test
  (`backend/tests/test_hlcp_contract.py`) trong cùng thay đổi.
- Sáu service key duy nhất: `houseandlife`, `bds`, `varena`, `iqkids`, `nongsan`, `giaitri`.
  Không alias, không nhận song song mã cũ (`farm`, `game`, `entertainment`).
- Thay đổi phá vỡ tương thích phải tăng major version của giao thức và có kế hoạch deprecation
  (`docs/architecture/versioning-deprecation.md`).
- Docs trong repo CMS là nguồn sự thật duy nhất về giao tiếp CMS ↔ vệ tinh. Nếu code/prompt cũ/demo/
  tài liệu vệ tinh mâu thuẫn thì docs chuẩn thắng về contract; trạng thái thật vẫn kiểm chứng bằng
  code/test/response.
- Endpoint legacy đang chạy là adapter tương thích ngược, không tạm dừng đột ngột; chỉ gỡ khi log
  chứng minh không còn client gọi và số liệu đối chiếu khớp.
- BĐS nối API-first bằng adapter, không rebuild trang đang chạy, không dùng token owner, không đọc
  thẳng DB BĐS làm kiến trúc chính.
- Không tự chế số liệu: không bịa tin đăng/giá/số người dùng/ngày ra mắt; không khai `data_state`
  `real` khi còn demo/mock/seed/smoke; không ghi "đạt chuẩn" khi chưa đủ checklist onboarding.
- Tài liệu, ví dụ, test không chứa secret, token, mật khẩu hoặc dữ liệu cá nhân. Không in giá trị
  biến môi trường production (`/etc/ecosystem-cms/ecosystem-cms.env`) hoặc secret của vệ tinh.

## An toàn vận hành

- Không deploy production, không đổi DNS/nginx/domain, không sửa database production, không xóa dữ
  liệu, không commit/push khi chưa được duyệt riêng.
- Báo cáo logic/plan ảnh hưởng trước khi đổi nghiệp vụ; xác minh cô lập trên VPS chung (không ảnh
  hưởng `bds-fastapi` :3102, `varena-api` :3050, CinnamonGo, nginx vhost khác).
- Xóa hàng loạt dữ liệu DB cần xác nhận riêng nêu rõ bảng. Dọn backup production: tải dump về kiểm
  sha256 rồi mới xóa bản trên server.
- CinnamonGo không thuộc CMS chung.

## Kiểm chứng

```bash
cd backend
PYTHONUTF8=1 python -m pytest -q
```

Bắt buộc chạy tối thiểu `tests/test_hlcp_contract.py` khi sửa docs/schema/OpenAPI/catalog và chạy
toàn bộ pytest backend khi sửa code. Xem `docs/implementation/contract-testing.md`.
