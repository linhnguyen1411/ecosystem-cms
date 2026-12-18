# Ranh giới dữ liệu CMS ↔ vệ tinh

Nguyên tắc: **CMS chung là phòng điều khiển, không phải kho nghiệp vụ chi tiết.** Mỗi vệ tinh giữ
dữ liệu nghiệp vụ chi tiết và admin riêng.

## CMS chung được giữ

- Registry dịch vụ, manifest/health/summary đã đối chiếu (số tổng hợp).
- Analytics event chuẩn (envelope `hlcp/1`): `event_id`, thời gian, service, event_name, object
  type/id (mã nội bộ), page, attribution, device, metadata đã đăng ký, `ip_hash`, cờ nguồn.
- Bảng tổng hợp theo phút/giờ/ngày (giai đoạn sau).
- Kho deal/giỏ hàng/placement affiliate và link nhà bán; lịch sử click affiliate.
- Config/feature flag theo dịch vụ; kế hoạch nội dung (trạng thái duyệt, tiêu đề, không chứa dữ
  liệu cá nhân).
- Dữ liệu đăng ký nhận tin của landing House & Life (tên, số điện thoại/nhu cầu do người dùng gửi
  trực tiếp cho House & Life — tách khỏi analytics, không đưa vào event).

## CMS chung KHÔNG được giữ / không đọc thẳng

| Vệ tinh | Dữ liệu không thuộc CMS chung |
| --- | --- |
| BĐS | Chi tiết lead/CRM, tin đăng, sale, token/VIP; database `real_estate_ai` |
| V-Arena | Chi tiết câu lạc bộ, quỹ, thành viên, trận đấu, giải đấu |
| IQ Kids | Dữ liệu học sinh chi tiết (tên, ngày sinh, hồ sơ học tập, kết quả học) — đặc biệt là dữ liệu trẻ em |
| Nông Sản Xanh | Đơn hàng chi tiết, tồn kho, thông tin giao hàng, khách hàng |
| Giải trí | Trạng thái game chi tiết, tiến trình người chơi |

CMS **không chọc thẳng database nghiệp vụ** của vệ tinh để lấy summary/số liệu nếu chưa có hợp
đồng riêng được duyệt. BĐS nối bằng API adapter; adapter đọc-ghiện có sẵn `bds_source.py`
(`BDS_SOURCE_URL`, `BDS_SOURCE_TOKEN`, `BDS_SOURCE_TIMEOUT`, `BDS_SOURCE_ENABLED`) chỉ để đối chiếu,
mặc định tắt ở production và không phải kiến trúc chính.

## Dữ liệu analytics được phép

- Định danh ẩn danh: `anonymous_id`, `session_id` (không phải PII), `ip_hash` (băm một chiều phía
  CMS, không lưu IP thô lâu dài).
- Phân tích hành vi: page path, referrer host, UTM source/medium/campaign/content/term, device
  class, browser/os family rút gọn.
- Mã đối tượng: `object.type` + `object.id` nội bộ.
- Metadata tổng hợp theo event catalog (giá, loại BĐS, số mục đơn, giá trị đơn, sport, game_id...).

## Dữ liệu KHÔNG được gửi vào analytics

- Họ tên, số điện thoại, email, CCCD/CMND, địa chỉ chi tiết, nội dung tin nhắn/tin nhắn hỗ trợ.
- Dữ liệu trẻ em dưới mọi hình thức (tên trẻ, ngày sinh, trường lớp, ảnh, kết quả học chi tiết).
- Token, mật khẩu, session server, secret, số tài khoản/thẻ.
- URL đầy đủ có query chứa định danh cá nhân; chuỗi tìm kiếm tự do (chỉ gửi độ dài/số kết quả).
- Nguyên văn payload form.

## Quyền riêng tư theo vệ tinh

- **IQ Kids**: chỉ gửi sự kiện phụ huynh cần thiết và số tổng hợp; không dùng dữ liệu trẻ em cho
  quảng cáo cá nhân hóa; không gửi hồ sơ trẻ sang CMS.
- **BĐS**: lead chi tiết ở hệ thống BĐS; CMS chỉ nhận `lead_submit` với metadata phân loại
  (`lead_type`, `form_location`, `need_group`).
- **Nông Sản Xanh**: đơn chi tiết ở vệ tinh; CMS chỉ nhận `order_submit` với số mục, giá trị, phương
  thức thanh toán, vùng giao hàng cấp tỉnh.
- **V-Arena**: CMS chỉ nhận sự kiện và số tổng hợp (CLB, trận, giải); không nhận danh sách thành
  viên hay quỹ chi tiết.
- **Giải trí**: không lưu trạng thái game trong CMS; game con iframe không giữ secret.

## Hiện trạng lệch chuẩn (tóm tắt)

- BĐS ghi analytics vào DB riêng (`analytics.events` trong `real_estate_ai`); CMS production có 0
  event `site_key='bds'`.
- V-Arena gọi CMS legacy để lấy config/placement; event V-Arena trong CMS là 11 event legacy không
  có `event_id`.
- Landing House & Life có lead/đăng ký lưu ở CMS (nghiệp vụ hợp lệ của landing), nhưng event
  analytics cùng nguồn chưa theo envelope hlcp/1.
- Chi tiết ở [current-state-audit.md](../implementation/current-state-audit.md).
