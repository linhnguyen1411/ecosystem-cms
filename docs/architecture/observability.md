# Observability

Mục tiêu: biết hệ thống có sống không, dữ liệu có thật không, số liệu có khớp không, và truy vết
được một request/event từ vệ tinh tới dashboard — mà không lộ secret/PII.

## Tín hiệu cần có

| Tín hiệu | Nguồn | Tần suất | Ghi chú |
| --- | --- | --- | --- |
| Health vệ tinh | `GET /api/health` (schema hlcp/1) | 60s (active), 5 phút (planned) | Lưu lịch sử 30 ngày |
| Manifest vệ tinh | `GET /.well-known/house-life-service.json` | 15 phút hoặc khi admin làm mới | Trạng thái `ok`/`invalid`/`unreachable`/`stale` |
| Summary vệ tinh | `GET /api/cms/summary` | Theo lịch báo cáo/refresh dashboard | Giữ bản gần nhất khi lỗi |
| Ingestion | log request `/api/v1/analytics/events*` | mỗi request | `request_id`, service, status, số event accepted/duplicate/rejected, latency |
| Chống trùng | `event_id` unique | mỗi event | Đếm duplicate; cảnh báo nếu tỉ lệ rejected tăng |
| Lệch giờ | `received_at - occurred_at` | mỗi event | Cờ khi > 5 phút |
| Dashboard nguồn | bảng tổng hợp + provenance | mỗi lần load | Phân biệt `real`/`demo`/`smoke`/`staging`/`not_connected` |
| Đối chiếu | CMS events vs analytics vệ tinh vs provider | định kỳ | Ghi rõ nguồn chuẩn, không cộng trùng |

## Logging và request id

- Mọi response hlcp/1 (thành công và lỗi) trả header `X-Request-Id`; log server dùng cùng id.
- Log không chứa payload chứa PII, không chứa header chữ ký/secret, không chứa body thô của form.
- Lỗi 5xx log stack trace phía server (không trả ra client); client chỉ nhận
  `{"error":{code,message,request_id}}`.

## Dashboard phân biệt trạng thái

Mỗi con số trên dashboard phải kèm:

- `service_key`, khoảng thời gian, múi giờ (`Asia/Ho_Chi_Minh`), thời điểm cập nhật;
- `data_state`: `real`, `demo`, `smoke`, `staging`, `partial`, `not_connected`;
- nguồn số: CMS events / summary vệ tinh / CMS affiliate / nhà cung cấp.

Không hiển thị "real" khi mới có giao diện, mock, dữ liệu mẫu hoặc endpoint chưa được gọi thật. Dữ
liệu smoke/staging/seed/bot được tách riêng (không cộng vào số thật) và có thể báo cáo ở mục riêng.

## Chỉ số vận hành đề xuất (giai đoạn sau)

- Tỉ lệ request ingestion thành công (2xx) / lỗi theo mã lỗi.
- Độ trễ ingestion p50/p95 (mục tiêu p95 < 300 ms; timeout 2 giây).
- Số event bị `rejected` theo lý do; số bản ghi legacy còn nhận.
- Tỉ lệ health `ok`/`degraded`/`down` theo dịch vụ 24h.
- Độ lệch số liệu CMS vs summary vệ tinh cho `signups`, `orders_submitted`, `matches_recorded`.
- Số deal sắp hết hạn/hết hàng bị ẩn; số click affiliate theo placement.

## Truy vết một event

1. Từ vệ tinh: log server của vệ tinh giữ `event_id` gửi đi (không giữ PII).
2. CMS: tìm trong bảng event thô theo `(service_key, event_id)` → xem `received_at`, `occurred_at`,
   cờ `clock_skew`, cờ nguồn.
3. Tổng hợp/dashboard: đối chiếu event nằm trong nhóm nào (production thật hay tách riêng).
4. Nếu là click affiliate: `/go/deal/{deal_id}` → bản ghi `affiliate_click` → `cart_id`,
   `placement_code`, `product_id`, đích chuyển hướng (không log query chứa dữ liệu cá nhân).

## Hiện trạng (2026-12-18, sau deploy giai đoạn 1–2)

- CMS có `/healthz`, `/readyz`, `/api/health` (format riêng legacy; chưa theo schema `hlcp/1`) và
  `service_health_v1` theo dõi health legacy của `bds`/`varena`.
- Code giai đoạn 1 đã deploy production ngày 2026-12-18: migration `0003_hlcp_ingestion` đã chạy
  (alembic head `0003_hlcp_ingestion`), tạo cột `event_id`/`received_at`/`environment`/
  `event_source`/`clock_skew`/`is_internal`/`is_smoke`/`payload_hash` trên `analytics.events` và các
  bảng `hlcp_rollups`, `service_manifests`, `service_health_samples`, `hlcp_nonces`,
  `service_site_keys`. JSON Schema được deploy kèm tại
  `/var/www/ecosystem-cms/docs/contracts/hlcp-v1/schemas` (runtime đọc trực tiếp; thiếu thư mục này
  gây `500` khi validate payload — đã xử lý trong ngày deploy). Response ingestion có `duplicate` /
  `409 conflict_duplicate`. Đã xác minh production: schema/catalog từ chối payload sai (`422`),
  origin sai (`403`), thiếu public key (`401`), CORS preflight `204`; probe không ghi event nào
  (tổng event vẫn 103, không có `event_id` thử nghiệm).
- Chưa có dashboard/metric chuyên biệt cho tỉ lệ reject/duplicate, p95 latency hay clock skew; chưa
  bấm probe manifest/health thật trên production nên bảng `service_manifests`/
  `service_health_samples` chưa có mẫu.
- Xem [current-state-audit.md](../implementation/current-state-audit.md).
