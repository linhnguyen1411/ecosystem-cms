# Kế hoạch chuyển đổi sang `hlcp/1`

Nguyên tắc: làm theo giai đoạn, không tắt đột ngột tích hợp đang chạy, luôn có rollback và nghiệm
thu bằng số liệu đối chiếu. Mỗi giai đoạn chỉ triển khai production khi được duyệt riêng.

## Giai đoạn 0 — Đóng băng `hlcp/1` (đã làm trong vòng docs này)

- Nội dung: JSON Schema 8 file, OpenAPI, ví dụ, catalog (service, event, metric, placement, object
  type), contract test `backend/tests/test_hlcp_contract.py`, tài liệu kiến trúc/implementation.
- File dự kiến sửa: chỉ `docs/`, `backend/tests/test_hlcp_contract.py`, `backend/requirements-dev.txt`,
  `README.md`, `AGENTS.md`, các file thuộc đổi service key đã được duyệt trước đó.
- Migration: không trong vòng docs (migration `0002_hlcp_service_keys` viết ở vòng trước; cả
  `0002` và `0003_hlcp_ingestion` đã chạy production ngày 2026-12-18).
- Test: contract test xanh + toàn bộ pytest backend hiện có xanh.
- Rollback: revert thư mục `docs/contracts`, `docs/registries`, docs mới (chưa ảnh hưởng runtime).
- Nghiệm thu: docs validate schema/OpenAPI/ví dụ, không secret/PII, không mâu thuẫn service key.
- Rủi ro: thấp (chưa đổi runtime).
- Điểm cần duyệt: duyệt nội dung `hlcp/1` và việc đổi service key `nongsan`/`giaitri` trước khi
  triển khai code.

## Giai đoạn 1 — Nền tảng CMS theo `hlcp/1` (đã deploy production 2026-12-18)

Mục tiêu: CMS có đủ endpoint chuẩn và dữ liệu chống trùng/phân loại nguồn.

- Việc làm:
  1. Bảng `analytics.events` (hoặc bảng mới `analytics.hlcp_events`): thêm `event_id` (unique theo
     `service_key` + `event_id`, nullable cho dữ liệu legacy cũ — không backfill), `received_at`,
     `environment`, `event_source`, `clock_skew`, cờ nguồn; giữ tương thích cột cũ.
  2. Migration Alembic mới (đề xuất `0003_hlcp_ingestion`): thêm cột/index/bảng nonce, bảng
     `service_site_keys` (public key, allowlist origin), bảng `service_hmac_secrets` tham chiếu
     secret (không lưu secret plaintext nếu dùng env) hoặc chỉ cấu hình env. Không chạy production
     khi chưa duyệt.
  3. Endpoint chuẩn: `POST /api/v1/analytics/events`, `/batch`; `GET /api/v1/affiliate/placements/{code}`;
     `GET /api/v1/config/{service_key}`; giữ nguyên legacy `/api/public/...` làm adapter gọi cùng
     service layer. Response chuẩn không bọc `data`, lỗi envelope `{"error":...}`.
  4. Manifest reader + registry: đọc `/.well-known/house-life-service.json`, lưu trạng thái
     `ok/invalid/unreachable/stale`, đối chiếu registry/catalog.
  5. Health probe theo schema hlcp/1, lưu lịch sử 30 ngày; dashboard phân biệt
     `real/demo/smoke/staging/not_connected`.
  6. Auth: public site key + allowlist origin + rate limit IP sau proxy (thống nhất
     `trust_proxy_hops`), HMAC + timestamp + nonce + chống replay cho server event; metadata
     allowlist theo event catalog; loại PII ở ingestion.
  7. Bảng tổng hợp cơ bản theo giờ/ngày cho 6 metric chung + `affiliate_click`; chưa làm rollup
     phức tạp.
  8. SDK JS/TS + Python client (tối thiểu `init/pageView/track/flush/setAttribution`) trong `shared/`.
