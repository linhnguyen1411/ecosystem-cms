# Rollout và rollback

## Nguyên tắc chung

- Không deploy production, không đổi DNS/nginx/domain, không sửa database production, không xóa dữ
  liệu, không commit/push khi chưa được duyệt riêng.
- Mỗi giai đoạn triển khai có feature flag/bật-tắt độc lập; legacy và chuẩn chạy song song trên cùng
  service layer.
- Trước khi đổi production: backup DB + mã nguồn + env (env không in nội dung), xác nhận phạm vi
  VPS chung để không ảnh hưởng `bds-fastapi` :3102, `varena-api` :3050, CinnamonGo hay nginx vhost khác.
- Thay đổi dữ liệu (migration) phải reversible; không xóa dữ liệu cũ; không backfill `event_id` bịa.

## Rollout từng phần

| Giai đoạn | Cách bật/tắt | Kiểm tra sau khi bật |
| --- | --- | --- |
| Ingestion chuẩn | Endpoint `/api/v1/...` chạy song song legacy; có thể tắt bằng cách trả 503/feature flag nếu sự cố | Event mẫu 202/duplicate/409; rate limit 429; origin/HMAC chặn đúng; legacy V-Arena vẫn 200 |
| Manifest reader/health probe | Chạy nền, chỉ đọc; tắt bằng cấu hình scheduler/config | Không tăng tải đáng kể; lỗi vệ tinh không làm sập CMS |
| Placement/config chuẩn | Feature flag `affiliate_placements` theo dịch vụ + adapter legacy | V-Arena vẫn connected; placement tắt trả rỗng; click `/go/deal` vẫn 302 |
| SDK vệ tinh | `enabled: false` phía vệ tinh để tắt ngay; deploy cuốn chiếu từng vệ tinh | Không chặn UI; CMS lỗi không làm sập trang |
| BĐS adapter | Bật trên một phần nhỏ/ẩn trước khi toàn bộ; đối chiếu số với DB BĐS | Số CMS events khớp dung sai đã duyệt; không đổi giao diện/nghiệp vụ BĐS |
| Gỡ legacy | Chỉ sau điều kiện log + đối chiếu; giữ bản phát hành trước để khôi phục | Không có request 404 từ client thật |

## Rollback

1. **Tắt nhanh**: tắt feature flag/`enabled` phía vệ tinh hoặc endpoint chuẩn; legacy vẫn phục vụ.
2. **Code**: deploy lại bản phát hành trước (giữ tag/bản backup); không `git reset --hard` trên
   working tree đang có thay đổi chưa duyệt.
3. **Dữ liệu**: migration có downgrade; với dữ liệu mới của chuẩn tách bảng/cột để có thể ngừng dùng
   mà không ảnh hưởng dữ liệu cũ; không xóa bảng/dữ liệu production nếu chưa được duyệt riêng và có
   backup xác minh.
4. **Secret/key**: nếu nghi lộ secret, xoay vòng ngay (hỗ trợ 2 khóa chuyển tiếp), thu hồi key cũ,
   kiểm tra log truy cập bất thường — không in secret khi xử lý sự cố.

## Tiêu chí dừng/khẩn cấp

- Tỉ lệ lỗi ingestion 5xx > 1% trong 5 phút → tắt đường chuẩn, quay lại legacy, điều tra.
- V-Arena mất kết nối config/placement hoặc lỗi giao diện do CMS → tắt thay đổi CMS, khôi phục bản
  trước.
- Phát hiện event chứa PII → chặn/loại event đó tại ingestion, xác định nguồn, xóa bản ghi sai theo
  quy trình được duyệt (không tự ý xóa hàng loạt), vá allowlist metadata.
- Phát hiện số liệu dashboard trộn demo/smoke/staging vào số thật → tắt hiển thị số đó, sửa phân loại
  nguồn trước khi công bố lại.

## Điều kiện gỡ legacy

- Log xác nhận 0 request tới endpoint legacy/alias trong tối thiểu 30 ngày.
- Số liệu legacy và chuẩn đối chiếu khớp (hoặc giải trình đủ chênh lệch) tối thiểu 14 ngày.
- Chủ sở hữu từng dịch vụ liên quan xác nhận đã chuyển xong.
- Cập nhật docs (`deprecated`), giữ lịch sử dữ liệu, không tái sử dụng mã đã bỏ.
