# Analytics events — envelope thống nhất

Mọi click, lượt xem và sự kiện nghiệp vụ từ mọi trang vệ tinh dùng **một envelope duy nhất**:
[schemas/analytics-event.schema.json](schemas/analytics-event.schema.json). Batch dùng
[schemas/analytics-event-batch.schema.json](schemas/analytics-event-batch.schema.json). Ví dụ trong
[examples/](examples/).

## Trường envelope

| Trường | Bắt buộc | Quy tắc |
| --- | --- | --- |
| `protocol` | có | Luôn là `hlcp/1` |
| `event_id` | có | UUID v4 chữ thường; khóa chống trùng/idempotency |
| `service_key` | có | Một trong 6 mã đã đăng ký |
| `environment` | có | `production`, `staging`, `development`, `test` |
| `event_name` | có | snake_case, thuộc [event-catalog.md](../../registries/event-catalog.md) |
| `event_source` | có | `browser` hoặc `server` |
| `occurred_at` | có | ISO-8601 có múi giờ; thời điểm sự kiện xảy ra |
| `anonymous_id` | không | Mã ẩn danh ổn định, tối đa 128 ký tự; không phải PII |
| `session_id` | không | Mã phiên ẩn danh, tối đa 128 ký tự |
| `page` | không | Object `{host, path, title, referrer_host}`; `path` bắt buộc nếu có `page` |
| `object` | không | `{type, id}` — `type` thuộc [object-types.md](../../registries/object-types.md), `id` là mã phía vệ tinh không chứa PII |
| `attribution` | không | `{source, medium, campaign, content, term}` tách riêng khỏi `host`/`referrer_host` |
| `device` | không | `{class, browser_family, os_family}`; `class`: `desktop`/`mobile`/`tablet`/`other`/`unknown` |
| `metadata` | không | Tối đa 40 khóa snake_case, giá trị vô hướng (string/number/boolean/null) |

`additionalProperties` bị cấm ở mọi cấp: trường lạ làm event bị từ chối. CMS tự ghi thêm
`received_at` (thời gian nhận) và `ip_hash` ở phía server, client không gửi.

## Quy tắc bắt buộc

1. **event_name**: snake_case, phải có trong event catalog hoặc được đăng ký trong manifest cùng lúc
   với cập nhật catalog. Không tự chế tên mới tại client.
2. **event_id duy nhất**: mỗi event mới có UUID v4 do SDK sinh. Event cũ trong DB thiếu `event_id`
   được để trống (`NULL`), không bịa lịch sử, không backfill.
3. **event_source**:
   - `browser`: `page_view`, `listing_view`, `article_view`, `tool_view`, `cta_click`, `cta_impression`,
     `exit_intent_impression`, `call_click`, `zalo_click`, `map_click`, `tool_use`, `search`,
     `filter_apply`, `game_start`, `game_complete`, `affiliate_impression`.
   - `server` (bắt buộc với event quan trọng, gửi bằng HMAC): `signup`, `lead_submit`, `club_create`,
     `match_record`, `tournament_create`, `order_submit`, `affiliate_click`.
4. **Không gửi PII vào analytics**: không tên, số điện thoại, email, CCCD, địa chỉ chi tiết, nội
   dung tin nhắn, mã hồ sơ học sinh, hay bất kỳ dữ liệu trẻ em nào. IQ Kids chỉ gửi sự kiện phụ
   huynh cần thiết và dữ liệu tổng hợp (ví dụ `age_band`, không gửi tên/ngày sinh của trẻ).
5. **Loại traffic không thật**: bot, smoke, seed, staging, traffic nội bộ bị loại khỏi số thật bằng
   `environment` + dấu vết nguồn (xem dưới) và báo cáo riêng nếu cần; không trộn vào số production.
6. **Thời gian**: client gửi `occurred_at` có múi giờ; CMS lưu `received_at` UTC và dùng làm mốc
   chính trên dashboard. Nếu `|received_at - occurred_at| > 5 phút`, CMS gắn cờ `clock_skew` để
   điều tra, không tự sửa thời gian.
7. **Chuẩn hóa attribution**: `source`/`medium` lowercase (ví dụ `facebook`, `social`, `google`,
   `organic`, `referral`, `houseandlife`); `campaign` giữ nguyên slug đã đăng ký. Host hiện tại đặt
   ở `page.host` (ví dụ `bdsnamdanang.vn`); host cũ `bdsdanang.site` chỉ là một giá trị `page.host`,
   không phải kênh phân phối.
8. **Metadata theo từng event**: chỉ các khóa đã đăng ký trong event catalog; giá trị không chứa
   chuỗi tự do dài, URL có query định danh, hay dữ liệu cá nhân.

## Map event cũ của BĐS sang chuẩn

| Event cũ (BĐS) | Event chuẩn tương ứng |
| --- | --- |
| `property_view` | `listing_view` |
| `menu_click`, `post_listing_click` | `cta_click` |
| `popup_shown` | `cta_impression` |
| `exit_intent_shown` | `exit_intent_impression` |
| `utility_view` | `tool_view` |
| `utility_use` | `tool_use` |

Mapping này áp dụng cho adapter/phiên bản gửi mới của BĐS; event lịch sử đã ghi bằng tên cũ không
bị đổi tên trong DB, chỉ được map khi hiển thị/đối chiếu. Host, source, medium, campaign tách riêng
như bảng trên.

## Ví dụ

- [bds-listing-view.json](examples/bds-listing-view.json) — `listing_view` từ browser BĐS
- [bds-call-click.json](examples/bds-call-click.json) — `call_click` từ browser BĐS
- [varena-signup.json](examples/varena-signup.json) — `signup` từ server V-Arena
- [varena-match-record.json](examples/varena-match-record.json) — `match_record` từ server V-Arena
- [iqkids-parent-signup.json](examples/iqkids-parent-signup.json) — `signup` phụ huynh từ server IQ Kids
- [nongsan-order-submit.json](examples/nongsan-order-submit.json) — `order_submit` từ server Nông Sản Xanh
- [giaitri-game-complete.json](examples/giaitri-game-complete.json) — `game_complete` từ browser Giải trí
- [affiliate-click.json](examples/affiliate-click.json) — `affiliate_click` do CMS ghi khi chuyển hướng

## Giới hạn payload

- Một event tối đa 8 KB JSON; request batch tối đa 50 event và 256 KB.
- Tối đa 40 khóa `metadata`; chuỗi trong metadata tối đa 500 ký tự.
- Event vượt giới hạn trả `payload_too_large` (413) hoặc bị `rejected` trong batch.