- File/module đã sửa/thêm: `backend/app/routers/analytics.py`, `backend/app/routers/public.py`,
  `backend/app/routers/service_cms.py`, `backend/app/routers/hlcp.py`, `backend/app/services/analytics.py`,
  `backend/app/services/hlcp.py`, `backend/app/services/hlcp_auth.py`,
  `backend/app/services/hlcp_schema.py`, `backend/app/services/hlcp_rollups.py`,
  `backend/app/services/hlcp_registry.py`, `backend/app/services/deal_vault.py`,
  `backend/app/services/service_cms.py`, `backend/app/models.py`, `backend/app/main.py`,
  `backend/app/hlcp_errors.py`, `backend/app/rate_limit.py`,
  `backend/migrations/versions/0003_hlcp_ingestion.py`, `shared/hlcp-sdk/`, `shared/hlcp-python/`,
  `backend/tests/test_hlcp_ingestion.py`, `backend/tests/test_hlcp_sdk.py`.
- Trạng thái triển khai (2026-12-18): đã deploy production sau khi được duyệt. Migration
  `0002_hlcp_service_keys` và `0003_hlcp_ingestion` đã chạy (alembic head `0003_hlcp_ingestion`);
  JSON Schema runtime được deploy tại `/var/www/ecosystem-cms/docs/contracts/hlcp-v1/schemas`; đã
  cài `jsonschema` vào venv dịch vụ; đã cấu hình secret/allowlist production (chỉ tên biến:
  `HLCP_VARENA_HMAC_SECRET`, `HLCP_BDS_HMAC_SECRET`, `HLCP_ALLOWED_ORIGINS_VARENA`,
  `HLCP_ALLOWED_ORIGINS_BDS`, bổ sung `https://v-arena.houseandlife.vn` vào `CORS_ORIGINS`).
  Kiểm chứng production: endpoint chuẩn/config/placement trả đúng hlcp/1; thiếu key `401`; origin
  sai `403`; payload sai `422`; browser giả `event_source=server` `403`; CORS preflight `204`;
  probe không ghi event (tổng event vẫn 103); chưa có event chuẩn mới từ vệ tinh.
- Test: ingestion schema/duplicate/conflict/rate limit/origin/HMAC/clock skew; legacy adapter vẫn
  xanh (`test_satellite_bridge.py`, `test_deal_vault.py`); contract test chạy với endpoint mới; test
  CMS offline không ảnh hưởng trang.
- Rollback: endpoint mới nằm cạnh legacy; tắt feature flag ingestion chuẩn → quay lại legacy, dữ
  liệu mới tách bảng/cột có thể bỏ mà không ảnh hưởng dữ liệu cũ.
- Nghiệm thu: gửi event mẫu từ curl/SDK nhận `202`, retry trả `duplicate`, event trùng nội dung khác
  trả `409`; dashboard hiển thị đúng nguồn; legacy V-Arena vẫn connected; không có PII trong event.
- Rủi ro: migration schema lớn trên production → làm backup, chạy migration có kiểm soát; thay đổi
  rate limit có thể ảnh hưởng client cũ → giữ ngưỡng legacy như hiện tại.
- Điểm cần duyệt: thiết kế bảng/migration, cơ chế lưu secret/key, việc deploy và chạy migration
  production.

## Giai đoạn 2 — Nối BĐS và V-Arena (đang live) trước (đã deploy production 2026-12-18)

Trạng thái triển khai (2026-12-18): đã được duyệt và deploy production cho CMS, V-Arena, BĐS;
migration `0003_hlcp_ingestion` đã chạy; không đổi DNS/nginx/domain, không sửa nghiệp vụ BĐS, không
xóa dữ liệu. Backup trước deploy: `/root/backups/phase2-20261218-072208/` trên VPS (code/env 3
dịch vụ, dump DB CMS và SQLite V-Arena); dump DB đã tải về máy local, kiểm sha256 khớp rồi xóa bản
trên VPS theo quy ước. Biến môi trường đã cấu hình (chỉ nêu tên; secret tạo mới ngẫu nhiên, không
commit/in log/docs):
- CMS (`/etc/ecosystem-cms/ecosystem-cms.env`, `root:root 600`): `HLCP_VARENA_HMAC_SECRET`,
  `HLCP_BDS_HMAC_SECRET`, `HLCP_ALLOWED_ORIGINS_VARENA`, `HLCP_ALLOWED_ORIGINS_BDS`, cập nhật
  `CORS_ORIGINS`.
