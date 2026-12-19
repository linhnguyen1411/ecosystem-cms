# Kiểm toán hiện trạng giao tiếp CMS ↔ vệ tinh (2026-12-17)

Vòng kiểm toán đọc source, route, schema, migration, cấu hình mẫu, test và tài liệu hiện có của CMS
và các vệ tinh truy cập được. Mọi nhận định dưới đây kèm bằng chứng file/route/bảng/test/response;
secret đã được che, không in giá trị. Không ghi "đã kết nối" nếu chỉ có giao diện/mock/endpoint chưa
được gọi thật.

## 1. Nguồn đã đọc và giới hạn truy cập

| Nguồn | Đọc được gì | Không đọc được / cần quyền |
| --- | --- | --- |
| CMS chung (repo `F:\workspace\ecosystem-cms`) | Toàn bộ `backend/app`, `backend/migrations`, `backend/tests`, `src/`, `content/`, `docs/` | — |
| CMS production (`https://houseandlife.vn`) | Kiểm tra read-only trước đó trong cùng đợt công việc: route public, cấu hình dịch vụ/dashboard, DB `ecosystem_cms` (đếm event, `site_products`) | Không đọc/in `/etc/ecosystem-cms/ecosystem-cms.env` |
| BĐS production (`https://bdsnamdanang.vn`, `bds-fastapi` :3102) | Kiểm tra read-only trước đó: endpoint public, bảng `analytics.events` (đếm theo loại event/host, cột schema), tài khoản owner | **Không đọc được source repo BĐS** trong workspace này (repo nằm ngoài `F:\workspace\ecosystem-cms`); cần quyền đọc repo/deploy path BĐS để xem SDK/analytics nội bộ |
| V-Arena production (`https://v-arena.houseandlife.vn`, `varena-api` :3050) | Kiểm tra read-only trước đó: `/api/v1/health`, `/api/v1/config`, cấu hình CMS `varena`, 11 event V-Arena trong CMS | **Không đọc được source repo V-Arena** trong workspace; cần quyền đọc repo V-Arena để xem code gọi CMS/analytics đầy đủ |
| Landing House & Life | Template, JS, service handler trong CMS (`backend/app/services/house_and_life.py`, `templates/house_and_life.html`, `static/house_and_life/assets/app.js`) | — |
| IQ Kids, Nông Sản Xanh, Giải trí | Chỉ có khai báo trong CMS (service key, module planned, nội dung dự kiến); chưa có repo/endpoint live | Không có source để đọc vì dịch vụ chưa triển khai |
| CinnamonGo | Không thuộc vòng này | — |

Ghi chú: các kiểm tra production được thực hiện ở chế độ chỉ đọc (đếm/đọc schema/response), không
sửa DB, không deploy, không đổi cấu hình. Số liệu production có thể thay đổi sau thời điểm kiểm tra.

## 2. Bảng kiểm kê từng source

### 2.1 CMS chung House & Life

