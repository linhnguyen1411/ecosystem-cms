# Object types

`object.type` trong analytics event (và trong metadata/cấu trúc liên quan) chỉ dùng các giá trị dưới
đây. `object.id` là mã nội bộ phía vệ tinh, không chứa dữ liệu cá nhân (không dùng số điện thoại,
email, tên, CCCD làm id).

| object_type | Ý nghĩa | Dịch vụ dùng | Quy tắc `object.id` |
| --- | --- | --- | --- |
| `page` | Trang/đường dẫn cụ thể khi không gắn đối tượng nghiệp vụ | tất cả | Có thể để trống; thường dùng `page.path` thay thế |
| `listing` | Tin đăng bất động sản | `bds` | ID nội bộ của tin, không phải số điện thoại hay địa chỉ |
| `article` | Bài viết/bài nội dung | `houseandlife`, `bds`, `iqkids`, `nongsan`, `giaitri` | Slug/ID bài viết |
| `tool` | Công cụ tính toán/tra cứu | `bds`, `varena`, `nongsan`, `giaitri`, `iqkids` | Mã công cụ ổn định (ví dụ `club-finder`) |
| `club` | Câu lạc bộ | `varena` | ID câu lạc bộ |
| `match` | Trận đấu | `varena` | ID trận đấu |
| `tournament` | Giải đấu | `varena` | ID giải đấu |
| `game` | Trò chơi | `giaitri` | Mã game ổn định (ví dụ `game-memory`) |
| `product` | Sản phẩm trong giỏ affiliate/deal | tất cả có placement | Mã sản phẩm/deal phía CMS hoặc nhà cung cấp, không chứa PII |
| `deal` | Deal affiliate cụ thể | tất cả có placement | ID deal trong kho deal CMS |
| `basket` | Giỏ deal/placement được CMS gán cho placement | tất cả có placement | ID giỏ trong CMS (`cart_id`) |
| `order` | Đơn hàng | `nongsan` | Mã đơn nội bộ; không đưa tên/địa chỉ/số điện thoại vào id hay metadata |
| `lead` | Lead liên hệ | `bds`, `houseandlife` | Mã lead nội bộ; chi tiết lead chỉ nằm ở hệ thống nghiệp vụ/vệ tinh |
| `user` | Người dùng/tài khoản người chơi | `varena`, `bds` | ID tài khoản nội bộ, không phải email/số điện thoại |
| `account` | Tài khoản (phụ huynh, khách hàng) | `iqkids`, `nongsan`, `houseandlife` | ID tài khoản nội bộ; IQ Kids không dùng ID trẻ em làm object id |

## Quy tắc

- `object.type` snake_case, tối đa 32 ký tự, theo pattern trong
  [analytics-event.schema.json](../contracts/hlcp-v1/schemas/analytics-event.schema.json).
- Không lưu chi tiết nghiệp vụ của đối tượng trong CMS chung: CMS chỉ giữ mã đối tượng và số liệu
  tổng hợp (xem [data-boundaries.md](../architecture/data-boundaries.md)).
- Thêm object type mới: cập nhật bảng này, event catalog nếu liên quan, và contract test.
