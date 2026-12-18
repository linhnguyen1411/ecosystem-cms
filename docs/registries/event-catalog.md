# Event catalog

Danh mục event chuẩn của `hlcp/1`. Tên event dùng snake_case, thuộc cột `event_name`. Event mới phải
được thêm vào bảng này (và khai trong manifest dịch vụ) trước khi gửi. Event đã có dữ liệu không
đổi nghĩa; khi bỏ thì chuyển `deprecated`, không tái sử dụng mã.

Quy ước metadata: chỉ khóa nêu ở cột "Metadata"; cấm tên, số điện thoại, email, CCCD, địa chỉ chi
tiết, nội dung tin nhắn, tên/ngày sinh trẻ, URL đầy đủ có query định danh.

| event_name | Dịch vụ áp dụng | source | object.type | Metadata bắt buộc | Metadata tùy chọn | Ví dụ | Trạng thái |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `page_view` | tất cả | browser | `page` (không bắt buộc object) | — | `referrer_host` nằm ở `page` | [bds-listing-view.json](../contracts/hlcp-v1/examples/bds-listing-view.json) (cấu trúc envelope) | active |
| `listing_view` | `bds` | browser | `listing` | — | `price_vnd`, `property_type`, `area_m2` | [bds-listing-view.json](../contracts/hlcp-v1/examples/bds-listing-view.json) | active |
| `article_view` | `houseandlife`, `bds`, `iqkids`, `nongsan`, `giaitri` | browser | `article` | — | `category` | — | active |
| `tool_view` | `bds`, `varena`, `nongsan`, `giaitri`, `iqkids` | browser | `tool` | — | `tool_name` | — | active |
| `cta_click` | tất cả | browser | `page` hoặc đối tượng | `cta_position` | `cta_label`, `target_kind` | — | active |
| `cta_impression` | tất cả | browser | `page` hoặc đối tượng | `cta_position` | `cta_label` | — | active |
| `exit_intent_impression` | `bds` | browser | `page` | — | `variant` | — | active |
| `call_click` | `bds`, `varena`, `nongsan` | browser | `listing`/`page` | — | `action_position` | [bds-call-click.json](../contracts/hlcp-v1/examples/bds-call-click.json) | active |
| `zalo_click` | `bds`, `houseandlife` | browser | `listing`/`page` | — | `action_position` | — | active |
| `map_click` | `bds`, `nongsan` | browser | `listing`/`page` | — | `action_position` | — | active |
| `tool_use` | `bds`, `varena`, `nongsan`, `giaitri` | browser | `tool` | `tool_name` | `result_kind` | — | active |
| `search` | `bds`, `nongsan`, `giaitri` | browser | — | — | `query_length`, `result_count`, `category` (không gửi chuỗi truy vấn tự do) | — | active |
| `filter_apply` | `bds`, `nongsan`, `giaitri` | browser | — | `filter_key` | `filter_value_kind` (không gửi giá trị tự do) | — | active |
| `signup` | `varena`, `iqkids`, `houseandlife`, `nongsan`, `giaitri`, `bds` | server | `user` hoặc `account` | `signup_channel` | `role`, `audience`, `age_band` | [varena-signup.json](../contracts/hlcp-v1/examples/varena-signup.json), [iqkids-parent-signup.json](../contracts/hlcp-v1/examples/iqkids-parent-signup.json) | active |
| `lead_submit` | `bds`, `houseandlife` | server | `lead` | `lead_type`, `form_location` | `need_group` | — | active |
| `club_create` | `varena` | server | `club` | `sport` | `visibility` | — | active |
| `match_record` | `varena` | server | `match` | `club_id`, `sport`, `result_side` | `format` | [varena-match-record.json](../contracts/hlcp-v1/examples/varena-match-record.json) | active |
| `tournament_create` | `varena` | server | `tournament` | `sport` | `format`, `participant_target` | — | active |
| `game_start` | `giaitri` | browser | `game` | `game_id` | `level` | — | active |
| `game_complete` | `giaitri` | browser | `game` | `game_id`, `completed` | `duration_seconds`, `level`, `score_band` | [giaitri-game-complete.json](../contracts/hlcp-v1/examples/giaitri-game-complete.json) | active |
| `order_submit` | `nongsan` | server | `order` | `item_count`, `order_value_vnd`, `payment_method` | `delivery_region` (tỉnh, không địa chỉ chi tiết) | [nongsan-order-submit.json](../contracts/hlcp-v1/examples/nongsan-order-submit.json) | active |
| `affiliate_impression` | tất cả có placement | browser | `product` hoặc `deal` | `placement_code` | `cart_id`, `position` | — | active |
| `affiliate_click` | tất cả có placement | server | `deal` | `placement_code` | `cart_id`, `product_id`, `source` | [affiliate-click.json](../contracts/hlcp-v1/examples/affiliate-click.json) | active |