| Hạng mục | Hiện trạng | Bằng chứng |
| --- | --- | --- |
| Stack | FastAPI + SQLAlchemy/Alembic + PostgreSQL (schemas `core`, `bds`, `analytics`, `varena`, `iqkids`, `nongsan`, `giaitri`); React/Vite admin; landing SSR Jinja + JS | `backend/app/main.py`, `backend/app/models.py`, `backend/migrations/versions/0001_baseline.py`, `0002_hlcp_service_keys.py`, `src/`, `backend/app/templates/` |
| Trạng thái | Production: systemd `ecosystem-cms`, uvicorn `127.0.0.1:3180`, `https://houseandlife.vn` + `www` | Kiểm tra production trước đó; `deploy/` |
| Public/Admin URL | `https://houseandlife.vn`, landing `/house-and-life`, admin `/admin` | `app/main.py`, kiểm tra production |
| Service key | 6 key: `houseandlife`, `bds`, `varena`, `iqkids`, `nongsan`, `giaitri`; đã đổi `farm`→`nongsan`, `game`→`giaitri` (migration `0002_hlcp_service_keys`) | `app/services/services_registry.py` (`SERVICE_KEYS`, `DEFAULT_SERVICES`), `app/modules/*`, `app/services/deal_vault.py`, `app/services/site_config.py`, `app/services/house_and_life.py` |
| Manifest | **Chưa có** `/.well-known/house-life-service.json` | grep route trong `app/` |
| Health | `/healthz` (`{"status":"ok"}`), `/readyz` (kiểm tra DB), `/api/health` (bọc `success`, `{ok, version, api_version}`), `/api/version`, `/api/health/resources` — format riêng, chưa theo schema hlcp/1 | `app/main.py` |
| Summary | Không có `GET /api/cms/summary`; có endpoint landing `/api/house-and-life/summary` và dashboard service-cms đọc trực tiếp DB CMS | `app/routers/`, `app/services/house_and_life.py`, `app/services/service_cms.py` |
| Analytics browser | `POST /api/public/events`, `POST /api/public/events/batch` (tối đa 50), body cũ, không auth/origin/public key, không `event_id`; rate limit chung `/api/public/*` 120 req/phút; event ghi bảng `analytics.events` với `occurred_at = thời điểm nhận` | `app/routers/analytics.py`, `app/services/analytics.py`, `app/models.py` (`AnalyticsEvent`), `app/rate_limit.py` |
| Analytics server | Dùng chung endpoint public như browser, không HMAC/service key/API key; event server không phân biệt được với browser | `app/routers/analytics.py` |
| Affiliate placement | Deal vault thật: `PLACEMENT_TEMPLATES` 6 mẫu, giỏ/deal/assignment, click `/go/deal/{deal_id}` ghi `affiliate_click` (metadata placement/cart/product/destination), redirect 302 có tag `ec_*`; API public legacy `/api/public/affiliate/placements/{placement_code}` (alias `varena:home`, `varena:tool-result`, `iqkids:...`), widget `/api/public/deal-widget` + `/widgets/deal-widget.js`; cache TTL 60s | `app/services/deal_vault.py`, `app/services/satellite_bridge.py` (`SATELLITE_PLACEMENTS`), `app/routers/deal_vault.py`, `app/routers/satellite.py` |
| Config | Legacy `GET /api/public/satellites/{service_key}/config`: trả `serviceKey`, `serviceStatus` (`active`/`paused`/`disabled`), `featureFlags:{affiliatePlacements}`, `affiliatePlacements`, `brand`, `publicUrl`, `adminUrl`, `updatedAt`, `contentPlanState`; không `config_version`; production `varena` đang `active`, `affiliate_placements=false` | `app/services/satellite_bridge.py`, `app/routers/satellite.py`, test `backend/tests/test_satellite_bridge.py`, kiểm tra production |
| Auth | Admin: session + scope (ví dụ `/api/analytics/*` yêu cầu scope; `/api/integrations/bds-source/*` scope `settings.system`); public events/config/placement: **không auth**; chưa có public key/HMAC/nonce | `app/routers/analytics.py`, `app/routers/integrations.py`, `app/routers/satellite.py`, test |
| Versioning/error | API admin không có prefix version; payload public dùng contract cũ "2026-12-satellite-v1" không có schema máy kiểm tra; thành công bọc `{"status":"success","data":...}`; lỗi `{"status":"error","message":...}` (khác envelope hlcp/1) | `app/responses.py`, `app/services/satellite_bridge.py` |
| Timeout/rate limit/idempotency | Rate limit public fixed window; `_client_ip` trong `routers/analytics.py` (legacy adapter) đã chuyển sang dùng `rate_limit.client_ip` có `trust_proxy_hops` ở giai đoạn 1; event legacy không có khóa chống trùng (`event_id = NULL`), không retry policy | `app/rate_limit.py`, `app/routers/analytics.py` |
| Phân biệt thật/demo/smoke | Có provenance: `data_status` `real`/`not_connected` trong `service_cms._finalize` (real nếu `real_events>0`); regex `SAMPLE_PATTERN`, `SMOKE_PATTERN`, `STAGING_HOSTS` trong `analytics.py`; có route `/mau-staging`; production từng có 0 event `site_key='bds'`, 16 event thật (houseandlife 4 `page_view`, game_play 1, game_duration 1, iqkids 1, varena 11) | `app/services/service_cms.py`, `app/services/analytics.py`, kiểm tra production |
| Dữ liệu cá nhân | `AnalyticsEvent` có `ip_hash` (băm), không có cột tên/sdt/email; metadata là JSON tự do nên **chưa có allowlist** chặn PII; lead/đăng ký landing lưu PII có chủ đích ở bảng riêng (nghiệp vụ landing), rate limit 6/600s và 12/600s | `app/models.py`, `app/services/house_and_life.py`, `app/services/analytics.py` |
| Observability | Health cơ bản; `service_health_v1` lưu health `bds` online/`varena` online; chưa có metric ingestion/dedupe/clock skew | `app/services/service_cms.py`, `app/services/satellite_bridge.py` |
| Khả năng thêm vệ tinh mới | Registry + module + migration cho phép thêm service ở backend, nhưng frontend còn danh sách/order cứng (`SERVICE_ORDER`, sidebar, Affiliate/DealVault pages, tiêu đề tab) nên vẫn phải sửa nhiều chỗ; chưa có contract test chuẩn trước vòng này | `src/features/service-cms/components/ui.tsx`, `src/app/navigation/sidebarConfig.ts`, `src/features/deal-vault/pages/DealVaultPage.tsx`, `src/features/affiliate/pages/AffiliateAdminPage.tsx` |

### 2.2 BĐS (Bất động sản)

