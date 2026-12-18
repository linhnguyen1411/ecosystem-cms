# Manifest dịch vụ — `GET /.well-known/house-life-service.json`

Mỗi vệ tinh công bố manifest tại đúng đường dẫn `/.well-known/house-life-service.json` trên host
public của mình. Schema: [schemas/service-manifest.schema.json](schemas/service-manifest.schema.json).
OpenAPI: `getServiceManifest` trong [openapi.yaml](openapi.yaml).

## Trường bắt buộc

| Trường | Kiểu | Ghi chú |
| --- | --- | --- |
| `protocol` | const `hlcp/1` | Bắt buộc đúng chuỗi |
| `service_key` | enum 6 mã | `houseandlife`, `bds`, `varena`, `iqkids`, `nongsan`, `giaitri` |
| `display_name` | string 1–120 | Tên hiển thị chính thức |
| `environment` | enum | `production`, `staging`, `development` |
| `version` | semver `x.y.z` | Phiên bản triển khai của dịch vụ |
| `public_url` | https URL | URL public thật, không phải subdomain "sắp mở" |
| `health_url` | https URL | Trỏ tới `GET /api/health` |
| `capabilities` | mảng unique | Tập con của `analytics`, `summary`, `affiliate_placements`, `content`, `config` |
| `analytics_events` | mảng unique event name | Các event dịch vụ thực sự gửi, phải có trong [event-catalog.md](../../registries/event-catalog.md) |
| `affiliate_placements` | mảng unique placement code | Các placement dịch vụ hiển thị, phải có trong [placement-catalog.md](../../registries/placement-catalog.md) |
| `data_state` | enum | `real`, `partial`, `demo`, `not_connected` |

## Trường tùy chọn

| Trường | Kiểu | Ghi chú |
| --- | --- | --- |
| `admin_url` | https URL hoặc `null` | Admin riêng của vệ tinh |
| `summary_url` | https URL hoặc `null` | Trỏ tới `GET /api/cms/summary`; bắt buộc nếu `capabilities` có `summary` |
| `updated_at` | date-time | Lần cập nhật manifest gần nhất |

Response trả payload trực tiếp (không bọc `data`). Không đưa secret, token, hotline nội bộ hay dữ
liệu cá nhân vào manifest.

## Enum và ý nghĩa `data_state`

- `real` — dữ liệu hiển thị/gửi lên là dữ liệu thật từ người dùng/vận hành thật.
- `partial` — một phần chức năng đã nối chuẩn, phần còn lại chưa (ví dụ còn dùng adapter legacy).
- `demo` — dữ liệu mẫu/demo.
- `not_connected` — chưa nối dữ liệu thật với CMS.

**Cấm vệ tinh tự khai `data_state: "real"` khi dữ liệu còn demo, mock, seed hoặc smoke.** Nếu có
dữ liệu lẫn lộn, khai thấp nhất đúng thực tế (`partial` hoặc `demo`) và ghi rõ trong báo cáo nội bộ.

## Ví dụ

```json
{
  "protocol": "hlcp/1",
  "service_key": "varena",
  "display_name": "V-Arena",
  "environment": "production",
  "version": "1.0.0",
  "public_url": "https://v-arena.houseandlife.vn",
  "admin_url": "https://v-arena.houseandlife.vn/super-admin",
  "health_url": "https://v-arena.houseandlife.vn/api/health",
  "summary_url": "https://v-arena.houseandlife.vn/api/cms/summary",
  "capabilities": ["analytics", "affiliate_placements", "content", "summary"],
  "analytics_events": ["page_view", "cta_click", "signup"],
  "affiliate_placements": ["varena:trang-chinh", "varena:ket-qua-cong-cu"],
  "data_state": "partial"
}
```

## CMS đăng ký và cập nhật manifest

1. Chủ sở hữu kỹ thuật khai báo dịch vụ trong [registries/services.md](../../registries/services.md)
   và trong CMS registry (`core.site_products`, bảng `service_key`).
