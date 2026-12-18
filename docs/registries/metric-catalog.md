# Metric catalog

Danh mục metric dùng cho `GET /api/cms/summary` và dashboard CMS. Metric mới ngoài 6 metric chung
phải có dòng trong bảng này (định nghĩa, đơn vị, nguồn, cách tính, dịch vụ áp dụng).

## 6 metric chung (bắt buộc trong mọi summary)

| Metric | Định nghĩa | Đơn vị | Nguồn | Cách tính | Dịch vụ áp dụng |
| --- | --- | --- | --- | --- | --- |
| `visits` | Số phiên truy cập trong kỳ | phiên | Vệ tinh (summary) đối chiếu CMS events | Đếm distinct `session_id` có ít nhất một `page_view`/`listing_view`/`article_view` trong kỳ, loại smoke/bot/staging | tất cả |
| `page_views` | Số lượt xem trang trong kỳ | lượt | CMS events (`page_view`, `listing_view`, `article_view`) | Đếm event loại view, environment `production`, không phải seed/smoke | tất cả |
| `signups` | Số đăng ký mới hoàn tất | người | Vệ tinh (summary, event `signup` server) | Đếm tài khoản tạo mới thành công trong kỳ, không tính trùng | `varena`, `iqkids`, `houseandlife`, `bds`, `nongsan`, `giaitri` |
| `active_users` | Số người dùng hoạt động trong kỳ | người | Vệ tinh (summary) | Đếm distinct tài khoản có ít nhất một hành động hợp lệ trong kỳ; dịch vụ chưa có tài khoản trả `null` | `varena`, `iqkids`, `bds`, `nongsan`, `houseandlife` |
| `conversions` | Số chuyển đổi nghiệp vụ chính của dịch vụ | lượt | Vệ tinh (summary) | Định nghĩa chuyển đổi chính theo từng dịch vụ (xem bảng dưới), chỉ tính sự kiện thành công | tất cả (định nghĩa theo dịch vụ) |
| `affiliate_clicks` | Số click affiliate trong kỳ | lượt | CMS events (`affiliate_click`) | Đếm event `affiliate_click` theo `service_key`, `environment=production`; nếu dịch vụ chưa bật placement trả `null` hoặc `0` theo thực tế đo được | tất cả có placement |

Quy ước chuyển đổi chính (`conversions`):

| Dịch vụ | Chuyển đổi chính |
| --- | --- |
| `bds` | `lead_submit` |
| `varena` | `match_record` |
| `iqkids` | `signup` phụ huynh hoàn tất |
| `nongsan` | `order_submit` |
| `giaitri` | `game_complete` |
| `houseandlife` | `lead_submit` từ landing |

## Metric riêng đã đăng ký

| Metric | Định nghĩa | Đơn vị | Nguồn | Cách tính | Dịch vụ áp dụng |
| --- | --- | --- | --- | --- | --- |
| `leads_submitted` | Số lead hợp lệ gửi thành công | lead | Vệ tinh (summary, event `lead_submit`) | Đếm lead ghi nhận thành công trong kỳ | `bds`, `houseandlife` |
| `clubs_created` | Số câu lạc bộ được tạo | câu lạc bộ | Vệ tinh (summary, event `club_create`) | Đếm club tạo mới thành công | `varena` |
| `matches_recorded` | Số trận đấu được ghi nhận | trận | Vệ tinh (summary, event `match_record`) | Đếm match ghi thành công | `varena` |
| `tournaments_created` | Số giải đấu được tạo | giải | Vệ tinh (summary, event `tournament_create`) | Đếm tournament tạo thành công | `varena` |
| `parent_signups` | Số phụ huynh đăng ký tài khoản | tài khoản | Vệ tinh (summary, event `signup` audience=parent) | Đếm tài khoản phụ huynh tạo mới | `iqkids` |
| `orders_submitted` | Số đơn hàng gửi thành công | đơn | Vệ tinh (summary, event `order_submit`) | Đếm đơn tạo thành công | `nongsan` |
| `order_value_vnd` | Tổng giá trị đơn hàng ghi nhận | VND | Vệ tinh (summary, metadata `order_value_vnd`) | Tổng `order_value_vnd` của đơn thành công, đơn vị đồng | `nongsan` |
| `games_started` | Số lượt bắt đầu trò chơi | lượt | CMS events (`game_start`) | Đếm event `game_start` production | `giaitri` |
| `games_completed` | Số lượt hoàn thành trò chơi | lượt | CMS events (`game_complete`, `completed=true`) | Đếm event `game_complete` có `completed=true` | `giaitri` |

