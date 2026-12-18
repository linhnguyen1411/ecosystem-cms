# Versioning và deprecation

## Vị trí version

- Trường `protocol` trong mọi payload: `hlcp/1`.
- Path API: `/api/v1/...` cho endpoint CMS; endpoint vệ tinh (`/api/health`, `/api/cms/summary`,
  `/.well-known/house-life-service.json`) cố định path, version nằm ở `protocol` + schema.
- Schema JSON có `$id` riêng; thay đổi phá vỡ tương thích tạo thư mục/schema version mới, không sửa
  nghĩa file cũ đang được client dùng.
- `version` của dịch vụ trong manifest/health là semver của bản triển khai vệ tinh, độc lập với
  version giao thức.

## Khi nào tăng major

Tăng major (`hlcp/2`, `/api/v2/...`) khi thay đổi phá vỡ tương thích, ví dụ:

- bỏ/đổi kiểu/đổi nghĩa trường bắt buộc trong envelope, manifest, health, summary, placement, config;
- đổi cơ chế xác thực hoặc ý nghĩa mã lỗi;
- bỏ một event/placement/metric đang có dữ liệu;
- đổi định dạng response từ bọc `data` sang trực tiếp hoặc ngược lại với client hiện hữu.

Thay đổi tương thích ngược (thêm trường tùy chọn, thêm event/placement/metric mới đã đăng ký, thêm
mã lỗi mới) không tăng major nhưng phải cập nhật schema/catalog/docs cùng lúc.

## Quy trình tăng major

1. Viết ADR hoặc cập nhật ADR trong `architecture/adr/` nêu lý do, khác biệt, phạm vi ảnh hưởng.
2. Tạo bộ schema/OpenAPI/endpoint version mới chạy song song; giữ version cũ hoạt động.
3. Cập nhật manifest (khai `protocol` mới), SDK/adapter hỗ trợ cả hai trong thời gian chuyển.
4. Thông báo, chạy contract test cho cả hai version, theo dõi log dung lượng gọi version cũ.
5. Deprecation có thời hạn tối thiểu 90 ngày kể từ khi mọi vệ tinh chuyển xong; sau đó mới gỡ.

## Không đổi nghĩa mã đã có dữ liệu

- `event_name`, `placement_code`, `metric`: đã có dữ liệu thì **không đổi nghĩa, không tái sử dụng
  mã**. Muốn bỏ thì đánh dấu `deprecated` trong catalog (ngừng nhận/gửi mới, dữ liệu cũ giữ nguyên),
  không xóa lịch sử và không cấp mã cũ cho nghĩa khác.
- `service_key`: 6 mã duy nhất, không alias; đổi mã là migration dữ liệu có kiểm soát (như đã làm
  `farm` → `nongsan`, `game` → `giaitri`), không nhận song song mã cũ trên API.
- Mã lỗi: có thể thêm mới; không đổi nghĩa mã cũ; mã cũ bỏ dùng thì ghi chú trong
  [errors.md](../contracts/hlcp-v1/errors.md).

## Event lịch sử

Event cũ thiếu `event_id` (từ hệ legacy) được lưu `NULL`, không sinh bịa `event_id`, không tính
vào chống trùng. Khi đổi tên event (ví dụ mapping BĐS), dữ liệu cũ giữ tên cũ trong DB và chỉ map
khi đọc/đối chiếu; không viết lại lịch sử.

## Legacy adapter

Endpoint legacy là adapter tương thích ngược, không phải một version mới của chuẩn. Điều kiện gỡ
legacy: log chứng minh không còn client gọi tối thiểu 30 ngày **và** số liệu đối chiếu legacy/chuẩn
khớp. Xem [rollout-rollback.md](../implementation/rollout-rollback.md).
