# Health — `GET /api/health`

Mỗi vệ tinh cung cấp endpoint công khai `GET /api/health`, trả payload theo
[schemas/health.schema.json](schemas/health.schema.json). OpenAPI: `getHealth` trong
[openapi.yaml](openapi.yaml).

## Payload

Các trường bắt buộc: `protocol` (`hlcp/1`), `service_key`, `status`, `version` (semver), `checked_at`
(ISO-8601 có múi giờ). Trường tùy chọn `dependencies` là object các phụ thuộc (tên snake_case) với
giá trị `ok` / `degraded` / `down` / `not_connected`.

Ví dụ:

```json
{
  "protocol": "hlcp/1",
  "service_key": "varena",
  "status": "ok",
  "version": "1.0.0",
  "checked_at": "2026-12-17T20:54:00+07:00",
  "dependencies": {
    "database": "ok",
    "cms": "degraded"
  }
}
```

Không trả secret, DSN, token, phiên bản thư viện nội bộ chi tiết hoặc dữ liệu cá nhân. Không dùng
endpoint này để trả thống kê nghiệp vụ.

## Định nghĩa trạng thái

| `status` | Ý nghĩa |
| --- | --- |
| `ok` | Dịch vụ phục vụ bình thường; mọi phụ thuộc bắt buộc `ok` |
| `degraded` | Dịch vụ vẫn phục vụ người dùng nhưng một phụ thuộc không bắt buộc lỗi/chậm (ví dụ CMS offline — vệ tinh vẫn chạy) |
| `down` | Không phục vụ được chức năng chính (rơi vào trường hợp này nên trả HTTP 503 kèm body health nếu còn render được) |

Phụ thuộc `cms` không được phép biến health của vệ tinh thành `down`: vệ tinh phải chạy được khi CMS
offline, affiliate rỗng hoặc placement tắt (xem
[config-feature-flags.md](config-feature-flags.md)).

## Probe, timeout, cảnh báo (CMS phía gọi)

| Tham số | Giá trị đề xuất |
| --- | --- |
| Chu kỳ probe | 60 giây cho dịch vụ đang `active`; 5 phút cho dịch vụ chưa live |
| Timeout mỗi lần gọi | 3 giây kết nối + 2 giây đọc |
| Số lần lỗi liên tiếp để báo `down` | 3 lần (tương đương ~3 phút) |
| Ngưỡng cảnh báo `degraded` | 1 lần trả `degraded`, hoặc latency > 1500 ms trong 3 lần liên tiếp |
| Ngưỡng cảnh báo `down` | 3 lần lỗi/timeout liên tiếp, hoặc HTTP 5xx liên tiếp 3 lần |
| Lưu lịch sử | Giữ tối thiểu 30 ngày kết quả probe để xem độ ổn định |

CMS lưu kết quả gần nhất và hiển thị trạng thái tách bạch với `data_state` (health `ok` không có
nghĩa dữ liệu là thật).

## Bảo mật

Health là endpoint công khai, không yêu cầu auth và không chứa dữ liệu nhạy cảm. Nếu nội bộ cần
kiểm tra sâu hơn, dùng endpoint riêng có auth (không thuộc `hlcp/1`). CMS không tin nội dung tự khai
của health để bỏ qua kiểm chứng dữ liệu thật.

## Hiện trạng (2026-12-18, sau deploy giai đoạn 1–2)

- CMS đã có code + test probe health theo schema `hlcp/1` (`probe_service_health` trong
  `backend/app/services/hlcp_registry.py`): lưu mẫu vào `service_health_samples`, giữ lịch sử 30
  ngày, tổng hợp 3 mẫu gần nhất (`down` sau 3 lỗi liên tiếp, `degraded` khi payload sai/chậm; dịch
  vụ chưa có `public_url`/manifest là `not_connected`). Chạy khi admin gọi
  `GET /api/service-cms/health?probe=true` hoặc `GET /api/service-cms/services/{key}/health?probe=true`.
  Code đã deploy production nhưng chưa bấm probe thật nên `service_health_samples` chưa có mẫu.
- V-Arena và BĐS đã deploy `GET /api/health` theo schema hlcp/1. Đã gọi production: V-Arena trả
  `{"protocol":"hlcp/1","service_key":"varena","status":"ok","version":"1.0.0","dependencies":{"database":"ok","cms":"ok"}}`,
  BĐS trả tương ứng `service_key: "bds"`, `version: "0.1.0"`. V-Arena vẫn giữ `/api/v1/health`
  legacy (gọi thử production trả `status: ok`, `cms.state: connected`); phụ thuộc `cms` lỗi chỉ làm
  `degraded`, không làm dịch vụ `down`.
- Migration `0003_hlcp_ingestion` đã chạy production ngày 2026-12-18; code giai đoạn 1–2 đã deploy
  production.
- CMS có `/healthz`, `/readyz`, `/api/health` với format riêng legacy (chưa theo schema `hlcp/1`,
  xem [current-state-audit.md](../../implementation/current-state-audit.md)).