## Quy tắc nguồn số

- Lượt xem, click, CTA, affiliate click: **CMS events** là nguồn chuẩn; analytics riêng của vệ tinh
  chỉ để đối chiếu, không cộng trùng.
- Đăng ký, câu lạc bộ, trận đấu, giải đấu, đơn hàng: **summary vệ tinh** là nguồn chuẩn.
- Hoa hồng: **nhà cung cấp** (báo cáo đối tác/Shopee/AccessTrade), không lấy từ analytics.
- Metric chưa đo được trả `null`, không trả `0` giả.
- Không thêm metric mới cho vệ tinh chưa ra mắt khi chưa có dữ liệu thật (giai đoạn 1 hoãn).

## Cách tính hiện tại theo vệ tinh (đã deploy production 2026-12-18)

| Vệ tinh | Metric | Cách tính / nguồn trong code đã deploy | `data_state` |
| --- | --- | --- | --- |
| `bds` | `visits` | Distinct `session_id` của event `page_view`/`property_view`/`article_view`/`utility_view` trong kỳ (giờ VN), đọc từ bảng analytics của chính BĐS | `real` chỉ khi `ENV=production`, còn lại `partial` |
| `bds` | `page_views` | Đếm event view trong kỳ từ bảng analytics của BĐS | như trên |
| `bds` | `conversions`, `leads_submitted` | Đếm event `lead_submit` trong kỳ | như trên |
| `bds` | `signups`, `active_users`, `affiliate_clicks` | Chưa đo → `null` | — |
| `varena` | `signups`, `clubs_created` | Đếm club thật (`data_class=real`, loại club demo/seed) tạo trong kỳ | `real` chỉ khi `APP_ENV=production`, không có club demo và không có event test; còn lại `partial` |
| `varena` | `conversions`, `matches_recorded` | Đếm trận thuộc club thật trong kỳ | như trên |
| `varena` | `tournaments_created` | Đếm giải thuộc club thật trong kỳ | như trên |
| `varena` | `affiliate_clicks` | Đếm event `affiliate_click` không phải test trong kỳ | như trên |
| `varena` | `visits`, `page_views`, `active_users` | Chưa đo trong summary → `null` (lượt xem/click lấy từ CMS events) | — |

Kiểm chứng production (2026-12-18, kỳ `2026-12-01` → `2026-12-18`, HMAC caller `houseandlife`):
V-Arena trả `200`, `data_state: real`, `visits`/`page_views`/`active_users` `null`, các metric còn
lại bằng 0; BĐS trả `200`, `data_state: real`, `visits` 2, `page_views` 31, `conversions` 0,
`leads_submitted` 0, `signups`/`active_users`/`affiliate_clicks` `null`. Hai manifest vẫn khai
`partial` vì tổng thể kết nối chưa đủ. Chưa có đối chiếu với CMS events thực tế do lúc kiểm tra
CMS chưa nhận event chuẩn mới nào từ hai vệ tinh.

CMS gọi `GET /api/cms/summary` với HMAC service-to-service (caller `houseandlife`), timeout 5 giây,
cache TTL 60 giây theo service kỳ; lỗi/timeout giữ bản gốc gần nhất và đánh dấu
`status=stale`/`cached`, không xóa metric đã lưu. Payload summary được kiểm schema và chỉ chấp nhận
metric có trong catalog này (`REGISTERED_SUMMARY_METRICS` trong `hlcp_summary.py`).

Đối chiếu trên dashboard (`reconciliation`): chỉ so các metric CMS events là nguồn chuẩn
(`visits` ↔ CMS visitors, `page_views` ↔ CMS views, `affiliate_clicks` ↔ CMS affiliate clicks) khi
summary trả số nguyên khác `null`; dashboard hiển thị cả hai giá trị kèm nhãn nguồn, `match`/
`delta` và cảnh báo lệch. Không tự chọn một bên để che lệch; chênh lệch hợp lệ do event legacy chưa
forward/đã lọc (bot, staging, trùng) phải được giải trình, không cộng trùng hai nguồn.