| Hạng mục | Hiện trạng | Bằng chứng |
| --- | --- | --- |
| Stack/vị trí | FastAPI `bds-fastapi` :3102, `/var/www/bds-refactor/backend`, PostgreSQL `real_estate_ai`; trang `https://bdsnamdanang.vn` | Kiểm tra production trước đó; không đọc được source repo trong workspace |
| Trạng thái | Production, đang chạy thật, có người dùng; không rebuild | Kiểm tra production trước đó |
| Service key | `bds` (CMS default `site_key="bds"` ở model event; CMS `site_products.bds` active) | `app/models.py`, kiểm tra production |
| Manifest/health/summary | **Không có** manifest, `/api/health` schema hlcp/1, `/api/cms/summary`. Có `/api/analytics/overview` (cần auth scope `property.distribute`), `/api/analytics/effectiveness`, `/api/analytics/alerts`; không có endpoint đọc event thô | Kiểm tra production trước đó |
| Analytics browser | `POST /api/public/events`, `/api/public/events/batch` (tối đa 50) trên BĐS; ghi vào `analytics.events` của BĐS (93 event 2026-12-15→2026-12-17: `menu_click` 23, `property_view` 23, `popup_shown` 22, `exit_intent_shown` 10, `utility_view` 8, `utility_use` 6, `post_listing_click` 1; 20 visitor; host `bdsnamdanang.vn` 62, `bdsdanang.site` 31). Cột: id, occurred_at, site_key, session_id, visitor_id, user_id, event_type, entity_type, entity_id, page_path, referrer, utm_source/medium/campaign, device, metadata, ip_hash — **không có `event_id`** | Kiểm tra production trước đó (DB read-only) |
| Analytics server | Cùng endpoint public, không có API key/HMAC riêng; không phân biệt browser/server chắc chắn | Kiểm tra production trước đó |
| Affiliate placement | Không có; CMS không có placement `bds:*` đang hoạt động/giỏ | Kiểm tra production + CMS `deal_vault.py` (mã đã đăng ký nhưng chưa gán giỏ) |
| Config từ CMS | Không dùng; BĐS không gọi config/placement CMS | Kiểm tra production + CMS logs/route |
| Auth | Analytics overview yêu cầu đăng nhập owner (token sống 1 giờ); public events không auth. **Không dùng token owner cho CMS** | Kiểm tra production trước đó |
| Versioning/error | Không theo `hlcp/1`; tên event riêng (`property_view`...); chưa rõ error format chuẩn | Kiểm tra production trước đó |
| Timeout/rate limit/idempotency | Batch tối đa 50; không có `event_id`/chống trùng; rate limit phía BĐS chưa xác minh được từ nguồn đọc được | Kiểm tra production trước đó |
| Phân biệt thật/demo/smoke | Có dữ liệu thật (93 event); host cũ `bdsdanang.site` đang bị trộn với kênh phân phối (`by_channel` gộp host), UTM tách chưa rõ | Kiểm tra production trước đó |
| Dữ liệu cá nhân | Có `visitor_id`, `session_id` ẩn danh, `ip_hash`; chưa xác minh allowlist metadata chặn PII (không đọc được source) | Kiểm tra schema DB production |
| Observability | Có overview/effectiveness/alerts nội bộ; health endpoint BĐS chưa xác minh theo schema hlcp/1 | Kiểm tra production trước đó |
| Khả năng thêm vệ tinh | Hệ thống riêng, tích hợp CMS hiện là việc riêng phải custom | Cấu trúc repo/deploy |

Liên hệ với CMS: `backend/app/services/bds_source.py` là adapter chỉ-đọc (`BDS_SOURCE_URL`,
`BDS_SOURCE_TOKEN`, `BDS_SOURCE_TIMEOUT`, `BDS_SOURCE_ENABLED`) đọc `/api/properties`,
`/api/customers`, `/api/investor-leads?includeConverted=1`, `/api/sales`,
`/api/analytics/overview?days=`, phục vụ router `/api/integrations/bds-source/status` và
`/reconcile` (scope `settings.system`), CLI `scripts/reconcile_bds_source.py`; production **không có**
biến `BDS_SOURCE_*` (đang tắt). Đây là công cụ đối chiếu, không phải kiến trúc chính; hướng đã chốt
là API-first (BĐS thêm manifest/health/summary + browser gửi event qua SDK chuẩn).

### 2.3 V-Arena

| Hạng mục | Hiện trạng | Bằng chứng |
| --- | --- | --- |
| Stack/vị trí | `varena-api` :3050, `https://v-arena.houseandlife.vn`, admin `/super-admin`; admin nằm phía V-Arena | Kiểm tra production trước đó; CMS `site_products.varena` |
| Trạng thái | Production, đang live; đã nối CMS qua endpoint legacy | `/api/v1/health`, `/api/v1/config` trả `connection.state=connected source=cms serviceStatus=active` (kiểm tra trước đó); test `test_satellite_bridge.py` |
| Service key | `varena`; placement legacy `varena:home`, `varena:tool-result` được map sang `varena:trang-chinh`, `varena:ket-qua-cong-cu` | `app/services/satellite_bridge.py` (`SATELLITE_PLACEMENTS`) |
| Manifest/health/summary | **Không có** manifest hlcp/1, `/api/health` hlcp/1, `/api/cms/summary`. Có `/api/v1/health` (format riêng) và `/api/v1/config` (gọi CMS legacy). CMS `service_health_v1` ghi `varena` online | Kiểm tra production trước đó; test `test_satellite_bridge.py` |
| Analytics browser | Trong CMS có 11 event `site_key='varena'` (legacy, không `event_id`, `occurred_at = nhận`); không thấy SDK chuẩn; event browser V-Arena đổ về CMS qua legacy `/api/public/events` (nếu còn) hoặc hệ riêng — chưa xác minh đủ do không đọc được source V-Arena | Kiểm tra production trước đó; `app/models.py` |
| Analytics server | Chưa xác minh đăng ký/trận gửi từ server bằng HMAC; không có endpoint chuẩn | Không đọc được source V-Arena |
| Affiliate placement | Dùng legacy: gọi `/api/public/satellites/varena/config` để nhận `affiliatePlacements.varena:home`, `varena:tool-result` (enabled=false vì feature flag `affiliate_placements` đang false ở production); khi bật sẽ gọi `/api/public/affiliate/placements/{code}` legacy | Test `test_satellite_bridge.py`; kiểm tra production trước đó |
| Config | Connected thật với legacy config CMS; `featureFlags.affiliatePlacements` false; không có `config_version`, cache/fallback chưa tài liệu hóa | `app/services/satellite_bridge.py`; kiểm tra production |
| Auth | Các endpoint legacy public không auth/origin; V-Arena gọi server-to-server không có HMAC/service key riêng | `app/routers/satellite.py` |
| Versioning/error | Dùng path riêng `/api/v1/...`; không theo `hlcp/1`; error format legacy | Kiểm tra production trước đó |
| Timeout/rate limit/idempotency | Chưa có tài liệu retry/idempotency; không có `event_id`; rate limit legacy dùng chung `/api/public/*` | `app/rate_limit.py` |
| Phân biệt thật/demo/smoke | Dịch vụ thật đang live; CMS chưa gắn `data_state` hlcp/1 cho V-Arena; event V-Arena trong CMS chưa gắn nguồn chi tiết | Kiểm tra production trước đó |
| Dữ liệu cá nhân | Chưa xác minh (không đọc được source V-Arena) — cần bổ sung khi onboarding | — |
| Observability | Có `/api/v1/health` riêng; CMS có health record online | Kiểm tra production trước đó |
| Khả năng thêm vệ tinh | Tích hợp legacy riêng cho V-Arena (config + placement alias), chưa dùng chuẩn chung | `app/services/satellite_bridge.py` |

