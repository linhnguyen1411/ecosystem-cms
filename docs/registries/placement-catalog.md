# Placement catalog

Mã placement ổn định dạng `<service_key>:<placement_name>`. Nguồn: `deal_vault.PLACEMENT_TEMPLATES`
và cấu hình dịch vụ trong CMS. Mọi mã dưới đây đã đăng ký; chưa có giỏ mặc định nào được gán trong
production (cột "Giỏ mặc định" = chưa gán). Kích thước dự phòng là `min-height` đề xuất cho khung
chống nhảy layout khi component rỗng/offline.

Quy tắc chung: xem [affiliate-placements.md](../contracts/hlcp-v1/affiliate-placements.md).

## Mã canonical

| placement_code | Dịch vụ | Vị trí giao diện | Kích thước dự phòng | Trạng thái | Giỏ mặc định |
| --- | --- | --- | --- | --- | --- |
| `houseandlife:trang-chinh` | `houseandlife` | Trang chính landing House & Life | 320 × 280 px | Đã đăng ký | Chưa gán |
| `bds:trang-chinh` | `bds` | Trang chính BĐS | 320 × 280 px | Đã đăng ký | Chưa gán |
| `bds:trong-bai` | `bds` | Trong bài viết BĐS | 320 × 280 px | Đã đăng ký | Chưa gán |
| `bds:cuoi-bai` | `bds` | Cuối bài viết BĐS | 320 × 280 px | Đã đăng ký | Chưa gán |
| `bds:ket-qua-cong-cu` | `bds` | Kết quả công cụ BĐS | 320 × 280 px | Đã đăng ký | Chưa gán |
| `bds:sidebar` | `bds` | Sidebar BĐS | 300 × 600 px | Đã đăng ký | Chưa gán |
| `bds:sticky-mobile` | `bds` | Thanh dính mobile BĐS | 100vw × 72 px | Đã đăng ký | Chưa gán |
| `varena:trang-chinh` | `varena` | Trang chính V-Arena | 320 × 280 px | Đã đăng ký; production đang tắt (`affiliate_placements=false`) | Chưa gán |
| `varena:trong-bai` | `varena` | Trong bài viết V-Arena | 320 × 280 px | Đã đăng ký | Chưa gán |
| `varena:cuoi-bai` | `varena` | Cuối bài viết V-Arena | 320 × 280 px | Đã đăng ký | Chưa gán |
| `varena:ket-qua-cong-cu` | `varena` | Kết quả công cụ V-Arena | 320 × 280 px | Đã đăng ký; production đang tắt (`affiliate_placements=false`) | Chưa gán |
| `varena:sidebar` | `varena` | Sidebar V-Arena | 300 × 600 px | Đã đăng ký | Chưa gán |
| `varena:sticky-mobile` | `varena` | Thanh dính mobile V-Arena | 100vw × 72 px | Đã đăng ký | Chưa gán |
| `iqkids:trang-chinh` | `iqkids` | Trang chính IQ Kids | 320 × 280 px | Đã đăng ký | Chưa gán |
| `iqkids:trong-bai` | `iqkids` | Trong bài viết IQ Kids | 320 × 280 px | Đã đăng ký | Chưa gán |
| `iqkids:cuoi-bai` | `iqkids` | Cuối bài viết IQ Kids | 320 × 280 px | Đã đăng ký | Chưa gán |
| `iqkids:ket-qua-cong-cu` | `iqkids` | Kết quả công cụ IQ Kids | 320 × 280 px | Đã đăng ký | Chưa gán |
| `iqkids:sidebar` | `iqkids` | Sidebar IQ Kids | 300 × 600 px | Đã đăng ký | Chưa gán |
| `iqkids:sticky-mobile` | `iqkids` | Thanh dính mobile IQ Kids | 100vw × 72 px | Đã đăng ký | Chưa gán |
| `nongsan:trang-chinh` | `nongsan` | Trang chính Nông Sản Xanh | 320 × 280 px | Đã đăng ký | Chưa gán |
| `nongsan:trong-bai` | `nongsan` | Trong bài viết Nông Sản Xanh | 320 × 280 px | Đã đăng ký | Chưa gán |
| `nongsan:cuoi-bai` | `nongsan` | Cuối bài viết Nông Sản Xanh | 320 × 280 px | Đã đăng ký | Chưa gán |
| `nongsan:ket-qua-cong-cu` | `nongsan` | Kết quả công cụ Nông Sản Xanh | 320 × 280 px | Đã đăng ký | Chưa gán |
| `nongsan:sidebar` | `nongsan` | Sidebar Nông Sản Xanh | 300 × 600 px | Đã đăng ký | Chưa gán |
| `nongsan:sticky-mobile` | `nongsan` | Thanh dính mobile Nông Sản Xanh | 100vw × 72 px | Đã đăng ký | Chưa gán |
| `giaitri:trang-chinh` | `giaitri` | Trang chính Giải trí | 320 × 280 px | Đã đăng ký | Chưa gán |
| `giaitri:trong-bai` | `giaitri` | Trong bài viết Giải trí | 320 × 280 px | Đã đăng ký | Chưa gán |
| `giaitri:cuoi-bai` | `giaitri` | Cuối bài viết Giải trí | 320 × 280 px | Đã đăng ký | Chưa gán |
| `giaitri:ket-qua-cong-cu` | `giaitri` | Kết quả công cụ Giải trí | 320 × 280 px | Đã đăng ký | Chưa gán |
| `giaitri:sidebar` | `giaitri` | Sidebar Giải trí | 300 × 600 px | Đã đăng ký | Chưa gán |
| `giaitri:sticky-mobile` | `giaitri` | Thanh dính mobile Giải trí | 100vw × 72 px | Đã đăng ký | Chưa gán |

