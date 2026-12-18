# Event Ingestion API

Endpoint do **CMS** cung cấp để nhận analytics event từ mọi vệ tinh. Đặc tả:
[openapi.yaml](openapi.yaml) (`ingestEvent`, `ingestEventBatch`). Payload:
[schemas/analytics-event.schema.json](schemas/analytics-event.schema.json),
[schemas/analytics-event-batch.schema.json](schemas/analytics-event-batch.schema.json).

## Endpoint chuẩn

| Method & path | Body | Thành công | Ghi chú |
| --- | --- | --- | --- |
| `POST /api/v1/analytics/events` | Một event envelope | `202` `EventAck` | `status`: `accepted` hoặc `duplicate` |
| `POST /api/v1/analytics/events/batch` | `{protocol, events[]}` tối đa 50 | `202` `BatchAck` | Kết quả theo từng `event_id` |

Response thành công trả trực tiếp (không bọc `data`):

```json
{
  "protocol": "hlcp/1",
  "event_id": "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c01",
  "status": "accepted",
  "received_at": "2026-12-17T13:54:01Z"
}
```

Batch trả `{protocol, results: [{event_id, status, error_code?}], accepted, duplicate, rejected}`.
Event lỗi schema bị `rejected` với `error_code`, các event hợp lệ khác trong batch vẫn được nhận.
Batch sai cấu trúc (thiếu `protocol`, vượt 50 event, không phải JSON) trả lỗi envelope chuẩn.

## Xác thực

Hai luồng, cùng endpoint:

### 1. Browser (public site key)

- Header `X-HLCP-Public-Key: <site key của service_key>` + `Origin` của trang.
- CMS kiểm tra:
  - site key thuộc dịch vụ và `service_key` trong từng event khớp site key;
  - `Origin` nằm trong allowlist của dịch vụ (origin lạ trả `403 origin_not_allowed`);
  - schema từng event (kiểm tra đủ trường, không trường lạ, kích thước);
  - rate limit theo IP thật đằng sau proxy (dùng cấu hình số hop proxy tin cậy, không tin mù quáng
    `X-Forwarded-For` đầu tiên);
  - chống spam/bot: rate limit theo site key + IP, phát hiện tần suất bất thường, từ chối
    `event_source=server` khi chỉ có public key (trả `403`).
- Public key **không phải bí mật** và **không chứng minh event là thật**; nó chỉ định danh nguồn và
  kích hoạt các lớp kiểm tra trên.

### 2. Server vệ tinh (service key + HMAC)

Bắt buộc với event quan trọng (`signup`, `lead_submit`, `club_create`, `match_record`,
`tournament_create`, `order_submit`, `affiliate_click`) và khuyến nghị cho mọi event do server gửi.

Header:

| Header | Nội dung |
| --- | --- |
| `X-HLCP-Service-Key` | service key của vệ tinh |
| `X-HLCP-Timestamp` | ISO-8601 UTC, lệch quá 300 giây bị từ chối |
| `X-HLCP-Nonce` | chuỗi ngẫu nhiên 8–128 ký tự, dùng một lần (chống replay) |
| `X-HLCP-Signature` | `v1=<hex>` của HMAC-SHA256(secret, `{timestamp}.{method}.{path}.{sha256(body)}`) |

Secret riêng từng dịch vụ lưu ở biến môi trường/secret manager phía server, không nhúng frontend,
không commit, không in log/docs. Sai chữ ký trả `401 unauthorized`; service key gửi event của
`service_key` khác trả `403 forbidden`.

## Chống trùng, retry, thứ tự

- `event_id` (UUID v4) là khóa chống trùng. Gửi lại cùng `event_id` + cùng nội dung trả `duplicate`
  (202) — retry an toàn. Cùng `event_id` nhưng nội dung khác trả `409 conflict_duplicate`.
- Client retry khi lỗi mạng/5xx/429 với backoff có jitter (tối đa 3 lần, cách nhau 2s/4s/8s), luôn
  giữ nguyên `event_id`. Không retry 4xx trừ 429.
- Thứ tự không được đảm bảo; mọi phân tích dùng mốc thời gian (`received_at`, `occurred_at`).
- SDK giữ hàng đợi offline ngắn (tối đa 20 event hoặc 5 phút), bỏ event cũ khi đầy; không chặn giao
  diện. Browser dùng `navigator.sendBeacon` hoặc `fetch` với `keepalive`.

## Giới hạn

| Giới hạn | Giá trị |
| --- | --- |
| Kích thước một event | 8 KB |
| Batch | 1–50 event, tối đa 256 KB |
| Rate limit browser | đề xuất 120 request/phút/IP và 600 event/phút/IP cho production; chỉnh theo số liệu |
| Rate limit server | theo service key, đề xuất 600 event/phút/dịch vụ |
| Timeout xử lý | 2 giây phía CMS cho một request |

Khi vượt rate limit trả `429 rate_limited` kèm `Retry-After`.

## Lưu trữ và truy vết

- Bảng event thô: một dòng mỗi event (giữ `received_at`, `occurred_at`, `event_id` unique theo
  `(service_key, event_id)`, `environment`, `event_name`, `object_type`, `object_id`, `page_path`,
  attribution, device, metadata, `ip_hash`, cờ `clock_skew`, cờ nguồn `is_internal/smoke`).