### 2.4 Landing House & Life (`houseandlife`)

| Hạng mục | Hiện trạng | Bằng chứng |
| --- | --- | --- |
| Vị trí/stack | Một phần của CMS: template SSR `backend/app/templates/house_and_life.html`, JS `backend/app/static/house_and_life/assets/app.js`, service `backend/app/services/house_and_life.py`; URL `/house-and-life`, `https://houseandlife.vn` | Các file trên |
| Trạng thái | Production live; form liên hệ/đăng ký nhận tin theo dịch vụ; game chơi thử nằm trong landing; link V-Arena đang mở | Kiểm tra production trước đó; template/JS |
| Service key | `houseandlife` (brand); đăng ký nhận tin dùng mã dịch vụ `varena`/`iqkids`/`nongsan`/`giaitri` sau đổi tên | `app/services/house_and_life.py` (`LIFE_SERVICES`, `ALLOWED_LIFE_SERVICE_KEYS`), `templates/house_and_life.html`, `app.js` (`SIGNUP_MAP`) |
| Manifest/health/summary | **Không có** manifest hlcp/1, `/api/health` hlcp/1, `/api/cms/summary`; có endpoint nội bộ `/api/house-and-life/summary` (format khác) và health legacy của CMS | `app/routers/`, `app/main.py` |
| Analytics browser | Phát event legacy qua `/api/public/events` (4 `page_view`, `game_play`, `game_duration` trong production trước đó), không `event_id` | Kiểm tra production trước đó; `templates/house_and_life.html`/`app.js` |
| Analytics server | Lead/đăng ký nhận tin lưu vào CMS qua endpoint riêng có rate limit (house-lead 6/600s, life-registration 12/600s); chưa phát event envelope hlcp/1 từ server | `app/services/house_and_life.py`, `app/rate_limit.py`, test `test_house_and_life.py` |
| Affiliate placement | Mã `houseandlife:trang-chinh` đã đăng ký trong deal vault (chỉ template trang-chính); chưa xác minh có giỏ/deal thật đang hiển thị trên landing | `app/services/deal_vault.py`, kiểm tra trước đó |
| Config | Dùng cấu hình landing/service trong CMS (không qua endpoint config hlcp/1); `get_landing_service_urls()` đọc env `NONGSAN_PUBLIC_URL`/`GIAITRI_PUBLIC_URL` (fallback `HOUSE_AND_LIFE_*_URL`) | `app/services/site_config.py` |
| Auth | Admin CMS; form public có rate limit, chưa có public key/HMAC event; chưa thấy captcha/anti-spam trong phần đọc được | `app/rate_limit.py`, `app/routers/` |
| Versioning/error | Không theo `hlcp/1`; error format legacy | `app/responses.py` |
| Idempotency/retry | Event không `event_id`; form chưa xác minh chống gửi trùng | `app/services/analytics.py`, `house_and_life.py` |
| Phân biệt thật/demo/smoke | Có marker nguồn trong `analytics.py`; lead thật lưu CMS; chưa có `data_state` khai báo | `app/services/analytics.py` |
| Dữ liệu cá nhân | Form lead/đăng ký lưu PII là nghiệp vụ landing có chủ đích; analytics cần tách khỏi PII, hiện metadata chưa allowlist | `app/services/house_and_life.py`, `app/services/analytics.py` |
| Observability | Health legacy; chưa có số liệu ingestion riêng cho landing | `app/main.py` |
| Khả năng thêm vệ tinh | Landing gắn trong CMS, form đăng ký nhận tin phụ thuộc danh sách service trong template/JS; chưa có ranh giới SDK chuẩn | `templates/house_and_life.html`, `app.js` |

### 2.5 IQ Kids, Nông Sản Xanh, Giải trí

**Cập nhật 2026-12-18:** IQ Kids đã live tại `https://iqkids.houseandlife.vn` (bằng chứng và phạm vi
đã cập nhật ở mục 8 bên dưới); bảng dưới đây giữ nguyên hiện trạng kiểm toán 2026-12-17 cho Nông Sản
Xanh/Giải trí và trạng thái trước khi IQ Kids lên sóng.

