# Kiến trúc giao tiếp CMS ↔ vệ tinh

Tài liệu này là điểm vào bắt buộc cho mọi thay đổi CMS hoặc trang vệ tinh. Hợp đồng chi tiết:
[HLCP v1 README](../contracts/hlcp-v1/README.md).

## Sơ đồ tổng thể

### Luồng người dùng → analytics

```
Người dùng
  → Website vệ tinh (browser)
  → SDK/adapter dùng chung (hlcp/1)
  → CMS Event Ingestion API (POST /api/v1/analytics/events, /batch)
  → Bảng event thô + bảng tổng hợp trong CMS
  → Dashboard CMS
```

Với sự kiện quan trọng (đăng ký, gửi form, tạo câu lạc bộ, ghi trận, đặt hàng):

```
Người dùng → Website vệ tinh → Backend vệ tinh xử lý nghiệp vụ
  → Python client (service key + HMAC) → CMS Event Ingestion API
```

### Luồng CMS → vệ tinh

```
CMS
  → Registry / manifest / health / summary của vệ tinh (CMS chủ động đọc)
  → Config / feature flag / affiliate placement (vệ tinh chủ động đọc từ CMS)
  → Vệ tinh hiển thị deal theo placement_code nhận từ CMS
  → Người dùng bấm → GET /go/deal/{deal_id}?placement=... trên CMS
  → CMS ghi affiliate_click rồi 302 sang nhà bán
```

## Trách nhiệm từng bên

### CMS chung House & Life — phòng điều khiển

- Registry dịch vụ (6 service key), dashboard tổng quan, health probe, analytics tổng hợp.
- Nhận event chuẩn `hlcp/1` từ mọi vệ tinh; chống trùng theo `event_id`; tự ghi `received_at`.
- Kho deal/giỏ hàng/placement affiliate, click tracking `/go/deal/...`.
- Config và feature flag theo dịch vụ.
- Kế hoạch nội dung và báo cáo tổng hợp.
- **Không** chứa chi tiết nghiệp vụ của vệ tinh: xem [data-boundaries.md](data-boundaries.md).

### Vệ tinh — nơi giữ nghiệp vụ chi tiết

- Giữ database, admin, nghiệp vụ chi tiết (lead/CRM/tin đăng/sale/token/VIP của BĐS; câu lạc bộ/quỹ/
  trận của V-Arena; hồ sơ học sinh của IQ Kids; đơn hàng/tồn kho của Nông Sản Xanh; trạng thái game
  của Giải trí).
- Công bố manifest, health, summary theo chuẩn (khi đã triển khai).
- Gửi event bằng SDK/adapter chuẩn; không tự viết envelope/endpoint/auth riêng.
- Hiển thị placement theo mã CMS trả; không hard-code deal.
- **Phải chạy được khi CMS offline, affiliate rỗng hoặc placement bị tắt.**

### Người dùng

- Không phụ thuộc CMS để dùng chức năng chính của vệ tinh.

## Hợp đồng `hlcp/1` tóm tắt

| Phần | Chuẩn | Tài liệu |
| --- | --- | --- |
| Service key | `houseandlife`, `bds`, `varena`, `iqkids`, `nongsan`, `giaitri` (duy nhất, không alias) | [services.md](../registries/services.md) |
| Manifest | `GET /.well-known/house-life-service.json` | [manifest.md](../contracts/hlcp-v1/manifest.md) |
| Health | `GET /api/health` | [health.md](../contracts/hlcp-v1/health.md) |
| Summary | `GET /api/cms/summary?from=&to=` | [summary.md](../contracts/hlcp-v1/summary.md) |
| Event | Envelope duy nhất, `event_id` UUID v4 bắt buộc cho event mới | [analytics-events.md](../contracts/hlcp-v1/analytics-events.md) |
| Ingestion | `POST /api/v1/analytics/events` + `/batch` | [event-ingestion-api.md](../contracts/hlcp-v1/event-ingestion-api.md) |
| SDK | JS/TS browser, Python server, adapter BĐS | [sdk.md](../contracts/hlcp-v1/sdk.md) |
| Placement | `<service_key>:<placement_name>`, click qua CMS | [affiliate-placements.md](../contracts/hlcp-v1/affiliate-placements.md) |
| Config | `GET /api/v1/config/{service_key}`, cache + fallback | [config-feature-flags.md](../contracts/hlcp-v1/config-feature-flags.md) |
| Lỗi | Envelope `{"error":{...}}` | [errors.md](../contracts/hlcp-v1/errors.md) |