- Bảng tổng hợp theo phút/giờ/ngày cho dashboard (giai đoạn sau, không chặn nhận event).
- Chính sách lưu trữ: event thô giữ tối thiểu 13 tháng, tổng hợp giữ tối thiểu 25 tháng; xóa dữ liệu
  cũ theo job định kỳ có ghi log số lượng (xem `docs/refactor/DATA-RETENTION-POLICY.md`).
- Truy vết một event: `event_id` → bản ghi thô (kèm `received_at`) → bảng tổng hợp/dashboard; log
  request dùng `X-Request-Id` và không ghi payload chứa PII.

## Dashboard phân biệt nguồn

Dashboard/API đọc event phải tách rõ: `real` (production, không phải seed/smoke/staging), `demo`
(dữ liệu mẫu), `smoke` (kiểm thử), `staging` (host staging), `not_connected`. Không cộng các nhóm
này vào cùng một con số "thật". Số `affiliate_click` lấy từ CMS; lượt xem/click/CTA lấy từ CMS
events; đăng ký/trận/đơn lấy từ summary vệ tinh (xem [summary.md](summary.md)).

## Legacy adapter (chạy song song, chưa gỡ)

Các endpoint cũ của CMS vẫn hoạt động cho client hiện tại:

| Legacy | Format hiện tại | Adapter hlcp/1 |
| --- | --- | --- |
| `POST /api/public/events` | Body cũ, bọc `{status, data}`, không `event_id` | Ghi vào cùng service layer, sinh/để trống `event_id` theo quy tắc; response cũ giữ nguyên |
| `POST /api/public/events/batch` | `{events:[...]}` tối đa 50, response cũ | Tương tự |
| Legacy error | `{"status":"error","message":...}` | Endpoint hlcp/1 luôn trả envelope `{"error":{...}}` |

Quy tắc chuyển đổi:

- Client mới chỉ dùng `/api/v1/analytics/events` và `/batch`.
- Event đến từ legacy thiếu `event_id`: lưu `event_id = NULL` (không sinh bịa), không được tính vào
  chống trùng.
- Chỉ gỡ endpoint legacy khi log chứng minh không còn client gọi (tối thiểu 30 ngày) và số liệu đối
  chiếu khớp giữa legacy và chuẩn.

## Hiện trạng (2026-12-17, sau giai đoạn 1)

- CMS đã có code + test cho `POST /api/v1/analytics/events` và `/batch` theo `hlcp/1`: kiểm tra
  schema/catalog, chống trùng theo `(service_key, event_id)` (`duplicate` / `409
  conflict_duplicate`), lưu thêm `received_at`, `event_id`, `environment`, `event_source`,
  `clock_skew`, `is_internal`, `is_smoke`, `payload_hash` trên `analytics.events`.
- Auth đã có: public site key dạng `hlcp_<service>_public` + allowlist `Origin` (bảng
  `service_site_keys`, env `HLCP_ALLOWED_ORIGINS_<SERVICE>` / `HLCP_ALLOWED_ORIGINS`, cộng URL/domain
  dịch vụ), rate limit theo IP thật sau proxy dùng `rate_limit.client_ip` (`trust_proxy_hops`); server
  event dùng service key + HMAC (`HLCP_<SERVICE>_HMAC_SECRET`), timestamp trong cửa sổ 300 giây,
  nonce chống replay (`hlcp_nonces`). Metadata theo allowlist catalog; PII bị loại/từ chối ở
  ingestion.
- Legacy `/api/public/events` và `/batch` giữ nguyên format/response, ghi cùng bảng với
  `event_id = NULL`; `_client_ip` của router legacy đã thống nhất dùng `rate_limit.client_ip`.
- Migration `0003_hlcp_ingestion` đã chạy production ngày 2026-12-18 (alembic head
  `0003_hlcp_ingestion`; 6 bảng/cột HLCP và 6 site key `hlcp_<service>_public` đã tạo); code giai
  đoạn 1–2 đã deploy production cùng ngày; JSON Schema runtime được deploy tại
  `/var/www/ecosystem-cms/docs/contracts/hlcp-v1/schemas`.
- Đã kiểm chứng production (không ghi event nào vào DB, tổng event vẫn 103 và 0 bản ghi cho các
  `event_id` thử nghiệm): thiếu public key `401`; `Origin` sai `403 origin_not_allowed`; CORS
  preflight cho `https://v-arena.houseandlife.vn` trả `204`; payload `event_name` không đăng ký trả
  `422 unregistered_event`; metadata có key lạ trả `422 invalid_event`; browser gửi
  `event_source=server` trả `403`.
- V-Arena đã deploy frontend dùng SDK (`hlcp_varena_public` có trong bundle) và backend ký HMAC
  event server; BĐS đã deploy adapter relay server-side. Tuy nhiên lúc kiểm tra production **chưa
  có event chuẩn mới nào được ghi nhận từ V-Arena/BĐS** (tổng event vẫn là 103 event legacy) — cần
  theo dõi traffic thật/browser sau deploy; chưa kết luận luồng end-to-end đã chạy thật.