| Hạng mục | Hiện trạng | Bằng chứng |
| --- | --- | --- |
| Registry | Đã có service key/module planned `iqkids`, `nongsan`, `giaitri`; seed tạo `site_products` status `planned`, không domain | `app/services/services_registry.py`, `app/modules/{iqkids,nongsan,giaitri}/__init__.py`, `scripts/seed_dev.py`, test `test_gate1_core.py` |
| Live/URL | Chưa live; landing chỉ hiển thị "Sắp ra mắt tại: iqkids.houseandlife.vn / nongsan.houseandlife.vn / game.houseandlife.vn" (không phải link live) | `templates/house_and_life.html` |
| Manifest/health/summary/analytics/affiliate/config/auth/versioning | **Chưa có** endpoint nào | Không có repo/endpoint live |
| Dữ liệu CMS | Chỉ có đăng ký nhận tin trên landing House & Life (`LIFE_SERVICES`) và kế hoạch nội dung dự kiến; chưa có dữ liệu nghiệp vụ thật | `app/services/house_and_life.py`, `app/services/content_plan.py`, `backend/tests/test_house_and_life.py` |
| Đánh giá | Chưa kết nối chuẩn; sẽ áp `hlcp/1` ngay từ bản đầu | — |

## 3. Điểm lệch chuẩn (thang 0–5, 0 = không có/không đạt, 5 = đạt đầy đủ)

Tiêu chí: 0–1 chưa có hoặc lệch nặng; 2–3 có một phần/nhưng lệch format hoặc thiếu kiểm soát; 4–5
đạt chuẩn, thiếu tối đa chi tiết nhỏ.

| Tiêu chí | CMS | BĐS | V-Arena | House & Life | IQ Kids / Nông Sản / Giải trí |
| --- | --- | --- | --- | --- | --- |
| Định danh/registry | 5 | 1 | 3 | 4 | 3 |
| Manifest/health/summary | 2 | 1 | 1 | 1 | 0 |
| Analytics browser | 2 | 3 | 1 | 2 | 0 |
| Analytics server | 1 | 1 | 1 | 2 | 0 |
| Affiliate placement | 3 | 0 | 2 | 1 | 0 |
| Config/feature flag | 3 | 0 | 4 | 2 | 0 |
| Auth | 2 | 2 | 1 | 2 | 0 |
| Versioning | 2 | 1 | 1 | 1 | 0 |
| Idempotency/retry/offline | 1 | 1 | 1 | 1 | 0 |
| Phân biệt thật/demo/smoke | 3 | 3 | 2 | 3 | 1 |
| Quyền riêng tư | 3 | 3 | 1 | 2 | 0 |
| Observability | 2 | 2 | 2 | 2 | 0 |
| Thêm vệ tinh mới không sửa lõi CMS | 3 | 1 | 1 | 2 | 1 |

Điểm lệch lớn nhất: CMS ingestion/auth/idempotency (1–2), toàn bộ manifest/health/summary của các
vệ tinh (0–2), V-Arena/House & Life analytics và privacy (1–2) — tất cả đều là việc của giai đoạn
triển khai sau khi duyệt docs.

## 4. Phân loại vấn đề

### P0 — phải xử lý trước/sớm khi triển khai

1. **CMS ingestion public không có auth/origin/public key**: `POST /api/public/events` và `/batch`
   nhận event từ bất kỳ ai, không kiểm tra schema chặt, không có `event_id` chống trùng → có thể
   bơm event giả, thổi phồng số liệu. Bằng chứng: `app/routers/analytics.py` (không dependency auth),
   `app/rate_limit.py` chỉ rate limit chung.
2. **Không có `event_id` và `received_at` trong bảng event CMS**: retry tạo bản ghi trùng; không
   truy vết được event; dashboard dùng `occurred_at` = thời điểm nhận nên không phát hiện lệch giờ.
   Bằng chứng: `AnalyticsEvent` trong `app/models.py` thiếu cột.
3. **Hai hệ analytics song song cho cùng nguồn người dùng (BĐS ghi DB riêng, CMS có 0 event BĐS)**:
   nguy cơ báo cáo trùng hoặc "chưa nối dữ liệu"; không có nguồn số chuẩn thống nhất. Bằng chứng:
   `real_estate_ai.analytics.events` 93 event; CMS production 0 event `site_key='bds'`.
4. **Thiếu allowlist metadata event → rủi ro PII lọt vào analytics**: `metadata` JSON tự do; landing
   lưu PII ở bảng riêng nhưng không có rào chặn kỹ thuật nếu client gửi PII vào event. Bằng chứng:
   `AnalyticsEvent.meta`, endpoint legacy không validate metadata.
5. **Rate limit tin nhầm `X-Forwarded-For` đầu tiên** ở `_client_ip` của `app/routers/analytics.py`
   (khác `rate_limit.client_ip` có `trust_proxy_hops`) → vượt rate limit/spoof IP.
6. **V-Arena production phụ thuộc contract legacy** (`/api/public/satellites/varena/config`,
   `/api/public/affiliate/placements/...`, alias `varena:home`/`varena:tool-result`, camelCase, không
   version): mọi thay đổi CMS không có adapter tương thích sẽ làm hỏng tích hợp đang chạy.

### P1 — quan trọng, cần trong các giai đoạn đầu

1. **Ba nguồn event/analytics chưa đối chiếu**: BĐS analytics riêng, CMS legacy events, event nội
   bộ của landing/vệ tinh; chưa có cơ chế đối chiếu và không cộng trùng.
2. **Chưa có manifest/health/summary hlcp/1 cho bất kỳ vệ tinh nào**; health V-Arena là
   `/api/v1/health` riêng, BĐS summary cần token owner (cấm dùng cho CMS).