- V-Arena (drop-in `varena-api.service.d/cms.conf`, `root:root 600`): `HLCP_VARENA_HMAC_SECRET`,
  `HLCP_MANIFEST_UPDATED_AT`; build frontend với `VITE_HLCP_CMS_URL=https://houseandlife.vn`,
  `VITE_HLCP_PUBLIC_KEY=hlcp_varena_public`.
- BĐS (`/var/www/bds-refactor/.env`, `root:root 600`): `HLCP_CMS_BASE_URL=https://houseandlife.vn`,
  `HLCP_BDS_PUBLIC_KEY=hlcp_bds_public`, `HLCP_BDS_HMAC_SECRET`,
  `HLCP_CALLER_SERVICE_KEY=houseandlife`.

Kiểm chứng production (2026-12-18):
- V-Arena/BĐS manifest `/.well-known/house-life-service.json` và `/api/health` trả JSON hlcp/1, đúng
  schema; manifest validate `service-manifest.schema.json` 0 lỗi; home V-Arena/BĐS vẫn `200`;
  V-Arena `/api/v1/health`, `/api/v1/config` legacy vẫn hoạt động.
- `GET /api/cms/summary` ký HMAC caller `houseandlife` (kỳ `2026-12-01` → `2026-12-18`) trả `200`
  trên cả V-Arena và BĐS; chữ ký sai trả `401`. Số trả về ghi ở
  [metric-catalog.md](../registries/metric-catalog.md).
- V-Arena manifest public phục vụ bằng file tĩnh trong `dist` (`/var/www/v-arena/dist/.well-known/`)
  vì nginx vhost V-Arena chỉ proxy `/api/` và SPA fallback `try_files` — **không sửa nginx**; backend
  V-Arena vẫn có route tương ứng trên cổng nội bộ.
- Shared VPS không ảnh hưởng: `ecosystem-cms`, `varena-api`, `bds-fastapi`, `nongsanxanh-api` vẫn
  active; container CinnamonGo vẫn chạy; cổng 3180/3050/3102/3080 giữ nguyên.
- Schema `farm` rỗng còn lại từ migration `0002` (0 bảng/dữ liệu) — không DROP khi chưa được duyệt
  riêng.

Còn lại/chưa đạt chuẩn onboarding đầy đủ: chưa quan sát event chuẩn mới nào từ traffic production
(tổng event CMS vẫn 103 legacy); BĐS vẫn dùng adapter relay phía server, browser chưa nhúng SDK
trực tiếp; V-Arena/BĐS khai `data_state: partial`; placement tắt; chưa bấm probe manifest/health;
chưa có số liệu đối chiếu CMS ↔ BĐS/V-Arena; `houseandlife` chưa có manifest/health hlcp/1.

### V-Arena

- Bổ sung manifest, health `/api/health` schema hlcp/1 (giữ `/api/v1/health` cũ trong thời gian
  chuyển), summary `/api/cms/summary` bằng service token riêng.
- Chuyển đọc config/placement sang `/api/v1/config/{service_key}` + `/api/v1/affiliate/placements/...`
  (có adapter chấp nhận cả format cũ trong thời gian chuyển); bỏ dần alias `varena:home`/
  `varena:tool-result` sau khi log xác nhận không còn client dùng.
- Dùng SDK JS/TS cho event browser, Python client + HMAC cho `signup`, `club_create`,
  `match_record`, `tournament_create`; khai `analytics_events` trong manifest.
