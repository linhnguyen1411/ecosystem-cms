# Config và feature flag

Vệ tinh nhận cấu hình an toàn từ CMS để biết trạng thái dịch vụ, URL, feature flag và placement
đang bật/tắt. Schema: [schemas/service-config.schema.json](schemas/service-config.schema.json).
OpenAPI: `getServiceConfig`.

## Endpoint chuẩn

`GET /api/v1/config/{service_key}` do CMS cung cấp.

- Xác thực: public site key + allowlist `Origin` (cho browser/embed) hoặc service key + HMAC (cho
  server vệ tinh).
- Trả payload trực tiếp theo schema, không bọc `data`.
- Không bao giờ trả secret, token, hotline nội bộ chưa duyệt, hay dữ liệu cá nhân. Chỉ trường công
  khai an toàn.

Payload:

```json
{
  "protocol": "hlcp/1",
  "service_key": "varena",
  "service_status": "active",
  "config_version": 3,
  "updated_at": "2026-12-17T13:54:00Z",
  "public_url": "https://v-arena.houseandlife.vn",
  "admin_url": "https://v-arena.houseandlife.vn/super-admin",
  "brand": { "name": "V-Arena", "owner": "House & Life" },
  "feature_flags": { "affiliate_placements": true },
  "placements": [
    { "placement_code": "varena:trang-chinh", "enabled": true },
    { "placement_code": "varena:ket-qua-cong-cu", "enabled": true }
  ]
}
```

## Trường và ý nghĩa

| Trường | Ý nghĩa |
| --- | --- |
| `service_status` | `active` (đang chạy), `paused` (tạm dừng công khai), `disabled` (chưa mở/đóng) |
| `config_version` | Số nguyên tăng mỗi lần config thay đổi; vệ tinh dùng để so cache |
| `updated_at` | Thời điểm CMS cập nhật config |
| `public_url`, `admin_url` | URL thật đã cấu hình trong CMS; rỗng/null nếu chưa có |
| `brand` | Tên hiển thị và chủ sở hữu; không chứa thông tin nhạy cảm |
| `feature_flags.affiliate_placements` | Cờ tổng cho placement; `false` thì mọi placement coi như tắt |
| `placements[]` | Danh sách placement_code và trạng thái bật/tắt của dịch vụ |

Quy tắc hiệu lực: placement chỉ hiển thị khi `service_status == "active"` **và**
`feature_flags.affiliate_placements == true` **và** phần tử `placements[]` có `enabled == true`.
Bất kỳ điều kiện nào sai → placement rỗng, ẩn component.

## Cache, xác thực và fallback khi CMS offline

| Tham số | Giá trị |
| --- | --- |
| Cache TTL phía vệ tinh | 60–300 giây (đề xuất 120 giây), key theo `service_key` |
| Điều kiện bỏ cache | `config_version` hoặc `updated_at` mới hơn |
| Timeout gọi CMS | 2 giây |
| Lưu bản gần nhất | Lưu config hợp lệ gần nhất ở server vệ tinh (và bản công khai an toàn ở client nếu cần) |
| Khi CMS lỗi/timeout | Dùng bản cache gần nhất; nếu chưa từng có thì fallback mặc định |
| Fallback mặc định | `service_status` theo cấu hình tĩnh đã duyệt của vệ tinh; `feature_flags.affiliate_placements = false`; không gọi CMS nữa trong backoff 30s → 5 phút |
| Khi `enabled: false` | Vệ tinh vẫn chạy đầy đủ chức năng chính, chỉ tắt analytics SDK/placement |

**Vệ tinh phải chạy được khi CMS offline, affiliate rỗng hoặc placement bị tắt.** Config không phải
điều kiện sống còn để render trang; không chặn first paint chờ CMS.

Nếu cần toàn vẹn dữ liệu config, CMS có thể ký payload bằng khóa riêng dịch vụ (header
`X-HLCP-Config-Signature`) trong giai đoạn sau; ở giai đoạn 1 dùng HTTPS + kiểm tra schema là đủ cho
dữ liệu công khai này.

## Legacy adapter (chạy song song, chưa gỡ)

- `GET /api/public/satellites/{service_key}/config` — format cũ bọc `data`, camelCase
  (`serviceKey`, `serviceStatus`, `featureFlags.affiliatePlacements`, `contentPlanState`,
  `affiliatePlacements`, `brand.hotline`, `publicUrl`, `adminUrl`, `updatedAt`). V-Arena đang dùng
  endpoint này; giữ nguyên hoạt động cho tới khi V-Arena chuyển sang hlcp/1 và log xác nhận.
- Endpoint legacy trả 404 với service key không tồn tại; format lỗi cũ `{"status":"error",...}`.
- Không thêm trường legacy mới; mọi thay đổi mới đi vào `/api/v1/config/{service_key}`.

## Hiện trạng (2026-12-18, sau deploy giai đoạn 1–2)

- CMS đã có code + test `GET /api/v1/config/{service_key}` và deploy production: xác thực public
  site key + allowlist `Origin` hoặc service key + HMAC, trả payload trực tiếp theo schema;
  `config_version` bắt đầu từ 1 và tăng khi admin cập nhật dịch vụ; `feature_flags.affiliate_placements`
  là `false` khi dịch vụ không `active`. Đã gọi thử production cho `varena` và `bds`: `200`,
  `protocol: hlcp/1`, `config_version: 1`, `affiliate_placements: false`, placement `enabled: false`;
  thiếu key `401`, `Origin` sai `403 origin_not_allowed`. Legacy
  `/api/public/satellites/{service_key}/config` giữ nguyên.
- V-Arena đã deploy backend/frontend đọc `/api/v1/config/varena` (fallback legacy khi cần); gọi thử
  `/api/v1/config` legacy vẫn trả `connection.state=connected`, `source=cms`. BĐS manifest/health/
  summary đã live nhưng chưa đọc config/placement từ CMS.