## Event cũ của BĐS và mapping

Các tên cũ dưới đây **không dùng cho event mới** và không nằm trong catalog active; chúng chỉ còn
trong dữ liệu lịch sử của BĐS và được map khi đối chiếu/hiển thị:

| Tên cũ (BĐS) | Map sang |
| --- | --- |
| `property_view` | `listing_view` |
| `menu_click`, `post_listing_click` | `cta_click` |
| `popup_shown` | `cta_impression` |
| `exit_intent_shown` | `exit_intent_impression` |
| `utility_view` | `tool_view` |
| `utility_use` | `tool_use` |

Trạng thái lịch sử của BĐS: `property_view` 23, `menu_click` 23, `popup_shown` 22,
`exit_intent_shown` 10, `utility_view` 8, `utility_use` 6, `post_listing_click` 1 (tổng 93 event
2026-12-15 → 2026-12-17, trong DB analytics riêng của BĐS). Không bịa `event_id` cho số liệu này.

## Hiện trạng gửi event giai đoạn 2 (đã deploy production 2026-12-18)

- **V-Arena**: browser dùng SDK `hlcp/1` chung (public key `hlcp_varena_public`, Origin allowlist)
  cho event trong manifest (`page_view`, `cta_click`, `tool_view`, `tool_use`); event server
  `signup`, `club_create`, `match_record`, `tournament_create` gửi bằng HMAC service-to-service.
  Frontend đã build với `VITE_HLCP_CMS_URL`/`VITE_HLCP_PUBLIC_KEY` và deploy, backend đã cấu hình
  secret HMAC. Tại thời điểm kiểm tra production, CMS chưa ghi nhận event chuẩn mới nào từ V-Arena
  (tổng event vẫn 103 legacy) — cần theo dõi traffic thật sau deploy, chưa kết luận end-to-end.
- **BĐS**: adapter server-side relay event từ endpoint legacy công khai của BĐS
  (`/api/public/events`, `/batch`, `/api/public/leads/event`, `/api/public/track-view`,
  `/api/public/leads`, `/api/public/contact`) sang envelope chuẩn bằng public key
  `hlcp_bds_public` + Origin `https://bdsnamdanang.vn`; `lead_submit` gửi bằng HMAC. Mapping tên
  cũ: `property_view` → `listing_view`, `menu_click`/`post_listing_click` → `cta_click`,
  `popup_shown` → `cta_impression`, `exit_intent_shown` → `exit_intent_impression`, `utility_view`
  → `tool_view`, `utility_use` → `tool_use`; các event `page_view`, `article_view`, `call_click`,
  `zalo_click`, `map_click`, `search` giữ tên chuẩn khi payload legacy tương ứng hợp lệ. Event
  legacy không map được sang catalog bị bỏ qua, không bịa envelope. Browser BĐS chưa nhúng SDK
  chuẩn trực tiếp; adapter là cầu nối API-first, không sửa giao diện nghiệp vụ BĐS. Adapter đã
  deploy production; tại thời điểm kiểm tra CMS chưa nhận event chuẩn nào từ BĐS (tổng event vẫn
  103 legacy) — cần xác minh với traffic thật.
- Không bịa lịch sử: 93 event cũ của BĐS không được gán `event_id`/backfill sang bảng CMS.

## Quy tắc thêm event mới

1. Thêm dòng vào bảng này với định nghĩa, metadata bắt buộc/tùy chọn/cấm.
2. Khai `event_name` trong `analytics_events` của manifest dịch vụ.
3. Thêm contract test (event mẫu validate schema; kiểm tra catalog khớp manifest).
4. Cập nhật tài liệu này và schema nếu cần (chỉ sửa trong cùng thay đổi).