- Nghiệm thu: V-Arena chạy bình thường khi CMS tắt (cache/fallback), placement tắt trả rỗng không
  lỗi; số đăng ký/trận khớp giữa summary và CMS; event `event_id` không trùng; dashboard tách thật/demo.
- Đã làm và deploy production 2026-12-18: manifest, `/api/health`, `/api/cms/summary` (HMAC,
  `data_state` theo môi trường và dữ liệu demo/test), config/placement canonical có fallback legacy,
  SDK browser + HMAC server event; test backend V-Arena xanh (gồm 6 test canonical hlcp/1), frontend
  build với public key `hlcp_varena_public`; manifest public dùng file tĩnh trong dist do nginx
  không đổi. Chưa quan sát event chuẩn mới từ traffic thật; xem ghi chú còn lại ở trên.
- File đã sửa: repo V-Arena `backend/app/{config.py,hlcp.py,main.py,satellite.py,routers/clubs.py,routers/matches.py,routers/tournaments.py}`,
  `backend/tests/test_satellite.py`, `src/lib/hlcp-sdk.js`, `src/services/analytics.ts`,
  `src/App.tsx`, `src/components/{Homepage,NewClubModal,QuickMatchEntry}.tsx`,
  `public/.well-known/house-life-service.json`.

### BĐS (API-first, không rebuild)

- BĐS thêm manifest, `/api/health`, `/api/cms/summary` dùng service token riêng (không token owner).
- Browser BĐS gửi view/click qua SDK chuẩn hoặc adapter chuyển event cũ sang envelope chuẩn:
  `property_view → listing_view`, `menu_click`/`post_listing_click → cta_click`,
  `popup_shown → cta_impression`, `exit_intent_shown → exit_intent_impression`,
  `utility_view → tool_view`, `utility_use → tool_use`; tách host/source/medium/campaign
  (`bdsdanang.site` chỉ là host cũ).
- Không dùng `bds_source.py` làm nguồn chính; giữ cho đối chiếu tạm thời (hoặc gỡ khi chuẩn ổn định).
- Không sửa giao diện/nghiệp vụ BĐS, không rebuild; không đổi DNS/nginx.
- Nghiệm thu: CMS nhận event BĐS thật qua ingestion chuẩn; dashboard BĐS chuyển từ "Chưa nối dữ
  liệu" sang số thật kèm nguồn; đối chiếu với DB BĐS khớp trong dung sai đã thống nhất (chênh lệch
  do chặn bot/lọc) và ghi rõ cách tính.
- Đã làm và deploy production 2026-12-18: manifest, `/api/health` schema hlcp/1, `/api/cms/summary`
  (HMAC, đọc từ bảng analytics của chính BĐS, `data_state` `partial` trừ khi `ENV=production`),
  adapter relay server-side từ endpoint legacy sang ingestion chuẩn (public key + Origin,
  `lead_submit` HMAC, map tên event cũ, bỏ qua event không map được). Không sửa giao diện/nghiệp vụ
  BĐS; giữ nguyên thay đổi sẵn có của repo BĐS. Chưa quan sát event chuẩn mới từ traffic thật.
- File đã sửa: repo BĐS `backend/app/config.py`, `backend/app/main.py`, `backend/app/hlcp.py`,
  `backend/app/routers/{analytics.py,health.py,public.py,hlcp.py}`, `backend/app/services/leads.py`,
  thêm `backend/tests/test_hlcp_phase2.py` (test local, không deploy).

- Điểm cần duyệt: quyền truy cập repo V-Arena/BĐS, kế hoạch chuyển event BĐS, dung sai đối chiếu số,
  deploy code + build frontend + cấu hình env + chạy migration `0003_hlcp_ingestion` production —
  **đã được duyệt và thực hiện ngày 2026-12-18**; các điểm còn lại (đối chiếu số, bật placement,
  gỡ legacy) vẫn cần duyệt riêng khi có bằng chứng.