3. **Hard-code trong code/UI**: placement alias legacy (`SATELLITE_PLACEMENTS`), danh sách/order
   service ở frontend (`SERVICE_ORDER`, sidebar, trang affiliate/deal vault, tiêu đề tab), nhãn
   game/tool trong landing; chưa có SDK dùng chung nên mỗi source tự phát event.
4. **Thiếu chống trùng/retry/offline chuẩn**: không `event_id`, không chính sách retry, không SDK
   offline queue; config/placement chưa có `config_version`, ETag hay fallback tài liệu hóa.
5. **Phân biệt thật/demo/smoke dựa trên heuristic regex/host** (`SAMPLE_PATTERN`, `SMOKE_PATTERN`,
   `STAGING_HOSTS`), chưa có trường `environment`/`data_state` chuẩn xuyên suốt; BĐS gộp host
   (`bdsdanang.site` vs `bdsnamdanang.vn`) vào `by_channel` thay vì tách host/kênh.
6. **Adapter CMS đọc BĐS (`bds_source.py`) đang tắt nhưng nằm trong repo**: dễ bị dùng sai như
   kiến trúc chính hoặc bật mà chưa có hợp đồng; quyết định API-first thay thế.
7. **Thiếu contract test cho giao tiếp CMS ↔ vệ tinh** trước vòng này; chưa có test kiểm tra
   schema/OpenAPI/catalog (đã bổ sung trong vòng docs này).
8. **Config production không có version/cache contract**; V-Arena gọi CMS mỗi lần không rõ cache;
   khi CMS offline hành vi fallback chưa được kiểm chứng bằng test.

### P2 — cải thiện sau

1. Contract cũ `2026-12-satellite-v1` chỉ ghi trong docstring, không có schema/versioning chính thức
   (đã thay bằng hlcp/1 docs).
2. Chưa có job lưu trữ/xóa dữ liệu event cũ theo chính sách mới, chưa có bảng tổng hợp.
3. Chưa có metric observability cho ingestion (tỉ lệ reject/duplicate, p95 latency, clock skew).
4. Chưa có nonce store/rate limit theo service key cho HMAC.
5. Môi trường test tắt rate limit nên hành vi production (429) không được test mặc định.
6. Frontend chưa có contract test tự động cho danh sách service/placement; hiện dựa vào test backend.
7. Tài liệu RAG cũ (`docs/rag/`) chưa tham chiếu hlcp/1 (cập nhật sau khi docs chuẩn được duyệt).

## 5. Việc đã làm trong vòng này (chỉ docs + đổi service key đã được duyệt)

- Đổi thẳng service key `farm`→`nongsan`, `game`/`entertainment`→`giaitri` trong code, config, seed,
  content, migration, test (không alias; không đổi hotline/link/subdomain hiển thị).
- Tạo bộ docs `docs/` theo yêu cầu, JSON Schema, OpenAPI, ví dụ, catalog và contract test đi kèm.
- **Không** deploy, không sửa production DB, không đổi DNS/nginx, không commit/push.

## 6. Cập nhật giai đoạn 1 (đã deploy production 2026-12-18)

- CMS đã có code + test cho ingestion chuẩn `POST /api/v1/analytics/events`, `/batch` (schema,
  catalog, chống trùng `event_id`, `duplicate`/`conflict_duplicate`, `received_at`/`clock_skew`/
  `is_internal`/`is_smoke`/`payload_hash`), `GET /api/v1/config/{service_key}`,
  `GET /api/v1/affiliate/placements/{placement_code}`, manifest reader/registry, health probe lưu
  30 ngày, rollup giờ/ngày cho 6 metric chung + `affiliate_click`, dashboard `data_sources` +
  `hlcp.manifest`/`hlcp.health`, SDK JS/TS (`shared/hlcp-sdk/`) và Python client
  (`shared/hlcp-python/`).
- Auth chuẩn: public site key dạng `hlcp_<service>_public` + allowlist `Origin` (env
  `HLCP_ALLOWED_ORIGINS_<SERVICE>` / `HLCP_ALLOWED_ORIGINS`, bảng `service_site_keys`), rate limit
  theo IP thật sau proxy (`trust_proxy_hops`), HMAC + timestamp + nonce (`hlcp_nonces`) cho server
  event, metadata allowlist và loại PII ở ingestion.
- Điểm đã xử lý ở mức code + test: P0 #1 (endpoint chuẩn có auth/origin/public key/HMAC; legacy vẫn
  mở làm adapter tương thích), P0 #2 (`event_id`/`received_at`/cờ nguồn), P0 #4 (allowlist metadata
  + lọc PII), P0 #5 (`_client_ip` legacy dùng `rate_limit.client_ip`), P2 #4 (nonce store + rate
  limit theo service key), P2 #5 (có test riêng cho 429 ở production).
- Còn lại: `houseandlife` chưa có manifest/health/summary chuẩn; landing House & Life chưa dùng SDK
  hlcp/1; chưa có metric observability cho ingestion; chưa có job lưu trữ/xóa event cũ; frontend
  chưa có contract test tự động. V-Arena/BĐS đã có kết nối một phần ở mục 7.
