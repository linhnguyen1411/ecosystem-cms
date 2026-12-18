# Checklist onboarding vệ tinh mới (bắt buộc)

Mọi vệ tinh mới (hoặc vệ tinh có sẵn khi chuyển sang `hlcp/1`) phải đạt toàn bộ checklist dưới đây
trước khi được coi là "đạt chuẩn". Chưa xong phần nào thì ghi rõ "kết nối một phần", không ghi
"đạt chuẩn". Mỗi mục có bằng chứng (file/URL/test response).

## 1. Định danh và đăng ký

- [ ] Dùng đúng một trong 6 `service_key`: `houseandlife`, `bds`, `varena`, `iqkids`, `nongsan`,
      `giaitri` (không alias, không mã mới ngoài registry).
- [ ] Đã khai trong [registries/services.md](../registries/services.md): public/admin/health/
      manifest/summary URL, trạng thái, `data_state`, chủ sở hữu kỹ thuật.
- [ ] Không có mã cũ (`farm`, `game`, `entertainment`) trong code, config, DB của vệ tinh.

## 2. Manifest

- [ ] `GET /.well-known/house-life-service.json` trả đúng
      [service-manifest.schema.json](../contracts/hlcp-v1/schemas/service-manifest.schema.json),
      `protocol: "hlcp/1"`.
- [ ] URL thật (không phải subdomain "sắp mở"), `data_state` trung thực (không khai `real` khi còn
      demo/mock/seed/legacy chưa đối chiếu).
- [ ] `analytics_events` và `affiliate_placements` chỉ gồm mã đã có trong catalog.
- [ ] Manifest có `updated_at` và được cập nhật khi thay đổi.

## 3. Health và summary

- [ ] `GET /api/health` trả đúng [health.schema.json](../contracts/hlcp-v1/schemas/health.schema.json);
      không lộ secret/PII; `dependencies.cms` lỗi không làm status thành `down`.
- [ ] `GET /api/cms/summary?from=&to=` trả đúng [summary.schema.json](../contracts/hlcp-v1/schemas/summary.schema.json),
      đủ 6 metric chung (`null` nếu chưa đo được), xác thực HMAC service-to-service.
- [ ] Summary lấy từ DB nghiệp vụ của chính vệ tinh; không trả chi tiết lead/hồ sơ trẻ/đơn hàng/
      thành viên.
- [ ] Metric riêng (nếu có) đã đăng ký trong
      [metric-catalog.md](../registries/metric-catalog.md).

## 4. Analytics SDK và event

- [ ] Dùng SDK/adapter dùng chung (hoặc adapter phát đúng envelope); không tự viết `fetch`/envelope.
- [ ] Browser gửi bằng public site key + origin allowlist; không nhúng secret.
- [ ] Event quan trọng (`signup`, `lead_submit`, `club_create`, `match_record`,
      `tournament_create`, `order_submit`) gửi từ server bằng HMAC; `event_id` UUID v4.
- [ ] Mọi `event_name` thuộc [event-catalog.md](../registries/event-catalog.md), `object.type` thuộc
      [object-types.md](../registries/object-types.md), metadata đúng allowlist, không PII/trẻ em.
- [ ] `environment` đúng; traffic smoke/staging/seed/bot không lẫn vào số production.
- [ ] Đã kiểm tra payload sinh ra validate với
      [analytics-event.schema.json](../contracts/hlcp-v1/schemas/analytics-event.schema.json).

## 5. Affiliate placement

- [ ] Mã placement canonical `<service_key>:<placement_name>` có trong
      [placement-catalog.md](../registries/placement-catalog.md) và manifest.
- [ ] Dùng component/embed dùng chung; không hard-code deal/URL nhà bán/giá.
- [ ] Có khung dự phòng chống nhảy layout; `data_state=empty/demo/real` xử lý đúng (demo không hiện như
      deal thật trên production).
- [ ] Click đi qua CMS `/go/deal/{deal_id}?placement=...`; `affiliate_click`/`affiliate_impression`
      ghi nhận đủ placement/cart/product.

## 6. Config và fallback

- [ ] Đọc `GET /api/v1/config/{service_key}` với public site key/HMAC; cache 60–300s theo
      `config_version`/`updated_at`; timeout 2s.
- [ ] **CMS offline**: dùng cache gần nhất; chưa có thì fallback `affiliate_placements=false`; trang
      và chức năng chính vẫn chạy.
- [ ] **Affiliate rỗng / placement tắt**: component ẩn, không lỗi, không nhảy layout.
- [ ] Không chặn first paint chờ CMS.

## 7. Auth và bảo mật

- [ ] Public site key không phải secret; allowlist `Origin` cấu hình đúng host thật.
- [ ] Secret HMAC lưu env/secret manager phía server, không commit/log/docs; có quy trình xoay vòng.
- [ ] Rate limit đúng IP sau proxy (cấu hình hop proxy tin cậy), chống spam/bot.
- [ ] Không dùng token owner của dịch vụ khác (ví dụ BĐS) cho tích hợp CMS.
- [ ] Không có PII/secret trong log, analytics, manifest, health, summary, repo.

## 8. Contract test, UI và vận hành

- [ ] Contract test của vệ tinh chạy xanh (schema/OpenAPI/examples; xem
      [contract-testing.md](contract-testing.md)).
- [ ] Kiểm thử desktop và mobile: hiển thị, form, placement, tracking.
- [ ] Kiểm thử CMS online, CMS offline, placement rỗng, placement tắt, deal hết hạn.
- [ ] Kiểm thử loại trừ smoke/staging/demo khỏi số thật; dashboard hiển thị đúng trạng thái.
- [ ] Không rebuild trang đang chạy nếu là vệ tinh live (adapter/API).
- [ ] Có kế hoạch rollout/rollback, feature flag tắt được, thông báo cho chủ sở hữu.

## 9. Handoff

- [ ] Cập nhật [registries/services.md](../registries/services.md), catalog liên quan.
- [ ] Báo cáo trạng thái tuân thủ trung thực (đầy đủ/một phần/chưa nối) kèm bằng chứng.
- [ ] Bàn giao: URL, service key, endpoint, secret owner (không gửi giá trị secret), người chịu trách
      nhiệm, ngày rà soát lại.
- [ ] Không deploy production/đổi DNS/nginx/DB production khi chưa được duyệt riêng.