## Giai đoạn 3 — Affiliate placement/click tracking dùng chung

- Component/embed dùng chung theo `affiliate-placements.md` + `GET /api/v1/affiliate/placements/...`
  và `/go/deal/{deal_id}?placement=...`; `affiliate_impression`/`affiliate_click` chuẩn.
- Bật `affiliate_placements` cho dịch vụ nào chỉ khi có deal thật có quyền/API thật (Shopee/
  AccessTrade hoặc nguồn đối tác), hiển thị disclosure; deal demo không hiện như deal thật trên
  production.
- Widget legacy `/widgets/deal-widget.js` giữ hoạt động đến khi client chuyển xong.
- Nghiệm thu: click qua CMS ghi đủ `affiliate_click` với placement/cart/product; ẩn khi tắt/rỗng/
  offline; không nhảy layout; đối chiếu click CMS với báo cáo nhà cung cấp khi có.
- Rollback: tắt feature flag `affiliate_placements` theo dịch vụ.
- Điểm cần duyệt: danh sách deal thật/nhà cung cấp và thời điểm bật flag.

## Giai đoạn 4 — IQ Kids, Nông Sản Xanh, Giải trí, landing House & Life

- Các dịch vụ chưa live áp `hlcp/1` ngay từ bản đầu: manifest, health, summary, SDK, event catalog,
  placement, config cache/fallback, contract test, checklist onboarding.
- Landing House & Life: chuyển event analytics sang SDK chuẩn (giữ lead/đăng ký hiện có), thêm
  manifest/health/summary cho `houseandlife` nếu landing là nguồn tổng hợp; loại bỏ dần event legacy
  `game_play`/`game_duration` (map sang `game_start`/`game_complete` cho `giaitri` khi dịch vụ tách
  hẳn; không bịa lịch sử).
- Giải trí: game con iframe chỉ `postMessage` cho shell, shell kiểm tra origin/schema rồi gửi CMS;
  không triển khai chi tiết ở giai đoạn 1.
- Metric riêng chỉ thêm khi có dữ liệu thật (theo metric-catalog).
- Điểm cần duyệt: thứ tự mở dịch vụ và nội dung landing khi chuyển event.

## Giai đoạn 5 — Gỡ hệ cũ/trùng lặp (có điều kiện)

Điều kiện bắt buộc trước khi gỡ bất kỳ legacy nào:

1. Log chứng minh không còn client gọi tối thiểu 30 ngày (theo endpoint/UA/service key).
2. Số liệu legacy và chuẩn đối chiếu khớp (hoặc giải trình đủ chênh lệch) trong ít nhất 14 ngày.
3. Có thông báo và xác nhận của chủ sở hữu từng dịch vụ.
4. Không xóa dữ liệu lịch sử; chỉ ngừng nhận bản ghi mới và đánh dấu `deprecated` trong docs/catalog.

Việc gỡ dự kiến: endpoint `/api/public/events*`, `/api/public/satellites/{key}/config`,
`/api/public/affiliate/placements/*`, alias placement legacy, `/widgets/deal-widget.js` (nếu đã thay
thế), và tùy chọn gỡ `bds_source.py` khi BĐS đã có summary chuẩn.

- Rollback: giữ code legacy trong nhánh/tag phát hành trước khi gỡ để khôi phục nhanh nếu phát hiện
  client còn dùng.
- Điểm cần duyệt: từng quyết định gỡ legacy (duyệt riêng theo bằng chứng log/số liệu).

## Thứ tự ưu tiên thực tế

1. Giai đoạn 1 (CMS ingestion/registry/auth/manifest reader + SDK).
2. Giai đoạn 2 (V-Arena và BĐS vì đang live, có rủi ro cao nhất).
3. Giai đoạn 3 (affiliate thật).
4. Giai đoạn 4 (dịch vụ mới + landing).
5. Giai đoạn 5 (gỡ legacy khi đủ điều kiện).