- Triển khai production (2026-12-18, sau duyệt): migration `0002_hlcp_service_keys` và
  `0003_hlcp_ingestion` đã chạy (alembic head `0003_hlcp_ingestion`); tạo đủ bảng/cột HLCP và 6 site
  key `hlcp_<service>_public`; cấu hình secret/allowlist (chỉ tên biến như mục 7); deploy code CMS
  + JSON Schema runtime tại `/var/www/ecosystem-cms/docs/contracts/hlcp-v1/schemas` + cài
  `jsonschema` vào venv. Kiểm chứng production: thiếu public key `401`; origin sai `403`; CORS
  preflight `204`; payload sai `422`; browser giả `event_source=server` `403`; probe không ghi event
  (tổng event vẫn 103). Không đổi DNS/nginx, không xóa dữ liệu.

## 7. Cập nhật giai đoạn 2 (đã deploy production 2026-12-18)

Ghi chú: code + test hoàn tất ở 3 repo (CMS, V-Arena, BĐS), sau đó **đã được duyệt và deploy
production ngày 2026-12-18**. Backup trước deploy ở `/root/backups/phase2-20261218-072208/` (code/
env 3 dịch vụ, dump DB CMS và SQLite V-Arena); dump DB đã tải về máy local, kiểm sha256 khớp rồi
xóa bản trên VPS. Không đổi DNS/nginx/domain, không sửa nghiệp vụ/giao diện BĐS, không xóa dữ
liệu. Biến môi trường đã cấu hình (chỉ nêu tên, secret tạo mới ngẫu nhiên, không ghi giá trị):
CMS `HLCP_VARENA_HMAC_SECRET`, `HLCP_BDS_HMAC_SECRET`, `HLCP_ALLOWED_ORIGINS_VARENA`,
`HLCP_ALLOWED_ORIGINS_BDS`, cập nhật `CORS_ORIGINS`; V-Arena `HLCP_VARENA_HMAC_SECRET`,
`HLCP_MANIFEST_UPDATED_AT`; BĐS `HLCP_CMS_BASE_URL`, `HLCP_BDS_PUBLIC_KEY`,
`HLCP_BDS_HMAC_SECRET`, `HLCP_CALLER_SERVICE_KEY`.

- **CMS summary client + dashboard hai nguồn**: `backend/app/services/hlcp_summary.py` gọi
  `GET /api/cms/summary` bằng HMAC caller `houseandlife`, timeout 5 giây, cache 60 giây, giữ bản gốc
  gần nhất và đánh dấu `stale`/`cached` khi lỗi/timeout, kiểm schema + kỳ + metric thuộc
  [metric-catalog.md](../registries/metric-catalog.md). `service_cms.py` trả thêm
  `sources.cms_events`, `sources.satellite_summary`, `reconciliation` (hiển thị cả hai nguồn kèm
  nhãn, cảnh báo lệch, không tự chọn bên che lệch); dashboard frontend có `SatelliteSummaryPanel`,
  trạng thái `partial`. Test: `backend/tests/test_hlcp_summary_cms.py` (3 test) + toàn bộ pytest CMS
  backend xanh (233 test). Frontend CMS đã cài `npm ci`, `npm run build` thành công và deploy
  bundle mới (`index-CUVrHo-_.js`); `npm run typecheck` còn lỗi có sẵn ở
  `server/ai/prompts/contentValidator.ts` và `vite.config.ts` (không thuộc thay đổi giai đoạn 2).
- **V-Arena**: đã deploy backend + frontend production: manifest
  `/.well-known/house-life-service.json` (`data_state: partial`; phục vụ bằng file tĩnh trong
  `/var/www/v-arena/dist/.well-known/` do nginx vhost chỉ proxy `/api/` và SPA fallback — không sửa
  nginx; backend cũng có route trên cổng nội bộ), `/api/health` schema hlcp/1 (giữ
  `/api/v1/health` legacy), `/api/cms/summary` HMAC, config/placement canonical có fallback legacy,
  SDK browser (`hlcp_varena_public` có trong bundle) và HMAC server event. Kiểm chứng production:
  manifest/health `200` đúng schema (manifest validate 0 lỗi), home `200`, legacy
  `/api/v1/health`/`/api/v1/config` vẫn connected, summary HMAC `200` (`data_state: real`, kỳ
  `2026-12-01` → `2026-12-18`: visits/page_views/active_users `null`, các metric còn lại 0), chữ ký
  sai `401`. Placement production vẫn tắt (`affiliate_placements=false`); config endpoint trả mọi
  placement `enabled: false`; placement canonical trả `200 data_state: empty items: []`.
- **BĐS**: đã deploy backend production (không sửa giao diện/nghiệp vụ BĐS; hai file dirty sẵn
  `ssr.py`, `menuConfig.ts` giữ nguyên): manifest (`capabilities: analytics, summary`,
  `data_state: partial`), `/api/health` schema hlcp/1, `/api/cms/summary` HMAC (đọc từ bảng analytics
  của chính BĐS, không dùng token owner, CMS không đọc thẳng DB BĐS), adapter relay server-side từ
  endpoint legacy công khai sang ingestion chuẩn (public key `hlcp_bds_public` + Origin
  `https://bdsnamdanang.vn`; map `property_view`→`listing_view`, `menu_click`/`post_listing_click`
  →`cta_click`, `popup_shown`→`cta_impression`, `exit_intent_shown`→`exit_intent_impression`,
  `utility_view`→`tool_view`, `utility_use`→`tool_use`; `lead_submit` HMAC; event không map được
  bỏ qua). Kiểm chứng production: manifest/health `200` đúng schema (manifest validate 0 lỗi), home
  `200`, summary HMAC `200` (`data_state: real`, kỳ `2026-12-01` → `2026-12-18`: visits 2,
  page_views 31, conversions 0, leads_submitted 0, signups/active_users/affiliate_clicks `null`),
  chữ ký sai `401`. Test local: 143 test hiện có + 8 test mới xanh; 15/15 envelope mẫu validate bằng
  validator của CMS. Browser BĐS chưa nhúng SDK chuẩn trực tiếp nên khai `partial`.
