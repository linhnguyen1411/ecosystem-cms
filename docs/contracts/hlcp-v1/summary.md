# Summary — `GET /api/cms/summary?from=YYYY-MM-DD&to=YYYY-MM-DD`

Endpoint do **vệ tinh** cung cấp cho CMS đọc số liệu nghiệp vụ tổng hợp. Schema:
[schemas/summary.schema.json](schemas/summary.schema.json). OpenAPI: `getSummary`.

## Payload

Trường bắt buộc: `protocol` (`hlcp/1`), `service_key`, `period_from`, `period_to`, `timezone`
(mặc định `Asia/Ho_Chi_Minh`), `data_state` (`real`/`partial`/`demo`/`not_connected`), `updated_at`,
`metrics`.

`metrics` bắt buộc có đủ 6 metric dùng chung:

| Metric | Ý nghĩa chung | Đơn vị |
| --- | --- | --- |
| `visits` | Số phiên truy cập | lượt |
| `page_views` | Số lượt xem trang | lượt |
| `signups` | Số đăng ký mới hoàn tất | người |
| `active_users` | Số người dùng hoạt động trong kỳ | người |
| `conversions` | Số chuyển đổi nghiệp vụ chính của dịch vụ | lượt |
| `affiliate_clicks` | Số click affiliate của dịch vụ (nguồn CMS có thể đối chiếu) | lượt |

Giá trị metric là số nguyên không âm hoặc `null`. **`null` nghĩa là dịch vụ chưa đo được/không áp
dụng metric đó, khác với `0` là có đo và bằng không.**

Metric riêng ngoài 6 metric chung phải đăng ký trong
[metric-catalog.md](../../registries/metric-catalog.md) (định nghĩa, đơn vị, nguồn, cách tính, dịch
vụ áp dụng) trước khi trả về.

Ví dụ:

```json
{
  "protocol": "hlcp/1",
  "service_key": "varena",
  "period_from": "2026-12-01",
  "period_to": "2026-12-17",
  "timezone": "Asia/Ho_Chi_Minh",
  "data_state": "partial",
  "updated_at": "2026-12-17T20:54:00+07:00",
  "metrics": {
    "visits": 120,
    "page_views": 430,
    "signups": 18,
    "active_users": 64,
    "conversions": 12,
    "affiliate_clicks": null
  }
}
```

## Xác thực và quy tắc gọi

- CMS gọi endpoint bằng chữ ký service-to-service (`X-HLCP-Service-Key`, `X-HLCP-Timestamp`,
  `X-HLCP-Nonce`, `X-HLCP-Signature`); xem
  [security-privacy.md](../../architecture/security-privacy.md).
- `from`/`to` bắt buộc, `to >= from`, tối đa 366 ngày, theo múi giờ ghi trong response.
- Timeout phía CMS 5 giây; lỗi/timeout không được xóa số liệu đã lưu trước đó — CMS giữ bản gần nhất
  và đánh dấu `stale`.
- **CMS không chọc thẳng database nghiệp vụ của vệ tinh** để lấy summary nếu chưa có hợp đồng riêng
  được duyệt. Adapter chỉ-đọc hiện có cho BĐS (`BDS_SOURCE_URL`) là công cụ đối chiếu tạm, không
  phải kiến trúc chính và không được nối vào dashboard như nguồn chuẩn.

## Nguồn số chuẩn theo nhóm số liệu

| Nhóm số liệu | Nguồn chuẩn | Analytics riêng của vệ tinh |
| --- | --- | --- |
| Lượt xem, click, CTA | CMS events (`hlcp/1` ingestion) | Chỉ để đối chiếu, không cộng trùng |
| Đăng ký, câu lạc bộ, trận đấu, đơn hàng | Summary vệ tinh (`GET /api/cms/summary`) | Chỉ để đối chiếu |
| Affiliate click | CMS events (`affiliate_click` do `/go/deal/{deal_id}` ghi) | Chỉ để đối chiếu |
| Hoa hồng | Nhà cung cấp (Shopee/AccessTrade hoặc nguồn đối tác) | Không lấy từ analytics |

Nếu số CMS và số summary lệch nhau, dashboard hiển thị cả hai kèm nhãn nguồn; không tự chọn một
bên để che lệch.

## Ranh giới dữ liệu

Summary chỉ chứa số tổng hợp. Không trả danh sách lead, tên/số điện thoại khách, hồ sơ trẻ, chi tiết
đơn hàng, danh sách thành viên hoặc trạng thái trận/game chi tiết. Xem
[data-boundaries.md](../../architecture/data-boundaries.md).

## Hiện trạng (2026-12-18, sau deploy giai đoạn 1–2)

- CMS đã có code + test bảng tổng hợp `hlcp_rollups` theo giờ/ngày cho 6 metric chung +
  `affiliate_click` (chỉ tính event provenance `real` ở production) và hàm tạo payload summary hợp
  schema (`data_state` `real`/`not_connected`, metric chưa đo trả `null`).
- CMS đã có client gọi `GET /api/cms/summary` (`backend/app/services/hlcp_summary.py`) và deploy
  production: ký HMAC caller `houseandlife`, timeout 5 giây, cache 60 giây, giữ bản gốc gần nhất và
  đánh dấu `stale`/`cached` khi lỗi/timeout, kiểm schema + `service_key`/kỳ + metric có trong
  [metric-catalog.md](../../registries/metric-catalog.md) trước khi chấp nhận. Dashboard `service_cms`
  trả `sources.cms_events`, `sources.satellite_summary`, `reconciliation` (đối chiếu `visits`,
  `page_views`, `affiliate_clicks` khi summary trả số) và hiển thị cả hai nguồn kèm nhãn, không che
  lệch; `data_status` có thêm `partial` khi chỉ một phần nguồn đã nối.
- V-Arena và BĐS đã deploy `GET /api/cms/summary` production. Đã gọi thử có chữ ký HMAC caller
  `houseandlife` cho kỳ `2026-12-01` → `2026-12-18`: cả hai trả `200` đúng schema; chữ ký sai trả
  `401`. V-Arena: `data_state: real`, `visits`/`page_views`/`active_users` `null`, `signups` 0,
  `conversions` 0, `affiliate_clicks` 0, `clubs_created` 0, `matches_recorded` 0,
  `tournaments_created` 0. BĐS: `data_state: real`, `visits` 2, `page_views` 31, `conversions` 0,
  `leads_submitted` 0, `signups`/`active_users`/`affiliate_clicks` `null`. Đây là số thật theo kỳ,
  chưa phải đối chiếu hoàn tất: CMS chưa có event chuẩn mới từ hai vệ tinh tại thời điểm kiểm tra
  (tổng event CMS vẫn 103 legacy) nên `reconciliation` thực tế chưa có cặp số để so.
- Migration `0003_hlcp_ingestion` đã chạy production ngày 2026-12-18; code giai đoạn 1–2 đã deploy
  production. Manifest hai vệ tinh khai `data_state: partial`.
- CMS vẫn có endpoint nội bộ `/api/house-and-life/summary` cho landing House & Life (format khác);
  BĐS có `/api/analytics/overview` yêu cầu token owner (không dùng token owner cho CMS — hướng đã
  chốt là summary service-to-service).