## Khác biệt nghiệp vụ được phép

Mọi dịch vụ dùng chung chuẩn. Khác biệt nghiệp vụ **chỉ** nằm trong:

- `event_name` đã đăng ký trong [event-catalog.md](../registries/event-catalog.md);
- `object_type` đã đăng ký trong [object-types.md](../registries/object-types.md);
- `metrics` đã đăng ký trong [metric-catalog.md](../registries/metric-catalog.md);
- `metadata` theo từng event đã đăng ký;
- `placement_code` đã đăng ký trong [placement-catalog.md](../registries/placement-catalog.md).

Không tự chế service key, envelope, endpoint, auth, error format hay SDK riêng. Nếu thiếu thứ gì,
cập nhật chuẩn (docs + schema + catalog + contract test) trước hoặc trong cùng thay đổi.

## Nền tảng kỹ thuật (ưu tiên đơn giản)

- Một VPS, HTTPS JSON API đơn giản: FastAPI + PostgreSQL + React.
- Không dùng Kafka, microservice, Redis hoặc hạ tầng lớn khi chưa có số liệu chứng minh nhu cầu.
- Dashboard cập nhật gần thời gian thực bằng polling 15–30 giây; chỉ dùng SSE/WebSocket khi thật sự
  cần (đã hoãn ở giai đoạn 1).
- Không rebuild trang BĐS đang chạy; BĐS nối bằng adapter/API.

## Legacy adapter và chuyển đổi

Trong giai đoạn chuyển tiếp, CMS giữ các endpoint legacy đang phục vụ V-Arena (và client cũ):

| Legacy | Chuẩn tương lai |
| --- | --- |
| `GET /api/public/satellites/{service_key}/config` | `GET /api/v1/config/{service_key}` |
| `GET /api/public/affiliate/placements/{placement_code}` | `GET /api/v1/affiliate/placements/{placement_code}` |
| `POST /api/public/events`, `/batch` | `POST /api/v1/analytics/events`, `/batch` |

Legacy adapter và endpoint chuẩn dùng cùng service layer; chỉ gỡ legacy khi log chứng minh không còn
client gọi (tối thiểu 30 ngày) và số liệu đối chiếu khớp. Xem
[rollout-rollback.md](../implementation/rollout-rollback.md).

## Phạm vi giai đoạn 1 (đã khóa)

Chỉ khóa: service key, event envelope, ingestion auth, error format, manifest/health/summary,
placement và nguồn số chuẩn.

Hoãn: rollup phức tạp, SSE/WebSocket, iframe game chi tiết, metric riêng của vệ tinh chưa ra mắt,
tổng hợp theo phút/giờ ở mức nâng cao.

## Nguồn số chuẩn

| Nhóm số | Nguồn chuẩn |
| --- | --- |
| View, click, CTA | CMS events (`hlcp/1`) |
| Đăng ký, câu lạc bộ, trận đấu, đơn hàng | Summary vệ tinh (`GET /api/cms/summary`) |
| Affiliate click | CMS (`GET /go/deal/{deal_id}` ghi `affiliate_click`) |
| Hoa hồng | Nhà cung cấp (báo cáo đối tác) |

Analytics riêng của vệ tinh chỉ dùng để đối chiếu, không cộng trùng.

## Trạng thái hiện tại

Xem [current-state-audit.md](../implementation/current-state-audit.md). Tóm tắt (2026-12-18): CMS
đã deploy nền tảng `hlcp/1` production (migration `0003_hlcp_ingestion`, endpoint ingestion/config/
placement chuẩn, client summary + dashboard hai nguồn); V-Arena và BĐS đã công bố manifest,
`/api/health`, `/api/cms/summary` theo `hlcp/1` và gọi được bằng HMAC. Tuy vậy **chưa vệ tinh nào
đạt chuẩn `hlcp/1` đầy đủ**: V-Arena/BĐS khai `data_state: partial`, placement production vẫn tắt,
BĐS dùng adapter relay phía server (browser chưa nhúng SDK), chưa có số liệu đối chiếu thực tế và
chưa quan sát event chuẩn mới nào từ production; House & Life, Nông Sản Xanh/Giải trí chưa
kết nối chuẩn; IQ Kids đã live (2026-12-18) với manifest (`status: live`, `data_state: real`,
`contractVersion: 2026-12-satellite-v1`), `/api/health` và `/api/cms/summary` (yêu cầu HMAC) phản
hồi thật nhưng manifest/health còn định dạng riêng, chưa theo schema `hlcp/1`.
