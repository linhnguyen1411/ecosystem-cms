# HLCP v1 — House & Life Communication Protocol `hlcp/1`

`hlcp/1` là bộ hợp đồng giao tiếp chung giữa CMS chung House & Life và mọi trang vệ tinh:
landing House & Life, BĐS (`bds`), V-Arena (`varena`), IQ Kids (`iqkids`), Nông Sản Xanh (`nongsan`),
Giải trí (`giaitri`) và các vệ tinh tương lai.

## Nguồn sự thật máy kiểm tra

| Tài nguyên | File | Vai trò |
| --- | --- | --- |
| Manifest | [schemas/service-manifest.schema.json](schemas/service-manifest.schema.json) | JSON Schema payload `GET /.well-known/house-life-service.json` |
| Health | [schemas/health.schema.json](schemas/health.schema.json) | JSON Schema payload `GET /api/health` |
| Summary | [schemas/summary.schema.json](schemas/summary.schema.json) | JSON Schema payload `GET /api/cms/summary` |
| Event | [schemas/analytics-event.schema.json](schemas/analytics-event.schema.json) | JSON Schema một sự kiện |
| Batch | [schemas/analytics-event-batch.schema.json](schemas/analytics-event-batch.schema.json) | JSON Schema batch tối đa 50 sự kiện |
| Placement | [schemas/affiliate-placement.schema.json](schemas/affiliate-placement.schema.json) | JSON Schema payload placement affiliate |
| Config | [schemas/service-config.schema.json](schemas/service-config.schema.json) | JSON Schema config/feature flag |
| Error | [schemas/error.schema.json](schemas/error.schema.json) | JSON Schema envelope lỗi |
| HTTP API | [openapi.yaml](openapi.yaml) | OpenAPI 3.1.0 các endpoint chuẩn |
| Ví dụ | [examples/](examples/) | 8 payload thật-schema dùng cho tài liệu và contract test |

Mọi file ví dụ trong `examples/` phải validate được với `analytics-event.schema.json`; contract test
kiểm tra điều này cùng với toàn bộ `$ref` của OpenAPI.

## Endpoint chuẩn

| Bên cung cấp | Method & path | Payload | Giải thích |
| --- | --- | --- | --- |
| Vệ tinh | `GET /.well-known/house-life-service.json` | manifest schema | [manifest.md](manifest.md) |
| Vệ tinh | `GET /api/health` | health schema | [health.md](health.md) |
| Vệ tinh | `GET /api/cms/summary?from=&to=` | summary schema | [summary.md](summary.md) |
| CMS | `POST /api/v1/analytics/events` | event schema | [event-ingestion-api.md](event-ingestion-api.md) |
| CMS | `POST /api/v1/analytics/events/batch` | batch schema | [event-ingestion-api.md](event-ingestion-api.md) |
| CMS | `GET /api/v1/affiliate/placements/{placement_code}` | placement schema | [affiliate-placements.md](affiliate-placements.md) |
| CMS | `GET /go/deal/{deal_id}?placement=...` | HTTP 302 | [affiliate-placements.md](affiliate-placements.md) |
| CMS | `GET /api/v1/config/{service_key}` | config schema | [config-feature-flags.md](config-feature-flags.md) |

Response của endpoint hlcp/1 trả **payload trực tiếp** đúng schema, không bọc `data`. Endpoint legacy
của CMS (`/api/public/events`, `/api/public/satellites/{service_key}/config`,
`/api/public/affiliate/placements/{placement_code}`) giữ format cũ như adapter chạy song song trong
giai đoạn chuyển đổi; xem [event-ingestion-api.md](event-ingestion-api.md) và
[config-feature-flags.md](config-feature-flags.md).

## Xác thực

| Loại request | Cơ chế | Header |
| --- | --- | --- |
| Browser gửi event / đọc placement, config | Public site key + allowlist `Origin` + rate limit | `X-HLCP-Public-Key` |
| Server vệ tinh gửi event quan trọng / đọc summary | Service key + HMAC-SHA256 + timestamp + nonce | `X-HLCP-Service-Key`, `X-HLCP-Timestamp`, `X-HLCP-Nonce`, `X-HLCP-Signature` |
| CMS đọc summary vệ tinh | Chữ ký service-to-service (HMAC) | như trên |

Chuỗi ký: `{timestamp}.{method}.{path}.{sha256(body)}`, header `X-HLCP-Signature: v1=<hex>`.
Chi tiết và quy tắc bảo mật ở [security-privacy.md](../../architecture/security-privacy.md).

Public site key **không phải bí mật** và không chứng minh event là thật. Sự kiện quan trọng
(`signup`, `lead_submit`, `club_create`, `match_record`, `tournament_create`, `order_submit`,
`affiliate_click`) bắt buộc gửi từ server bằng HMAC.

## Thời gian và chống trùng

- `event_id` (UUID v4) là khóa chống trùng/idempotency cho event mới. Event cũ chưa có `event_id`
  được để trống, không bịa lịch sử.
- CMS lưu `received_at` là mốc thời gian chính cho dashboard; `occurred_at` dùng để phân tích và bị
  gắn cờ khi lệch với `received_at` quá 5 phút.
- Gửi lại cùng `event_id` và cùng payload trả `duplicate` (an toàn khi retry); cùng `event_id` nhưng
  payload khác trả lỗi `conflict_duplicate`.

## Versioning

Version nằm trong trường `protocol` (`hlcp/1`) và path API (`/api/v1/...`). Thay đổi phá vỡ tương
thích tăng major version (`hlcp/2`, `/api/v2/...`) và tuân theo
[versioning-deprecation.md](../../architecture/versioning-deprecation.md). Chi tiết lỗi ở
[errors.md](errors.md).

## Các tài liệu trong thư mục này

- [manifest.md](manifest.md) — manifest, đăng ký dịch vụ, xử lý manifest lỗi/hết hạn
- [health.md](health.md) — health probe, ngưỡng cảnh báo
- [summary.md](summary.md) — summary số liệu nghiệp vụ và nguồn số chuẩn
- [analytics-events.md](analytics-events.md) — event envelope, quy tắc event name, metadata, quyền riêng tư
- [event-ingestion-api.md](event-ingestion-api.md) — ingestion API, auth, rate limit, lưu trữ, legacy adapter
- [sdk.md](sdk.md) — SDK/adapter dùng chung JS/TS, Python, game shell
- [affiliate-placements.md](affiliate-placements.md) — placement, giỏ CMS, click tracking
- [config-feature-flags.md](config-feature-flags.md) — config/feature flag, cache, fallback offline
- [errors.md](errors.md) — error envelope, mã lỗi, mapping từ legacy