Tổng: 31 mã canonical (1 của `houseandlife` + 6 × 5 dịch vụ còn lại).

## Alias legacy (chỉ cho client cũ, không dùng cho client mới)

Các mã dưới đây đang được adapter legacy map sang canonical và **không được khai trong manifest
hlcp/1**, không thêm alias mới:

| Alias legacy | Canonical |
| --- | --- |
| `varena:home` | `varena:trang-chinh` |
| `varena:tool-result` | `varena:ket-qua-cong-cu` |
| `iqkids:parent-article-end` | `iqkids:cuoi-bai` |
| `iqkids:result` | `iqkids:ket-qua-cong-cu` |

Không còn mã nào chứa tiền tố `farm:` hay `game:`; mã của Giải trí là `giaitri:*`.

Ghi chú (đã deploy production 2026-12-18): V-Arena backend/frontend đọc config/placement canonical
qua `GET /api/v1/config/{service_key}` và `GET /api/v1/affiliate/placements/{placement_code}`, tự
map mã nội bộ `varena:home` → `varena:trang-chinh`, `varena:tool-result` → `varena:ket-qua-cong-cu`
và chỉ fallback endpoint legacy `/api/public/...` khi endpoint canonical trả 404/405. Kiểm tra
production: `GET /api/v1/config/varena` trả `feature_flags.affiliate_placements: false` và mọi
placement `enabled: false`; `GET /api/v1/affiliate/placements/varena:trang-chinh` trả `200`,
`data_state: empty`, `items: []`; legacy `/api/v1/config` vẫn `connected` qua CMS. Chưa gán giỏ
mặc định. BĐS đã khai placement rỗng trong manifest (`affiliate_placements: []`), chưa bật/gán giỏ
nào.

## Quy tắc thêm/đổi placement

- Thêm mã mới: cập nhật bảng này, `deal_vault.PLACEMENT_TEMPLATES` (hoặc cấu hình nếu là mã đặc
  thù của dịch vụ), khai trong manifest và thêm contract test.
- Mã đã có dữ liệu click/impression không đổi nghĩa; bỏ thì đánh dấu `deprecated` trong bảng này,
  không tái sử dụng mã.