2. CMS đọc manifest theo `public_url` đã đăng ký (chu kỳ đề xuất 15 phút) hoặc khi admin bấm làm mới:
   - Kiểm tra `protocol == "hlcp/1"` và schema.
   - Kiểm tra `service_key`, `public_url`, `health_url`, `summary_url` khớp registry; lệch host bị
     đánh dấu `manifest_mismatch` và không tự cập nhật URL.
   - Kiểm tra mọi `analytics_events` có trong event catalog và mọi `affiliate_placements` có trong
     placement catalog; mã lạ bị từ chối (không tự thêm vào catalog).
3. CMS lưu manifest gần nhất kèm `fetched_at`, `status` (`ok`, `invalid`, `unreachable`, `stale`) và
   hiển thị trạng thái này trên dashboard/health.

## Xử lý manifest sai, thiếu hoặc hết hạn

| Tình huống | Hành vi của CMS |
| --- | --- |
| Manifest thiếu hoặc sai schema | Giữ manifest hợp lệ gần nhất, đánh dấu `invalid`, cảnh báo chủ sở hữu; không đăng ký/xóa event, placement mới từ manifest lỗi |
| `protocol` khác `hlcp/1` | Đánh dấu `version_unsupported`; không nạp |
| Manifest không truy cập được | Giữ bản gần nhất, đánh dấu `unreachable`; quá 24 giờ không đọc được chuyển `stale` |
| Manifest cũ hơn 7 ngày (`updated_at` hoặc `fetched_at`) | Đánh dấu `stale` trên dashboard, health của vệ tinh hiển thị kèm cờ |
| `data_state=real` nhưng nguồn còn dữ liệu demo/seed | CMS hạ hiển thị về `demo`/`partial` theo dữ liệu thực tế đã kiểm chứng và cảnh báo chủ sở hữu |
| `summary_url` null nhưng có capability `summary` | Manifest bị coi là không hợp lệ |

Manifest không thay thế contract test: vệ tinh mới chỉ được coi là "đạt chuẩn" khi vượt
[satellite-onboarding-checklist.md](../../implementation/satellite-onboarding-checklist.md) và có
contract test chạy xanh.

## Trạng thái hiện tại (2026-12-18, sau deploy giai đoạn 1–2)

- CMS đã có code + test manifest reader/registry (`backend/app/services/hlcp_registry.py`, bảng
  `service_manifests`), đã deploy production: đọc manifest theo `public_url` đã cấu hình, kiểm tra
  schema/registry/catalog, hạ `data_state` khi phát hiện nguồn không thật, lưu trạng thái `ok` /
  `invalid` / `unreachable` / `stale` và giữ payload hợp lệ gần nhất. Làm mới khi admin gọi
  `GET /api/service-cms/health?probe=true` hoặc `GET /api/service-cms/services/{key}/health?probe=true`
  (chưa bấm probe nên bảng có thể chưa có mẫu).
- V-Arena và BĐS đã deploy manifest production, đúng schema `hlcp/1`, `data_state: "partial"`,
  `summary_url` khớp capability `summary`, event/placement trong catalog; đã validate bằng
  `service-manifest.schema.json` (0 lỗi). BĐS phục vụ qua FastAPI `/.well-known/house-life-service.json`;
  V-Arena phục vụ file tĩnh `/var/www/v-arena/dist/.well-known/house-life-service.json` (backend
  cũng có route trên cổng nội bộ) do nginx vhost V-Arena chỉ proxy `/api/` và SPA fallback
  `try_files` — **không sửa nginx**. Manifest V-Arena có `updated_at: "2026-12-18T07:00:00+07:00"`,
  BĐS `updated_at` theo cấu hình mặc định trong code.
- Migration `0003_hlcp_ingestion` đã chạy production ngày 2026-12-18; code giai đoạn 1–2 đã deploy
  production. Trạng thái kết nối thật xem
  [current-state-audit.md](../../implementation/current-state-audit.md).