- **Docs/catalog/contract test**: cập nhật `docs/registries/services.md`, `event-catalog.md`,
  `metric-catalog.md`, `placement-catalog.md`, `docs/contracts/hlcp-v1/{manifest,health,summary,affiliate-placements,config-feature-flags,event-ingestion-api,sdk}.md`,
  `docs/architecture/{cms-satellite-communication,observability,security-privacy}.md`,
  `migration-plan.md` và contract test kiểm `REGISTERED_SUMMARY_METRICS` khớp metric catalog.
- **Chưa đạt chuẩn onboarding đầy đủ**: chưa quan sát event chuẩn mới nào từ traffic production
  (tổng event CMS vẫn 103 legacy, không có event thử nghiệm); BĐS vẫn adapter relay, browser chưa
  nhúng SDK trực tiếp; V-Arena/BĐS khai `data_state: partial`; chưa bấm probe manifest/health
  production; chưa có số liệu đối chiếu CMS ↔ BĐS/V-Arena; placement tắt; `houseandlife` chưa có
  manifest/health hlcp/1. Không tuyên bố "đạt chuẩn" cho tới khi hoàn tất checklist
  [satellite-onboarding-checklist.md](satellite-onboarding-checklist.md) và có bằng chứng đối chiếu
  thực tế.

## 8. Cập nhật IQ Kids lên sóng 2026-12-18 (local, chưa deploy production)

Kiểm tra read-only ngày 2026-12-18 (không sửa production, không đổi DNS/nginx/DB):

- `https://iqkids.houseandlife.vn` → `200` (nginx, SPA Vite); `/admin` → `200`.
  `https://iqkids.odxpo.com` chỉ còn `301` sang `https://bdsnamdanang.vn/` — không phải domain IQ Kids.
- `/.well-known/house-life-service.json` → `200`: `serviceKey: iqkids`, `displayName: IQ Kids`,
  `status: live`, `data_state: real` (do manifest khai, chưa có số liệu đối chiếu), `public_url:
  https://iqkids.houseandlife.vn`, `admin_url: https://iqkids.houseandlife.vn/admin`, các URL
  manifest/health/summary/endpoints đầy đủ, capabilities `analytics`, `affiliate_placements`,
  `learning_games`, `scratch_courses`, `classrooms`, placement `iqkids:parent-article-end`,
  `iqkids:result`. Manifest dùng format legacy `contractVersion: 2026-12-satellite-v1`, **không**
  phải schema `hlcp/1`.
- `https://iqkids.houseandlife.vn/api/health` → `200`: `status: online`, database `ok`, cms
  `connected`; format legacy, **không** phải schema health `hlcp/1`.
- `/api/cms/summary` → `401` khi không có HMAC (đúng); chưa xác minh payload theo schema hlcp/1.

Thay đổi code/docs trong repo `F:\workspace\ecosystem-cms` (chưa commit, chưa deploy):

- Landing House & Life (`backend/app/templates/house_and_life.html`): IQ Kids chuyển từ "Sắp ra mắt"
  sang thẻ "Đang hoạt động" có link `https://iqkids.houseandlife.vn` (card + domain map); dòng giới
  thiệu ghi V-Arena và IQ Kids đã ra mắt, Nông Sản Xanh và Giải trí vẫn đang chuẩn bị; Nông Sản
  Xanh/Giải trí giữ form đăng ký nhận tin, không có link live.
- CMS registry: `backend/app/services/services_registry.py`, `backend/app/modules/iqkids/__init__.py`,
  `backend/scripts/seed_dev.py`, `backend/scripts/bootstrap_staging.py` chuyển `iqkids` sang
  `status: active`, domain `iqkids.houseandlife.vn`, `public_url/admin_url/admin_enabled`.
- Migration mới `backend/migrations/versions/0004_iqkids_live.py` (idempotent: cập nhật/thêm dòng
  `site_products` key `iqkids` sang active + URL live; downgrade trả về planned/trống). **Chưa chạy**
  trên production.
- Test cập nhật: `backend/tests/test_house_and_life.py`, `test_gate1_core.py`, `test_service_cms.py`,
  `test_hlcp_ingestion.py`; kèm `test_hlcp_contract.py` chạy xanh.
- Docs cập nhật: `docs/registries/services.md`, `docs/architecture/service-registry.md`,
  `docs/architecture/cms-satellite-communication.md`, `deploy/env/ecosystem-cms.env.example`
  (`IQKIDS_PUBLIC_URL=https://iqkids.houseandlife.vn` dạng comment).

Còn thiếu để đạt chuẩn hlcp/1 (không tuyên bố đạt chuẩn): manifest/health IQ Kids cần chuyển sang
schema hlcp/1; cần kiểm chứng summary HMAC đúng schema; chưa có event chuẩn `hlcp/1` nào trong CMS từ
IQ Kids; production CMS cần deploy code + chạy migration `0004_iqkids_live` + đặt biến
`IQKIDS_PUBLIC_URL` (cần duyệt riêng) thì landing/CMS production mới hiển thị IQ Kids live.
