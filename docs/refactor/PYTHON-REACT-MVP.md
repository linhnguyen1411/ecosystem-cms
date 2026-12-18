# Refactor bdsdanang.site → CMS lớn FastAPI + React (BĐS mũi nhọn) — Tài liệu sống

> Nhánh: `refactor/python-react-mvp` (tạo từ `master` @ `a745b6b`, 2026-12-15)
> Tài liệu này là **nguồn sự thật sống** cho các agent/người tiếp theo. Mỗi lát cắt xong phải cập nhật mục **Trạng thái** và **Nhật ký tiến độ**.
>
> Quy tắc an toàn: không đụng `scratch/`, không sửa production (`45.117.170.118`) khi chưa được duyệt, không đụng Docker CinnamonGo, không chạy dev server cũ port 3000, không đổi tên miền/URL hàng loạt, không sửa dữ liệu production khi chưa có backup + đối chiếu + đường quay lui. Chưa commit/push/deploy nếu chưa được yêu cầu.

---

## 1. Quyết định kiến trúc cuối (2026-12-15)

1. **Một CMS lớn** làm lõi hệ sinh thái, xoay quanh các sản phẩm vệ tinh để kiếm tiền.
2. **Bất động sản là mũi nhọn, quan trọng nhất**, làm đầu tiên và sâu nhất.
3. `bdsdanang.site` refactor hẳn sang **Python FastAPI + React**; backend Node/TypeScript được bỏ sau khi chuyển đổi an toàn.
4. `bdsdanang.site` chỉ là sản phẩm vệ tinh; tên miền/thương hiệu nằm trong cấu hình (`core.site_products` / config).
5. **CinnamonGo không động đến** giai đoạn này.
6. V-Arena, IQ Kids, farm-to-table đang là ý tưởng — chỉ nối vào CMS sau khi mô-đun BĐS chạy và có số liệu.
7. MVP ít người dùng trên một VPS: kiến trúc **rẻ, gọn, dễ bỏ sản phẩm kém hiệu quả**.
8. Miễn phí để tìm người dùng; kiếm tiền bằng affiliate/quảng cáo đúng ngữ cảnh, gói cao cấp và giao dịch thật. Chỉ tách service/nâng VPS khi số liệu chứng minh cần.

### 1.1 Kiến trúc đích

```text
React (một build, nhiều mặt tiền theo cấu hình)
├── CMS quản trị
├── Mặt tiền bất động sản
└── Mặt tiền sản phẩm vệ tinh sau này

FastAPI modular monolith (một tiến trình chính)
├── core       : người dùng, phân quyền, audit, site sản phẩm, nội dung, affiliate, đo lường, báo cáo, thông báo, shortlink, settings
├── bds        : tin đăng/giỏ hàng, sale/sàn, kiểm duyệt, chống trùng, CRM khách, lead, lịch xem, bài viết SEO & trang đích, tiện ích
├── varena     : (sau)
├── iqkids     : (sau)
└── farm       : (sau)

PostgreSQL (một instance, nhiều schema)
├── core
├── bds
├── analytics
├── varena (tạo khi làm module)
├── iqkids (tạo khi làm module)
└── farm   (tạo khi làm module)
```

- Một VPS, một tiến trình FastAPI chính, một PostgreSQL, nginx phục vụ React tĩnh + proxy API.
- **Không Redis** ở giai đoạn đầu.
- Build React ở ngoài VPS, chỉ deploy bundle tĩnh đã nén; giới hạn log, backup ra ngoài VPS, dọn dung lượng trước khi thêm service.
- `analytics` là schema riêng cho sự kiện đo lường + rollup báo cáo.

### 1.2 Chiến lược chuyển dữ liệu & cutover

- App Node hiện tại dùng schema `public` (Prisma, bảng `cms_records` JSON, `users`, `leads`, `blog_*`, ...). **Không phá schema `public`** trong lúc refactor.
- Backend FastAPI mới dùng schema riêng `core`, `bds`, `analytics` trong **cùng PostgreSQL** → chạy song song an toàn, không giẫm cache in-memory của Node.
- Viết script import legacy `public` → `core`/`bds` (map ID, giữ URL/slug, ảnh, giá, trạng thái, lượt xem, CRM, bài viết, tài khoản + hash mật khẩu argon2/scrypt, phân quyền, nhật ký quan trọng).
- Giữ contract JSON kiểu cũ ở lớp API v1 để frontend React hiện tại chạy được ngay khi trỏ sang FastAPI; sau đó bổ sung API mới cho sale portal/kiểm duyệt/tiện ích/báo cáo và cập nhật frontend.
- Đối chiếu số lượng tin/người dùng/lead/URL giữa cũ/mới trước khi chuyển nginx; giữ Node để quay lui ngắn hạn; 301 cho mọi URL đổi. Quy trình chi tiết + tiêu chí go/no-go + rollback ở **mục 9**.

---

## 2. Phạm vi tính năng

### 2.1 CMS lõi (core)

- Đăng nhập, phân quyền (RBAC), audit log.
- Quản lý sản phẩm vệ tinh (site/product), nội dung, trang tiện ích.
- Sản phẩm/link affiliate, vị trí quảng cáo, đo lượt bấm.
- Người dùng, lead/đơn hàng tổng hợp, thông báo.
- Sự kiện đo lường và báo cáo hiệu quả theo sản phẩm, kênh, nội dung.
- Giữ từ scope trước: `shortlinks`, `settings`, `inbox` dữ liệu cũ (nếu còn dùng), quản lý người dùng/team.

### 2.2 Bất động sản — bắt buộc giữ và làm sâu nhất

**4.1 Giỏ hàng tin đăng**
- Danh sách, chi tiết, tạo/sửa/ẩn tin; trạng thái: `draft`, `pending`, `available`, `deposited`, `sold`, `expired` (+ `hidden`, `rejected`).
- Trường chuẩn: loại nhà đất, khu vực/đường, diện tích, kích thước, hướng, đường trước nhà, phòng ngủ/tắm, pháp lý, giá, giá/m², ảnh thật, mô tả, điểm yếu cần lưu ý, ngày cập nhật, sale phụ trách.
- Tìm kiếm/lọc: khu vực, loại, ngân sách, diện tích, hướng, pháp lý, trạng thái.
- Sắp xếp: mới nhất, giá, lượt xem, lượt liên hệ, độ tươi của tin.
- Lịch sử giá và trạng thái (tránh đăng lại giá cũ).

**4.2 Sale tự đăng bài, sale/sàn và kiểm duyệt**
- Sale đăng ký, xác minh SĐT, chọn sàn/đội nhóm, khu vực phụ trách; quản trị duyệt sale trước khi đăng công khai.
- Sale tạo nháp, tải ảnh, xem trước, gửi duyệt, sửa tin, cập nhật giá/trạng thái, gia hạn.
- Sale chỉ sửa tin của mình/được giao; quản trị/kiểm duyệt sửa mọi tin, có nhật ký thay đổi.
- Hàng đợi kiểm duyệt: tin mới, sửa giá, thiếu ảnh/pháp lý, quá hạn, bị báo cáo.
- Chống trùng: một tài sản một tin chính; cảnh báo tin chính, ghi nhận sale nguồn/cập nhật, kiểm duyệt gộp/thay thế/từ chối; không nhân bản trên website.
- Hạn mức đăng theo chất lượng sale, giới hạn sửa/đẩy tin, chống spam/tin mồi giá.
- Trang quản trị riêng cho sale: tin của tôi, trạng thái duyệt, lượt xem/liên hệ, lead được giao, lịch xem, nhắc cập nhật/gia hạn.
- Ghi nhận nguồn hàng & công sức sale để phân lead, đánh giá hiệu quả, xử lý tranh chấp.
- Điểm chất lượng sale: tin duyệt, tin trùng, cập nhật đúng hạn, phản hồi lead, khiếu nại.
- Thông báo khi tin duyệt/từ chối/sắp hết hạn/có lead/cần cập nhật.
- Nhật ký ai sửa gì, khi nào.

**4.3 CRM khách và ghép giỏ hàng**
- Khách mua/thuê/đầu tư: nhu cầu, khu vực, ngân sách, loại tài sản, nguồn, SĐT công khai, trạng thái, ghi chú, lịch sử liên hệ.
- Tìm theo tên/SĐT/khu vực/ngân sách/trạng thái; chống trùng SĐT.
- Ghép khách với giỏ hàng theo ngân sách/khu vực/loại.
- Phân lead cho sale, ghi nhận phản hồi, lịch xem, kết quả.
- Cho lưu khách chưa có SĐT ở trạng thái chờ bổ sung — **không bắt buộc bịa số**.

**4.4 Nội dung SEO và trang đích**
- Bài kiến thức đầu tư/pháp lý/giá thị trường/phong thủy tham khảo.
- Trang đích theo khu vực/ngân sách/loại (vd: đất Nam Hòa Xuân dưới 4 tỷ).
- Slug, meta title/description, canonical, noindex, 301, sitemap, robots.
- Internal link giữa bài viết, trang đích, tiện ích, tin đăng.
- Lịch đăng + trạng thái nháp/chờ duyệt/đã đăng.

**4.5 Tiện ích kéo traffic**
- Vay/trả góp; ước tính sang tên/thuế phí (ghi rõ giả định + ngày cập nhật); giá/m² & so sánh 2 tài sản; lợi suất cho thuê; chi phí xây dựng; phong thủy hướng nhà/tuổi xây + lịch âm tham khảo.
- Mỗi tiện ích có nút “xem tin phù hợp”, form để lại nhu cầu, block affiliate đúng ngữ cảnh.

**4.6 Đo traffic & hiệu quả**
- Lượt xem theo tin/bài/tiện ích/khu vực/ngân sách/nguồn traffic.
- Hành động thật: bấm gọi, bấm Zalo, để lại nhu cầu, đặt lịch xem, dùng tiện ích, bấm affiliate.
- Hiệu quả theo tin/sale/sàn/kênh/nội dung.
- Cảnh báo: tin nhiều view không liên hệ, tin hết hạn còn traffic, giá chưa cập nhật.

**4.7 Liên hệ & chuyển đổi**
- Hotline thống nhất **0947 92 43 43** (đưa vào cấu hình, không hardcode rải rác).
- Nút gọi/Zalo nổi bật trên mobile; form nhu cầu ngắn: tên, SĐT, khu vực, ngân sách, loại tài sản.
- Chia sẻ tin/bài sang Facebook/Zalo đúng ảnh + mô tả.
- Mẫu nội dung đăng fanpage/nhóm lấy từ tin đăng (ảnh, giá, hotline, link), **cần người duyệt trước khi đăng**.

### 2.3 Giữ nhưng làm gọn

- Trang chủ tập trung Nam Hòa Xuân, tin mới, tin theo ngân sách, tiện ích, bài viết.
- Danh mục khu vực/loại tài sản sạch, ít thẻ rối.
- Trang liên hệ/giới thiệu/chính sách/thông tin doanh nghiệp cho SEO địa phương.
- Quản lý ảnh: nén, resize, ảnh bìa, thứ tự ảnh, cảnh báo thiếu ảnh mặt tiền.
- Báo cáo ngày/tuần: tin mới, tin hết hạn, lead mới, bài đã đăng, hiệu quả kênh.
- Xuất/nhập giỏ hàng & CRM bằng Excel/CSV có kiểm tra trùng.

### 2.4 Bỏ hoặc để sau (không port vào MVP mới)

- Desktop Agent & toàn bộ phía server liên quan: license, heartbeat, ingest, sources, telegram control-plane, agent-worker, `desktop/` không port.
- Module nâng cao: control-plane, mission-engine, planning, marketing-org, knowledge-base, decision-center, executive-dashboard, execution-trace, lead-acquisition, sales-layer, social-publishing (web), automation AI center.
- Legacy/stub: menu “Danh sách bài đăng CMS” (`MXH_POSTS_ENABLED=false`), Automation AI Center/run-demo, AI Content Generator cũ (riêng **AI viết bài** và **Kho API Key AI** được giữ lại và làm lại bằng FastAPI trong lát cắt tiếp 20).
- Chiến dịch quảng cáo phức tạp; điểm sức khỏe doanh nghiệp trình diễn; lead magnet/tài liệu đầu tư/lịch đăng tự động khi chưa có nội dung & người dùng thật; cho thuê căn hộ khi chưa có giỏ hàng thuê thật; mạng xã hội/trò chơi/luyện gõ/tiện ích ngoài ngành trên miền chính; tự động đăng nhóm Facebook khi chưa có quyền ổn định & quy tắc duyệt.
- Chờ xác nhận (chưa port đầy đủ): wallet/nạp token (overview người dùng trả `wallet: null`, giao dịch/topup/license rỗng), lịch hẹn nâng cao, quản trị dự án chuyên sâu. (AI viết bài + kho API key đã làm lại xong — xem tiếp 20.)

> Production cũ có dùng nhẹ `/api/social/drafts`, `/api/social/channels`, `/api/admin/wallet/topup-requests`, `/api/ai/generate-content` — app Node vẫn giữ nguyên trên `master`/production tới cutover; nhánh mới không port các phần này.

---

## 3. Thiết kế schema mới (PostgreSQL)

### 3.1 `core`

| Bảng | Mục đích / cột chính |
|---|---|
| `core.users` | id, email unique, password_hash, role (`owner`/`super_admin`/`company`/`member`...), status, company_id, token_version, must_change_password, name, phone, phone_verified_at, avatar_url, bio, public_slug, show_public_profile, referral_code, referred_by, agent_tier, data jsonb (legacy), version, created_at, updated_at |
| `core.companies` | id, name, data jsonb, timestamps (giữ tương thích RBAC cũ) |
| `core.teams` | id, lead_user_id, referral_code, is_platform_root, name, company_id, timestamps |
| `core.team_members` | team_id, user_id, status (`pending`/`approved`/`suspended`), approved_by, joined_at |
| `core.role_permissions` | role_key, permission_key, scope, premium_only |
| `core.team_permission_overrides` | team_id, permission_key, scope |
| `core.entitlements` | id, subject_type, subject_id, plan, features jsonb, starts_at, expires_at, source, granted_by |
| `core.site_products` | key (`bds`), name, domain, kind (`satellite`), status, config jsonb, timestamps |
| `core.settings` | key PK, data jsonb, updated_at (thay `settings` cũ; cấu hình hotline, brand, site config) |
| `core.audit_logs` | id, actor_id, action, entity_type, entity_id, before jsonb, after jsonb, ip, user_agent, created_at |
| `core.notifications` | id, user_id, type, title, body, link, data jsonb, read_at, created_at |
| `core.short_links` / `core.short_link_clicks` | giữ chức năng shortlink + click, map từ bảng cũ |
| `core.affiliate_products` / `core.affiliate_links` / `core.ad_slots` | sản phẩm/link affiliate, vị trí quảng cáo (MVP tối thiểu, mở rộng sau) |
| `core.ai_provider_accounts` | kho API key AI của super admin: provider, label, base_url, model, api_key_enc (AES-256-GCM tương thích Node), enabled, priority, hạn mức/đã dùng token ngày–tháng, lỗi/kiểm tra gần nhất |
| `core.blog_ai_drafts` | job AI viết bài nền: status, input jsonb, output_markdown, article_type, error_message, post_id (FK `bds.articles` ON DELETE SET NULL) |

### 3.2 `bds`

| Bảng | Mục đích / cột chính |
|---|---|
| `bds.properties` | **giỏ hàng tin đăng** dạng cột chuẩn: id, site_key, title, slug unique, slug_history jsonb, property_type, transaction_type, area_name/district/ward, street, project_name, market_zone, block, lot, area_m2, dimensions, direction, road_width_m, floors, bedrooms, bathrooms, legal_status, price, price_unit, price_per_m2, status (`draft/pending/available/deposited/sold/expired/hidden/rejected`), listing_source, owner_user_id, created_by_user_id, assigned_sale_id, company_id, team_id, description, weak_points, internal_notes, selling_points jsonb, cover_image, images_count, view_count, contact_count, is_featured, published_at, expires_at, approved_at/by, last_updated_by, legacy_id, metadata jsonb (giữ field cũ: schema_json_ld, ai_posts, dedupe...), version, created_at, updated_at |
| `bds.property_images` | id, property_id, url, sort_order, is_cover, width, height, created_at |
| `bds.property_price_history` | id, property_id, price, changed_by, changed_at, note |
| `bds.property_status_history` | id, property_id, from_status, to_status, reason, changed_by, changed_at |
| `bds.property_reports` | id, property_id, reporter_user_id, reason, status, created_at (báo cáo tin) |
| `bds.crm_customers` | id, site_key, name, phone **nullable**, phone_normalized, email, demand_type (`buy/rent/invest`), status, source, budget_min, budget_max, preferred_areas jsonb, property_types jsonb, notes, ai_summary, lead_score, assigned_sale_id, owner_user_id, company_id, team_id, created_by_user_id, legacy_id, version, created_at, updated_at |
| `bds.customer_interactions` | id, customer_id, sale_id, channel, kind (`call/zalo/meeting/note/viewing`), note, happened_at, next_follow_up_at, created_at |
| `bds.leads` | id, site_key, name, phone, email, city, interest_type, budget_range, budget_min, budget_max, source, channel, utm_source/medium/campaign, page_path, property_id, article_id, utility_key, affiliate_link_id, investor_score, status, access_token, assigned_sale_id, assigned_member_ids jsonb, converted_customer_id, converted_at/by, note, metadata jsonb, legacy_id, created_at, updated_at |
| `bds.lead_events` | id, lead_id, session_id, event_type, event_data jsonb, page_path, created_at |
| `bds.lead_tags` | id, lead_id, tag, created_at |
| `bds.viewings` | id, customer_id, lead_id, property_id, sale_id, scheduled_at, status (`scheduled/done/cancelled/no_show`), result_note, created_by, created_at, updated_at |
| `bds.articles` | bài viết SEO + trang đích: id, site_key, kind (`blog/landing`), title, slug unique, excerpt, content, content_markdown, content_html, meta_title, meta_description, canonical_url, cover_image, status (`draft/pending/published/archived`), category_id, author_id, published_at, reading_time, word_count, seo_score, source_type, primary_keyword, secondary_keywords jsonb, target_intent, cluster, article_type, is_pillar, is_indexable, landing_area, landing_budget_max, landing_property_type, related_post_ids jsonb, legacy_id, created_at, updated_at |
| `bds.article_categories` / `bds.article_tags` / `bds.article_tag_links` / `bds.article_faqs` / `bds.article_internal_links` / `bds.article_revisions` / `bds.article_seo_audits` | map từ bảng blog cũ |
| `bds.utility_tools` | key PK, name, description, formula_version, assumptions jsonb, updated_at, status (tiện ích & ngày cập nhật công thức/giả định) |
| `bds.redirects` | id, from_path unique, to_path, status_code (301), reason, created_at (chuyển hướng URL cũ) |

### 3.3 `analytics`

| Bảng | Mục đích / cột chính |
|---|---|
| `analytics.events` | id bigserial, occurred_at, site_key, session_id, visitor_id, user_id, event_type (`page_view`, `property_view`, `article_view`, `utility_use`, `call_click`, `zalo_click`, `lead_submit`, `viewing_book`, `affiliate_click`, ...), entity_type, entity_id, page_path, referrer, utm_source/medium/campaign, device, metadata jsonb, ip_hash |
| `analytics.daily_metrics` | date, site_key, metric, entity_type, entity_id, channel, value — rollup cho báo cáo ngày/tuần |

---

## 4. Trạng thái triển khai (cập nhật mỗi lát cắt)

Ký hiệu: ✅ có code + test, 🟡 code một phần, ❌ chưa làm, ⏭️ bỏ khỏi MVP.

| Hạng mục | Trạng thái | Ghi chú |
|---|---|---|
| Tài liệu sống | ✅ | File này |
| Dọn VPS / backup ngoài VPS / log rotation | ❌ | Việc vận hành, cần người dùng duyệt trước khi đụng VPS; disk prod từng 96% |
| Schema `core`/`bds`/`analytics` (SQLAlchemy models) | ✅ | 43 bảng ORM + DDL `backend/migrations/0001_init.sql`, `0002_chat.sql`, `0003_ai.sql` (rollback `0002_chat_rollback.sql`, `0003_ai_rollback.sql`) |
| Health endpoints | ✅ | `/healthz`, `/readyz`, `/api/health` |
| Auth (register/login/me/profile) + RBAC context | ✅ | Token HMAC/argon2/scrypt tương thích Node; thêm `GET /api/auth/my-team` + `POST /api/auth/join-team` (mã team/cá nhân, chống tự nhập mã mình, chặn super admin); rate limit theo Node: login 10 lần/15 phút theo IP (prod) + khoá email lũy tiến (5 lần→15 phút, 7→30, 10→60), register 10 lần/15 phút, public API 120/phút, chat gửi 30/phút, chat history 120/phút; hỗ trợ `TRUST_PROXY_HOPS`; test 76/76 xanh |
| Properties (admin CRUD, public list/detail) | 🟡 | Lưu bảng chuẩn `bds.properties`, trả JSON tương thích frontend hiện tại; history giá/trạng thái có ghi |
| CRM customers + ghép giỏ hàng + interactions | ✅ | CRUD + SĐT nullable + timeline tương tác + matching khách ↔ giỏ hàng theo ngân sách/khu vực/loại |
| Leads capture + admin list/status | 🟡 | Capture public + convert-to-customer + ghi cuộc gọi đã có; đối chiếu contract frontend chưa xong |
| Sale self-posting + kiểm duyệt + chống trùng + điểm sale | ✅ | Đã có hồ sơ sale + duyệt hồ sơ, xác minh SĐT OTP (dev/admin khi chưa có SMS gateway), hạn mức đăng/sửa/đổi giá/gia hạn theo hạng chất lượng, chặn sale tự đăng công khai, gia hạn tin, chống trùng + cờ spam/nghi giá ảo, hàng đợi kiểm duyệt, báo cáo tin, thông báo, audit log, lịch xem |
| Thông báo + audit log + lịch xem | ✅ | API thông báo cá nhân, audit log admin, viewings CRUD theo phạm vi `appointments.manage` |
| Blog/SEO articles + redirects + sitemap/SSR | ✅ | Đã port API công khai + quản trị bài viết (CRUD, revision, SEO audit, chặn trùng khi publish + Force publish, import markdown, chuyên mục/tag/tác giả tổng hợp), redirect 301 cũ + `bds.redirects` + `slug_history`, sitemap index/pages/properties/projects/posts + cụm đường Nam Hòa Xuân, `robots.txt`, pillar content, **full SSR** (registry 105 trang, meta/OG/Twitter/canonical/JSON-LD, thân trang tin/bài viết/trang tĩnh/404, `/lien-he` tách brand + hotline, private shell noindex cho `/admin` `/my` `/dashboard` `/dang-nhap`, `/p/{slug}` mini landing, `/property-images/...`, share-card), **cổng inventory pillar** (trang mỏng noindex + loại khỏi sitemap, đường/khu-vực lạ 404 HTML); ảnh upload runtime `/blog-covers/*`, `/content-images/*`, `/agent-avatars/*` được FastAPI phục vụ từ `MEDIA_ROOT` (mặc định `public/`), chống traversal; **AI viết bài** đã có thật: prompt engine phân tầng + validator/boilerplate detector, `POST /api/blog/ai/generate`, `POST /api/blog/ai/assist` (continue/rewrite/faq/internal-links/meta-title/meta-description), `GET/POST /api/blog/ai-drafts` chạy nền tạo bài `draft` nguồn `ai_draft` |
| Tiện ích (vay, thuế, giá/m², so sánh, cho thuê, xây dựng, phong thủy) | ✅ | Đã port đủ **18 máy tính** (5 tài chính + 13 phong thủy/tử vi: hướng nhà Bát trạch, mệnh ngũ hành, tuổi mua nhà, la bàn, thước Lỗ Ban, bố trí nhà, lịch âm dương, ngày tốt, giờ hoàng đạo, tuổi vợ chồng, cung mệnh, sao hạn, lá số) + so sánh tin, tổng **24 tiện ích công khai**; quản trị admin hiển thị và bật/tắt đủ 24/24 (đồng bộ admin ↔ công khai) + sửa giả định; có giả định, `formula_version`, `updated_at`, tin gợi ý theo input, event `utility_use`; alias slug `/tien-ich/*`; ẩn dữ liệu năm sinh trong metadata analytics |
| Analytics events + báo cáo + cảnh báo | ✅ | Nhận event công khai đơn/batch + mirror event legacy (`phone_click`→`call_click`, `tool_use`→`utility_use`...), `lead_submit` khi capture lead; báo cáo tổng quan, hiệu quả theo tin/sale/kênh/nguồn/chiến dịch/trang/tiện ích/bài viết, cảnh báo nhiều view không liên hệ / hết hạn còn traffic / giá cũ |
| Affiliate links/vị trí quảng cáo | ✅ | CRUD sản phẩm/link/vị trí quảng cáo, public lọc theo context, redirect `/a/{slug}` ghi `affiliate_click` |
| Settings / shortlinks / inbox / users / team / RBAC | 🟡 | Settings (mask secret + public config; 4 secret `gemini_api_key`/`openai_api_key`/`telegram_bot_token`/`agent_sync_secret` được giải mã khi đọc và mã hoá AES-256-GCM `enc:k1:...` khi lưu, đúng context Node `gemini`/`openai`/`telegram`/`agent_sync`, giữ nguyên ciphertext cũ, không ghi đè bằng rỗng/masked), shortlinks CRUD + redirect `/s/{slug}` + click tracking + alias admin `/api/admin/short-links*` (analytics, xoá cứng) + `GET /api/public/short-links/resolve`, affiliate CRUD + `affiliate_click`, ad slots; users list theo phạm vi + tạo/sửa bảo vệ owner cuối + overview super admin + bulk gán quyền tài nguyên; team directory/ensure-own/leave/members/rotate mã/phân quyền thu hẹp; RBAC matrix + entitlements/grant-plan; thêm API tương thích frontend `/api/dashboard`, `/api/navigation-counts`, `/api/public/seo`, `/api/public/menu-counts`, `/api/public/agents*`, `/api/license/my-license|my-key` (không có key desktop nên `hasKey=false`, trả plan hiệu lực); **inbox cố ý để ngoài MVP** |
| Import legacy `public` → `core`/`bds` + đối chiếu | 🟡 | `backend/scripts/import_legacy.py` idempotent + dry-run + report; map unit test xanh; `backend/scripts/reconcile_legacy.py` đối chiếu **chỉ đọc** (~30 bảng, ID/trường/slug + redirect 301, report JSON, exit 1 khi có blocker, không in giá trị nhạy cảm) + `tests/test_reconcile_legacy.py`; chưa chạy import/đối chiếu trên PostgreSQL thật vì cần người dùng duyệt (inbox/automations/posts cms_records chưa có bảng đích, chỉ báo cáo) |
| Dual-run, đối chiếu & cutover/rollback | 🟡 | Có script đối chiếu + kế hoạch từng bước/tiêu chí go-no-go/rollback ở **mục 9**; chưa chạy trên DB thật/VPS (chờ người dùng duyệt backup + migration) |
| Frontend React: CMS mới, sale portal, tiện ích, báo cáo | 🟡 | Đã nối trang React sale portal, duyệt hồ sơ sale, kiểm duyệt, lịch xem (thêm xoá cứng), báo cáo (thêm tile Lead mới/Khách CRM + biểu đồ 14 ngày), quản trị đủ 24 tiện ích, chuông thông báo; menu AI Content, Lead Magnet, Chatbot, Tự động hoá, Nội dung SEO, AI Agent đã mở lại theo quyền; badge runtime AI trên header lấy từ `/api/dashboard`; xoá cứng CRM/lead/shortlink/user/lịch xem; header công khai ẩn Đăng nhập/Đăng tin đúng trạng thái phiên; form đăng tin/nhãn khu vực/định dạng giá đã sửa theo danh sách bug QA 15/12; `tsc --noEmit` sạch + `vite build` thành công + test nav/menu xanh; đã smoke-test trình duyệt local 9 trang admin + các trang công khai; inbox ngoài MVP |
| Kho API Key AI + AI viết bài | ✅ | Super admin quản lý `GET/POST/PUT/DELETE /api/admin/ai-keys`, `POST /api/admin/ai-keys/test` + `/{id}/test`, `/{id}/reset-usage`: 10 preset provider, mã hoá key AES-256-GCM tương thích định dạng Node (`enc:k1:...`), mask `gsk••••7890`, xoay key theo priority/ưu tiên, tự bỏ qua key hết hạn mức ngày/tháng, ghi usage/lỗi/kiểm tra, gateway `pool` fallback về Gemini/OpenAI/Ollama; AI viết bài port prompt PHASE 25 (style/brand/SEO/validator, banned phrases/headings, chống boilerplate lặp đoạn/heading/câu, FPT dominance), sinh draft kèm SEO audit + duplicate check + tag sync, 6 action assist, hàng đợi ai-drafts nền; frontend modal "Viết bài bằng AI" (giữ Copy Prompt/Dán Markdown) + thanh AI assist trong editor + trang Kho API Key AI; test `tests/test_ai_keys_blog.py` |
| Lily AI chat công khai + chat nội bộ | ✅ | Port `GET/POST /api/public/chat*` (history cookie/query, guest + cookie 30 ngày, trả lời chào/thời tiết/đàm phán/tư vấn BĐS theo giỏ hàng công khai + RAG `docs/rag`, lưu `core.chat_messages`/`core.public_chat_guests`, sản phẩm gợi ý có link slug); AI fallback Gemini → Kira/OpenAI-compatible → Ollama, key lấy từ `core.settings` rồi env/`.env` gốc repo (không log secret); admin `GET /api/chat/guests*`, bật/tắt AI, trả lời tay, xoá phiên, `GET /api/ai/status`, `POST /api/ai/chat`; test `tests/test_public_chat_lily.py` |
| License/agent/heartbeat/ingest/telegram/desktop | ⏭️ | Bỏ hẳn khỏi backend mới |
| Advanced modules cũ | ⏭️ | Bỏ khỏi backend mới |

---

## 5. Nhật ký tiến độ

### 2026-12-15 — Nhận quyết định kiến trúc cuối + chuyển hướng scaffold

- Người dùng chốt kiến trúc CMS lớn FastAPI modular monolith + PostgreSQL nhiều schema (`core`, `bds`, `analytics`, các schema sản phẩm sau này), BĐS là mũi nhọn, bỏ Node sau cutover, CinnamonGo không đụng.
- Cập nhật tài liệu này từ bản “tái dùng schema public” sang thiết kế schema mô-đun mới + import legacy từ `public`.
- Viết lại ORM `backend/app/models.py` theo schema `core`/`bds`/`analytics`; giữ contract API kiểu cũ để frontend hiện tại dùng được.
- Viết `backend/app/security.py`, `responses.py`, `deps.py`, `services/rbac.py`, routers health/auth/properties/public/customers/leads tối thiểu, test pytest SQLite.
- Việc tiếp theo cho agent sau:
  1. Hoàn thiện test cho lát cắt nền (auth, properties, customers, leads, public) và chạy xanh.
  2. Viết DDL migration PostgreSQL (`backend/migrations/0001_init.sql`) khớp ORM + script `import_legacy.py` map dữ liệu từ schema `public` cũ (45 tin, users, customers, blog, shortlinks, settings) giữ nguyên ID/slug/URL.
  3. Lát cắt BĐS sâu: trạng thái duyệt, sale profile/sàn, moderation queue, dedupe, price/status history, sale quality score, thông báo, audit log, viewings.
  4. CRM: matching khách ↔ giỏ hàng, interaction timeline, chống trùng SĐT, lưu khách chưa có SĐT.
  5. Blog/SEO/landing/redirects/SSR/sitemap + tiện ích + analytics events + affiliate + báo cáo/cảnh báo.
  6. API compatibility matrix với `src/services` frontend; sau đó frontend sale portal + CMS mới.
  7. Kế hoạch dual-run, đối chiếu số liệu, cutover nginx, rollback, dọn Node.

> Lưu ý: app Node dùng cache in-memory (xem `server/dbHelper.ts`). Dùng schema riêng `core`/`bds` tránh xung đột; chỉ đọc `public` để import một chiều sang schema mới.

### 2026-12-15 (tiếp) — DDL migration + script import legacy

- Thêm `backend/migrations/0001_init.sql` (39 bảng + index + schema `core`/`bds`/`analytics` + seed `site-bds`).
- Thêm `backend/scripts/import_legacy.py`: đọc schema `public` cũ (chỉ đọc), ghi một chiều sang `core`/`bds` bằng upsert idempotent trong một transaction; `--dry-run` rollback sau khi chạy toàn bộ để kiểm tra constraint và lấy số liệu staged; báo cáo JSON đối chiếu count trước/sau, field chưa map, redirect 301, duplicate phone đã che, cảnh báo dữ liệu mồ côi.
- Nhóm dữ liệu đã map: companies, users (giữ hash argon2/scrypt, plaintext legacy chờ nâng cấp khi login), teams/members, RBAC + overrides, entitlements, settings, properties + images + price/status history + redirects, customers (SĐT nullable, `pending_supplement`), leads + lead_events + lead_tags, viewings (gộp theo SĐT khách/lead), blog (authors/categories/tags/posts/faqs/internal links/revisions/seo audits), shortlinks + clicks.
- Chưa map (chỉ đếm trong báo cáo): `inbox`, `automations`, `posts` collections trong `cms_records`; các bảng legacy không cần cho MVP.
- Thêm `backend/tests/test_import_legacy.py`; toàn bộ pytest backend: **40 passed**.

Cách chạy import (không đụng `public`, không log secret):

```bash
cd backend
# Kiểm tra trước, rollback toàn bộ:
.venv/Scripts/python -m scripts.import_legacy --dry-run --report import-report-dry.json
# Import thật sau khi đã rà báo cáo và có backup:
.venv/Scripts/python -m scripts.import_legacy --report import-report.json
```

Lưu ý vận hành: script tự đổi `postgresql+psycopg://` về `postgresql://`; nếu `LEGACY_DATABASE_URL` không đặt sẽ dùng `DATABASE_URL` cho cả nguồn và đích (đọc `public`, ghi `core`/`bds`/`analytics`). Phải chạy `0001_init.sql` trên DB đích trước; script sẽ dừng với thông báo tiếng Việt nếu thiếu bảng.

### 2026-12-15 (tiếp 2) — Kiểm duyệt BĐS, chống trùng, CRM matching, lịch xem

- Trạng thái tin/kiểm duyệt: `POST /api/properties/{id}/submit`, `/approve`, `/reject`; `GET /api/moderation/queue` (lý do pending/reported/expired/stale_price/missing_images + counts); báo cáo tin `POST /api/public/reports`, `GET /api/reports`, `PUT /api/reports/{id}`. Duyệt tin đặt `approved_at/by`, `expires_at` (+30 ngày mặc định, chỉnh `expires_in_days`), ghi lịch sử trạng thái + audit + thông báo cho chủ tin/team lead.
- Chống trùng: `GET /api/properties/{id}/duplicates` chấm điểm trùng theo dự án/block/lô/diện tích/giá/khu/title; `POST/DELETE /api/properties/{id}/duplicate` đánh dấu/bỏ đánh dấu trùng theo cấu trúc `meta.dedupe` tương thích legacy (`status=duplicate`, `canonical_property_id`, `redirect_approved`), tự động ẩn khỏi public list, noindex + canonical ở trang chi tiết.
- Điểm chất lượng sale: `GET /api/sales/quality`, `GET /api/sales/{user_id}/quality` (công thức minh bạch: duyệt ảnh/tin mới, trừ tin trùng/từ chối/báo cáo).
- Thông báo: `GET /api/notifications`, `POST /api/notifications/{id}/read`, `POST /api/notifications/read-all`. Audit log: `GET /api/audit-logs` (lọc entity/action/actor, chỉ role có `settings.system`).
- CRM: `GET/POST /api/customers/{id}/interactions` (kind call/zalo/meeting/note/viewing, `next_follow_up_at`), `GET /api/customers/{id}/matches` ghép giỏ hàng theo ngân sách/khu vực/loại tài sản.
- Lịch xem: `GET/POST /api/viewings`, `PUT /api/viewings/{id}` theo phạm vi `appointments.manage`; tạo lịch gửi thông báo cho sale phụ trách.
- Thêm test `backend/tests/test_moderation_crm_viewings.py`; toàn bộ pytest backend: **46 passed**.

### 2026-12-15 (tiếp 3) — Settings, shortlinks, affiliate/ad slots

- Settings: `GET /api/public/settings` (chỉ field công khai, có hotline), `GET/PUT /api/settings` (mask secret `••••`, giữ nguyên secret khi client gửi lại placeholder, audit rút gọn không log secret).
- Shortlinks: `GET/POST /api/shortlinks`, `PUT/DELETE /api/shortlinks/{id}` (theo phạm vi `shortlink.manage`), `GET /api/shortlinks/{id}/clicks`; redirect `GET /s/{slug}` (302, nối UTM, chặn link tắt/hết hạn, ghi `ShortLinkClick` + event `shortlink_click`).
- Affiliate/quảng cáo: CRUD `/api/affiliate/products`, `/api/affiliate/links`, `/api/ad-slots`; public `/api/public/affiliate`, `/api/public/ad-slots`; redirect `GET /a/{slug}` ghi event `affiliate_click`.
- Thêm service `app/services/analytics.py` (`record_event`) để các lát cắt sau dùng chung.
- Thêm test `backend/tests/test_settings_shortlinks_affiliate.py`; toàn bộ pytest backend: **49 passed**.

### 2026-12-15 (tiếp 4) — Tiện ích kéo traffic

- Danh sách/chi tiết công khai: `GET /api/public/utilities`, `GET /api/public/utilities/{tool_key}` (kèm hotline `0947 92 43 43`).
- 5 máy tính deterministic kèm giả định + `formula_version` + `updated_at`: `loan` (dư nợ giảm dần), `transfer-tax` (trước bạ 0,5% + TNCN 2% + phí công chứng 0,1% + lệ phí 500k), `price-per-m2`, `rental-yield` (trống 5% + chi phí vận hành 5%), `construction-cost` (3 gói basic/standard/premium).
- `POST /api/public/utilities/{tool_key}/calculate`: tính toán, gắn tin công khai gợi ý theo ngân sách/khu vực/loại tài sản, ghi event `utility_use` (kèm tool_key/formula_version/inputs) và trả hotline; validate tiếng Việt rõ ràng.
- So sánh tin: `POST /api/public/utilities/compare-properties` (2–4 tin public, nhận `property_ids` hoặc `property_a_id`/`property_b_id`), tính giá/m², chỉ ra tin rẻ nhất và giá/m² thấp nhất.
- Admin: `GET /api/utilities`, `PUT /api/utilities/{tool_key}` (quyền `settings.system`) sửa tên/mô tả/formula_version/bật tắt/merge giả định, ghi audit `utility_tool`.
- Thêm `backend/app/services/utilities.py`, `backend/app/routers/utilities.py`, đăng ký trong `app/main.py`; thêm test `backend/tests/test_utilities.py`; toàn bộ pytest backend: **52 passed**.

### 2026-12-15 (tiếp 5) — Đo lường, báo cáo hiệu quả và cảnh báo

- Nhận event công khai: `POST /api/public/events` và `POST /api/public/events/batch` (tối đa 50 event/lần), hỗ trợ alias camelCase, chuẩn hoá loại event (`phone_click`→`call_click`, `tool_use`→`utility_use`, `generate_lead`→`lead_submit`...), gộp metadata (khu vực/ngân sách/nguồn/kênh...), hash IP muối, nhận diện thiết bị từ User-Agent.
- Mirror event cũ: `POST /api/public/leads/event` vẫn ghi `LeadEvent` như cũ, đồng thời ghi `AnalyticsEvent` cho click điện thoại/Zalo/tool... (bỏ qua `generate_lead` để tránh trùng); `process_lead_capture` ghi `lead_submit` gắn `property_id`/`article_id`/`utility_key`.
- Báo cáo quản trị (quyền `property.distribute`, team lead chỉ thấy dữ liệu tin thuộc phạm vi):
  - `GET /api/analytics/overview?days=&from=&to=&site_key=`: tổng event/view/action/lead/cuộc gọi/Zalo/tiện ích/khách, theo loại event, theo ngày, theo nguồn/kênh/trang, top tin/tiện ích/bài viết.
  - `GET /api/analytics/effectiveness?group_by=property|sale|article|utility|channel|source|campaign|page&channel=&limit=`: tỷ lệ liên hệ/lead và điểm hiệu quả theo từng nhóm; alias `listing`→`property`, `content`→`page`, `entity_type` tương thích `group_by`.
  - `GET /api/analytics/alerts?min_views=&stale_days=&days=&limit=`: cảnh báo `high_views_no_contact`, `expired_with_traffic`, `stale_price`, tự hết cảnh báo khi có cuộc gọi/lead.
- Thêm `backend/app/routers/analytics.py`, `backend/app/services/reports.py`; bổ sung helper trong `services/analytics.py`; thêm test `backend/tests/test_analytics_reports.py`; toàn bộ pytest backend: **56 passed**.

### 2026-12-15 (tiếp 6) — Hồ sơ sale, xác minh SĐT, hạn mức đăng và chống spam

- Hồ sơ sale lưu trong `core.users.data["sale_profile"]` (không đổi schema, không cần migration mới): `GET/PUT /api/sales/profile`, `POST /api/sales/profile/submit` (bắt buộc có SĐT, đã xác minh, khu vực hoạt động; gửi thông báo cho quản trị), `GET /api/sales/limits`.
- Xác minh SĐT: `POST /api/sales/phone/send-code` (mã 6 số băm HMAC-SHA256, TTL 10 phút, chống gửi lại 60 giây, tối đa 5 lần thử), `POST /api/sales/phone/verify`. Chưa tích hợp SMS/Zalo ZNS: ngoài production trả `dev_code`, ở production trả `delivery="manual"` để quản trị xác minh tay bằng `POST /api/sales/{user_id}/verify-phone`. Đổi SĐT trong hồ sơ sẽ reset `phone_verified_at` và xoá mã đang chờ.
- Duyệt hồ sơ sale: `GET /api/sales`, `POST /api/sales/{user_id}/approve`, `POST /api/sales/{user_id}/reject` (bắt buộc lý do) theo phạm vi team/quản trị, ghi audit + thông báo `sale_profile_*`/`phone_verified`.
- Cổng xuất bản: sale (`member`, `independent`, `pending_member`) phải có hồ sơ được duyệt (`SALE_NOT_APPROVED`) và SĐT xác minh (`PHONE_NOT_VERIFIED`) mới `submit`/`renew` được; tin sale tạo mới luôn ở `pending` (trừ `draft`), không thể tự đặt `available` (`MODERATION_REQUIRED`).
- Hạn mức theo hạng chất lượng A/B/C/D: số tin đang hoạt động (`POSTING_LIMIT_ACTIVE`), số tin tạo trong 24h (`POSTING_LIMIT_DAILY`), số lần sửa/tin/24h (`EDIT_LIMIT`), số lần đổi giá/tin/24h (`PRICE_EDIT_LIMIT`), số lần gia hạn/24h (`RENEW_LIMIT`); quản trị/owner không bị giới hạn.
- Gia hạn tin: `POST /api/properties/{id}/renew` — chỉ tin `available`/`expired`, tin còn hạn hơn 3 ngày bị từ chối, đặt lại `expires_at` theo `listing_expiry_days`, ghi lịch sử + audit `renew`.
- Chống spam (`services/spam.py`): gắn `meta.spam_flags` + trả `spam_flags` trong DTO — `bait_price` (giá/m² < 55% trung vị tin tương đương cùng khu/dự án), `duplicate_content` (trùng tiêu đề/mô tả đã chuẩn hoá), `spam_content` (≥2 SĐT hoặc ≥2 URL); hàng đợi kiểm duyệt thêm lý do `spam_suspect`.
- Thêm `backend/app/services/sales.py`, `backend/app/services/spam.py`, `backend/app/routers/sales.py`, test `backend/tests/test_sales_profile_limits_spam.py`; toàn bộ pytest backend: **62 passed**.

### 2026-12-15 (tiếp 7) — Blog/SEO + users/team/RBAC/entitlements (hoàn tất backend MVP)

- Blog/SEO: thêm `app/services/articles.py`, `app/routers/blog.py`, `app/routers/seo.py`; giữ contract cũ cho `/api/public/blog/posts`, `/api/public/blog/posts/{slug}` (bỏ nội dung khỏi list), `/api/public/blog/categories`, `/api/blog/posts*` (list/create/get/update/delete, audit, duplicate-check, publish chặn trùng 422 + `force`, suggest, import-markdown, revisions, seo-audits), `/api/blog/categories*`, `/api/blog/tags`, `/api/blog/authors`, upload ảnh bìa/nội dung, parse-markdown, preview-checks. Chưa có bảng `Author`/`ArticleAiDraft`: tác giả tổng hợp từ bài viết + user quản trị, các endpoint `/api/blog/ai/*` và `ai-drafts` trả 501 có thông báo tiếng Việt.
- SEO: `/robots.txt`, `/sitemap.xml`, `/sitemap-index.xml`, `/sitemap-pages.xml`, `/sitemap-properties.xml`, `/sitemap-projects.xml`, `/sitemap-posts.xml`, `/api/public/pillar-content`; redirect 301 cho bản đồ cũ + pillar + `/bds-da-nang/{slug}` + `/listings?property=` + `bds.redirects` + `slug_history`; catch-all trả JSON 404 cho `/api/*` và 404 "Not found" còn lại. Danh sách trang tĩnh lấy từ registry cũ; **chưa port full SSR và cổng inventory pillar**, chỉ trả dữ liệu/sitemap.
- Users/team/RBAC/entitlements: thêm `app/routers/users.py`, `app/routers/team.py`, `app/routers/rbac_admin.py`, `app/services/team.py`; `GET/POST/PUT /api/users*` (scope theo role/company/team, chặn tự vô hiệu hoá, bảo vệ owner cuối cùng, bậc Administrator chỉ cho owner, bump `token_version` khi đổi mật khẩu/role/status, overview chỉ super admin — wallet/license/giao dịch trả rỗng vì chưa port), `POST /api/member-permissions/bulk` (customers/properties/leads; posts chưa có trường gán trên model nên no-op), `GET /api/team/directory`, `POST /api/team/ensure-own|leave|rotate-referral-code`, `GET/PATCH/DELETE /api/team/members*`, `GET/PUT /api/team/permissions` (chỉ thu hẹp so với quyền member), `GET /api/auth/my-team`, `POST /api/auth/join-team`, `GET/PUT /api/rbac/matrix` (lần PUT đầu tự seed đủ ma trận mặc định nếu bảng rỗng), `GET/POST /api/entitlements`, `POST /api/entitlements/grant-plan`, `DELETE /api/entitlements/{id}`.
- Không cần migration mới: các bảng `core.users/teams/team_members/role_permissions/team_permission_overrides/entitlements` và `bds.articles/.../redirects` đã có trong `0001_init.sql`.
- Thêm test `backend/tests/test_blog_seo.py` (6 test) và `backend/tests/test_users_team_rbac.py` (8 test); toàn bộ pytest backend: **76 passed**.
- Còn lại trước cutover: frontend React (chưa đụng `src/`), full SSR + cổng inventory pillar, AI content tools, wallet/inbox, chạy import legacy thật trên PostgreSQL + dual-run/đối chiếu, dọn VPS (cần người dùng duyệt). Chưa commit/push/deploy.

### 2026-12-15 (tiếp 8) — API tương thích frontend React hiện tại

- Dashboard/điều hướng: `GET /api/dashboard` trả đúng shape `h052_executive_command` (`hero`, `snapshot`, `insights`, `recommendations`, `attention`, `quickActions`, `kpis: []`) theo phạm vi quyền; `GET /api/navigation-counts` đếm properties/crm/investorLeads/posts/notifications theo phạm vi.
- Công khai: `GET /api/public/seo` (keywords từ hashtag tin đăng + mặc định), `GET /api/public/menu-counts` (đếm 23 trang pillar + cụm đường Nam Hòa Xuân nhóm Kiều Phụng/Cổ Mân/Nhân Hòa/Bá Tùng), `GET /api/public/agents`, `/api/public/agents/by-user/{id}`, `/api/public/agents/{slug}` (chỉ hồ sơ bật công khai, không phải test/placeholder, có tin công khai).
- Shortlink: alias admin `GET/POST /api/admin/short-links`, `PATCH/DELETE /api/admin/short-links/{id}` (xoá cứng), `GET /api/admin/short-links/{id}/analytics` (total/unique/by_device/by_browser/by_referer/recent_clicks), `short_url`; `GET /api/public/short-links/resolve` tạo/tái dùng shortlink theo tin/bài viết với slug gợi ý kiểu cũ và thông báo lỗi tiếng Việt.
- License: `GET /api/license/my-license` và `/my-key` trả `hasKey=false` + plan/features hiệu lực (platform root cho owner, entitlement có `tool.exe`/`*`, còn lại `none`); `POST /api/license/request-pem` trả 501 tiếng Việt (403 `PENDING_MEMBER` nếu tài khoản chờ duyệt); `POST /api/license/upgrade-plan` trả 501 (Desktop Agent ngoài MVP).
- Thêm `app/services/pillars.py`, `app/routers/dashboard.py`, test `backend/tests/test_frontend_compat.py` (4 test); toàn bộ pytest backend: **80 passed**.

### 2026-12-15 (tiếp 9) — Full SSR + cổng inventory pillar

- Sao chép registry SEO 105 trang (`src/seo/data/seoContentRegistry.ts`) sang `backend/app/services/seo_registry.json`; thêm `backend/app/services/ssr.py` render `dist/index.html` (fallback shell tối thiểu nếu chưa build), thay head SEO cũ bằng thẻ `data-seo-ssr="1"` (title, description, keywords, robots/googlebot, OG/Twitter, canonical, JSON-LD, preload hero AVIF ở trang chủ), chèn thân SSR semantic vào `#root` (`data-ssr="1"`).
- SEO resolve theo loại trang: trang tĩnh/pillar theo registry; chi tiết tin theo `ai_posts.seo` hoặc công thức dự phòng, canonical theo slug hiện tại (lệch slug 301), tin trùng có `redirect_approved` 301 về tin gốc, tin bán/đặt cọc/hết hạn/trùng 200 noindex, tin ẩn 404 HTML; bài viết theo dữ liệu Article/Category/Tag/FAQ (draft hoặc không indexable 404); hồ sơ môi giới `/moi-gioi/{slug}`; 404 tự canonical `noindex, nofollow`; `?property=` ở trang chủ 301 về tin công khai; `/lien-he` dùng brand Hằng Lê BĐS Đà Nẵng + hotline `0947 92 43 43` cho cả CTA lẫn JSON-LD.
- JSON-LD đủ bộ: RealEstateAgent, WebSite, LocalBusiness, BreadcrumbList, Person, FAQPage, WebApplication, Article, tin đăng gồm Place + Apartment/LandmarksOrHistoricalBuildings/Residence + Product; escape `<` trong script.
- Cổng inventory pillar: `services/pillars.py` thêm `is_pillar_seo_path`, `is_pillar_listing_path`, `get_pillar_page`, `get_road_cluster`, `road_cluster_to_def`; trang pillar/cluster/đường chưa đủ `min_listings` trả 200 `noindex, follow` và bị loại khỏi sitemap; cụm đường đủ ≥3 tin sinh trang `/nam-hoa-xuan/duong/{slug}` với heading/FAQ/breadcrumb + lastmod; đường/khu-vực/dự án lạ hoặc facet không hợp lệ trả 404 HTML (trừ slug tin lạ ở cấp 1).
- Bộ lọc tin (`q,type,ht,transaction,price,gia,area,dt,project,district,location,zone,kv,page`) → `noindex, follow`; tham số tracking (`utm_*`, `fbclid`) giữ index bình thường.
- Route legacy bổ sung: `GET /api/public/properties/{slug}/share-card` (JSON dữ liệu card chia sẻ, hotline/Zalo từ settings), `GET /property-images/{id}/{index}.jpg` (giải mã data-url hoặc chuyển hướng, tin ẩn/bán 404), `GET /p/{slug}` mini landing (noindex,follow, thiếu tin 302 `/`, trùng chưa duyệt redirect 302 về canonical).
- Sitemap: thêm toàn bộ trang registry (tách `/du-an/` vào sitemap-projects), cụm đường Nam Hòa Xuân, vẫn giữ gate pillar + `PROJECT_SLUGS`; redirect DB + `slug_history` ưu tiên trước SSR; `/api/*` lạ vẫn JSON 404.
- Không đổi schema nên không cần migration mới. Thêm `backend/tests/test_ssr.py` (4 test nhóm: trang chủ/liên hệ/tĩnh/private, tin/bài viết/404/XSS, cổng pillar + sitemap + cụm đường, noindex bộ lọc + share-card + mini landing); toàn bộ pytest backend: **84 passed**.
- Chưa đụng DB thật/production, chưa commit/push/deploy. Việc còn lại: tiện ích phong thủy/tử vi backend, frontend React (sale portal/kiểm duyệt/lịch xem/báo cáo/tiện ích + ẩn module loại bỏ), AI content tools, dual-run/đối chiếu legacy + kế hoạch cutover/rollback, dọn VPS (chờ người dùng duyệt).

### 2026-12-15 (tiếp 10) — Tiện ích phong thủy/tử vi backend

- Thêm `backend/app/services/occult.py`: port thuần Python các công thức legacy (`formulas.ts`) không I/O — can chi/nạp âm, cung mệnh Bát trạch, 8 hướng, la bàn, Lỗ Ban, lịch âm Việt Nam UTC+7 (thuật toán Hồ Ngọc Đức), trực ngày, giờ hoàng đạo, Kim Lâu/Hoang Ốc/Tam Tai, sao hạn, quan hệ ngũ hành. Can chi ngày khớp công thức frontend cũ (`floor(UTC-midnight days + 2440587.5)`).
- Mở rộng `DEFAULT_UTILITY_TOOLS` từ 5 lên **18 tiện ích**: `house-direction`, `menh-ngu-hanh`, `tuoi-mua-nha`, `compass`, `lo-ban`, `bo-tri-nha`, `lunar-date`, `good-days`, `auspicious-hours`, `couple-age`, `cung-menh`, `sao-han`, `la-so`; mỗi tiện ích có `formula_version`, `assumptions` (năm 1900–2100, giới tính, múi giờ, chính sách tháng nhuận, ghi chú tham khảo), `inputs` metadata, validate lỗi tiếng Việt.
- Thêm alias slug `/tien-ich/*` (`huong-nha-theo-tuoi`, `lich-am-duong`, `thuoc-lo-ban`, ...) để `GET/calculate/PUT /api/utilities*` nhận cả key chuẩn lẫn slug; response trả `key` chuẩn + `slug`; event `utility_use` và audit dùng key chuẩn, `page_path` mặc định theo slug.
- Riêng tư: với 13 tiện ích phong thủy/tử vi, metadata event `utility_use` ghi `{"redacted": true}` thay vì năm sinh/ngày sinh/giới tính (response tính toán vẫn trả `inputs` như cũ).
- Không đổi schema nên không cần migration mới. Cập nhật `tests/test_utilities.py` (18 key, 17 public sau khi tắt 1) + thêm `tests/test_utilities_occult.py` (6 test: lịch âm ngày lễ/nhuận, can chi ngày legacy, danh mục/alias, 13 máy tính happy path, validate + che dữ liệu analytics, admin sửa qua slug + audit); toàn bộ pytest backend: **90 passed**.
- Chưa đụng DB thật/production, chưa commit/push/deploy. Việc còn lại: frontend React (sale portal/kiểm duyệt/lịch xem/báo cáo/tiện ích + ẩn module loại bỏ), AI content tools, dual-run/đối chiếu legacy + kế hoạch cutover/rollback, dọn VPS (chờ người dùng duyệt).

### 2026-12-15 (tiếp 11) — Frontend React: sale portal, kiểm duyệt, lịch xem, báo cáo, tiện ích + ẩn module ngoài MVP

- Nối các trang React có sẵn vào `src/App.tsx`, `src/app/navigation/tabPaths.ts`, `sidebarConfig.ts`, `AdminSidebar.tsx`: `moderation` (kiểm duyệt tin), `reports` (báo cáo hiệu quả), `viewings` (lịch xem), `sales` (duyệt hồ sơ sale), `sale-portal` (hồ sơ sale cá nhân), `utilities` (quản trị giả định/bật tắt tiện ích — thêm mới `src/features/utilities/pages/UtilitiesAdminPage.tsx`, form thật `<select>` active/inactive + sửa giả định JSON có validate). Quyền theo `property.distribute` / `appointments.manage` / `users.manage` / `settings.system`; route dùng sẵn `/admin/:menu`, `/my/:menu`.
- Ẩn khỏi menu các module ngoài MVP: `lead-magnet-content`, `ai-content`, `posts` (MXH), `chatbot`, `automations`, submenu AI Agent và khối Sandbox/run-demo; thêm `EXCLUDED_MVP_TABS` + `normalizeStoredTab` đưa tab lưu cũ về `dashboard`; bỏ nút “Sinh Content” cũ trong danh mục tin (callback `onOpenAiContent` thành optional); giữ nguyên slug cũ cho URL tương thích.
- Thêm `src/components/admin/NotificationBell.tsx` vào `AdminHeader` (poll 45s, đánh dấu đọc/tất cả, chuẩn hoá link sâu `/admin/sales/<id>` → `?userId=`, `/admin/moderation/<id>`, `/my/properties/<id>` về route một đoạn hiện có).
- Kiểm tra: `npm run lint` (`tsc --noEmit`) sạch; `vitest run tests/baseline/navigationRoutes.test.ts tests/seo/menuConfig.test.ts` **18 passed**. Chưa smoke-test UI trên trình duyệt trong lát cắt này, chưa commit/push/deploy.

### 2026-12-15 (tiếp 12) — Đối chiếu legacy chỉ đọc + kế hoạch dual-run/cutover/rollback

- Thêm `backend/scripts/reconcile_legacy.py`: mở kết nối `read_only=True`, chỉ SELECT, so sánh legacy `public.*` với `core`/`bds`: bộ ID từng bảng (kể cả bảng con ảnh/lịch sử/lead events/tags/article children/shortlink clicks), đối chiếu trường nghiệp vụ qua lại sau khi map (properties, users, customers, leads, articles, short_links — bỏ qua timestamp sinh mặc định, chuẩn hoá Decimal/datetime/JSON), kiểm tra slug tin theo `build_property_slug_plan` + `bds.redirects` 301 (slug lệch phải có redirect che), phát hiện bản ghi thiếu/lệch trường/redirect thiếu = blocker, bản ghi thêm ngoài legacy = warning; report JSON không in URL/password/token/giá trị trường, chỉ key + tên trường lệch; CLI `--source-url --target-url --legacy-schema --sample-limit --report`, exit 1 khi còn blocker.
- Thêm `backend/tests/test_reconcile_legacy.py` (10 test: chuẩn hoá giá trị, diff trường, ID thiếu/thừa, composite key, kiểm tra slug/redirect, tổng hợp verdict, redact DSN khi lỗi).
- Bổ sung **mục 9** vào tài liệu này: quy trình 7 bước từ backup/migration DDL/dry-run/import/idempotent/reconcile/dual-run/cutover nginx/rollback 7 ngày + điểm phê duyệt bắt buộc của chủ dữ liệu; không tự chạy trên DB thật hay VPS.
- Chạy lại toàn bộ pytest backend: **100 passed**, frontend `npm run lint` sạch, 18 test nav/menu xanh. Chưa đụng DB thật/production, chưa commit/push/deploy.
- Chạy thử thật trên **DB clone local** (`real_estate_ai_refactor_local`, tạo từ bản sao `real_estate_ai_prod`, không sửa DB nguồn): migration `0001_init.sql` (core 16, bds 21, analytics 2 bảng), `import_legacy` dry-run + thật 2 lần (counts ổn định, 37 tin, 4 user, 23 khách, 12 lead, 9 bài, 1361 click), `reconcile_legacy` → `ok: true`, 0 blocker/warning. Phát hiện và sửa lỗi thật: cột `bds.properties`/`bds.leads` tên `metadata` (không phải `meta`) — sửa `map_property_row`/`map_lead_row` + test + `reconcile_legacy`; pytest vẫn 100 passed. Thêm proxy `/api` + `/property-images` → `127.0.0.1:3101` trong `vite.config.ts` để chạy local Vite (5173) + FastAPI (3101).
- Sửa lỗi UI local mất CSS khi mở trực tiếp FastAPI (3101): SSR trả `dist/index.html` trỏ `/assets/*` nhưng FastAPI không phục vụ file tĩnh nên 404. Thêm `_serve_dist_file` trong `backend/app/routers/seo.py` (chặn traversal, bỏ qua `.html`/`.cjs`/`.map`, cache immutable cho `/assets/*`, 1 ngày cho asset gốc); build lại bundle mới bằng `npx vite build` và khởi động lại uvicorn (`_TEMPLATE_CACHE` đọc `dist/index.html` lúc khởi động). Đã kiểm chứng cả 5173 và 3101 render đúng CSS; `pytest` 100 passed.

### 2026-12-15 (tiếp 13) — Sửa 9 lỗi admin local theo phản hồi người dùng

- Nguyên nhân chung lỗi trắng trang/loop ở admin: `showToast` tạo mới mỗi render nhưng truyền vào `onNotify` nằm trong deps `useCallback/useEffect` của trang con → vòng lặp fetch/notify. Sửa `showToast` bằng `useCallback(..., [])` trong `src/App.tsx` và dùng ref cho `notifyRef` ở `IntegrationsPage`.
- `/admin/integrations`: thêm API `GET /api/channels` trả danh sách kênh; trang render đủ danh sách kênh, không lỗi console.
- `/admin/dashboard`: viết lại `ExecutiveKpiGrid` sang tiếng Việt, gọn theo khối (Tóm tắt nhanh, Chỉ số chính, Nhận định, Việc nên làm, Cần chú ý), có empty state rõ; sửa link backend dashboard trỏ `/admin/moderation` thay vì route cũ.
- `/admin/crm`: `CustomersPage` mặc định dạng danh sách (bảng) có toggle Danh sách/Thẻ.
- `/admin/listing-dedupe`: render lại các cụm nghi trùng; tối ưu hiệu năng `backend/app/services/dedupe.py` bằng cache `lru_cache` cho `compute_simhash` và tokens (candidates 6.4s → ~0.3s, report 4.1s → ~0.09s).
- `/admin/moderation`: thêm tab **Chính sách duyệt** (roles cần duyệt + cấp bậc agent được miễn, chỉ Super Admin sửa được, có audit); API `GET/PUT /api/moderation/policy` validate role/tier, trả lỗi tiếng Việt; đã bấm lưu thành công trên trình duyệt.
- `/admin/users`: tải đủ 4 user + nạp token + cấp quyền tài nguyên, không lỗi.
- Menu: gom `users` + `sales` + `sale-portal` vào nhóm cha **Người dùng & Sale** dạng submenu thu gọn/mở rộng trong `AdminSidebar`; đã kiểm tra hiển thị 3 mục con.
- `/admin/settings`: chia 2 mục lớn **[1] Cấu hình toàn hệ thống** (website, hotline, hạn tin, duyệt tin & OTP, chống trùng) và **[2] Cấu hình chỉ dùng cho tài khoản admin và team admin** (AI, API key, Telegram, đồng bộ VPS); vẫn một nút lưu chung.
- Kiểm tra: `npx tsc --noEmit` sạch, `pytest -q` **105 passed** (thêm `backend/tests/test_admin_refactor_endpoints.py` cho channels/policy/wallet/users/sales/agent-sync/dedupe), đã smoke-test trực tiếp trên trình duyệt các trang dashboard, integrations, crm, listing-dedupe, moderation (3 tab), users, sales, sale-portal, settings — không lỗi console. Chưa commit/push/deploy; chưa đụng DB thật/production.

### 2026-12-15 (tiếp 14) — Chống trùng tin chỉ trong cùng một tài khoản

- Chống trùng tin đăng chỉ so trong nội bộ cùng một tài khoản đăng tin (A trùng A mới tính; A trùng B là bình thường): thêm `owner_key` (theo thứ tự `meta.first_sale_user_id` → `created_by_user_id` → `owner_user_id`) vào đầu vào chấm điểm của `backend/app/services/dedupe.py`, `is_dedupe_candidate` loại mọi cặp khác chủ → cả quét cụm, báo cáo, cảnh báo lúc tạo tin và `dedupe/check` đều bỏ qua trùng chéo tài khoản; `merge_listings` chặn gộp chéo tài khoản (400, tiếng Việt).
- `dedupe/check` gán chủ của draft theo user đang đăng khi draft không khai báo chủ. Đồng bộ cùng quy tắc cho `backend/app/services/moderation.py` (`find_duplicate_candidates`, `mark_duplicate` chặn đánh dấu chéo tài khoản) và `backend/app/services/spam.py` (cờ `duplicate_content` chỉ so trong cùng tài khoản).
- Cập nhật chữ hiển thị: `ListingDedupePage`, `SystemSettingsPage` (mục chống trùng trong cùng tài khoản), `DuplicateWarningModal`.
- Test: thêm `test_dedupe_is_scoped_to_same_account` trong `backend/tests/test_admin_refactor_endpoints.py` (cụm A-A được tạo, B bị loại, đánh dấu/gộp chéo tài khoản bị 400). `pytest -q` **106 passed**, `npx tsc --noEmit` sạch, `npx vite build` thành công. Local DB: cụm nghi trùng giảm 6 → 4, cả 4 đều cùng một tài khoản; đã xem `/admin/listing-dedupe` trên trình duyệt với nội dung mới. Chưa commit/push/deploy; chưa đụng DB thật/production.

### 2026-12-15 (tiếp 15) — Khôi phục cấp bậc tài khoản (Admin / Member VIP / Member normal)

- Chuyển toàn bộ thay đổi đang làm về nhánh `refactor/python-react-mvp` (tracking `origin/refactor/python-react-mvp`); đưa `master` local về đúng `origin/master` (`a745b6b`), không mất thay đổi nào.
- Backend: thêm `resolve_account_tier` / `resolve_account_tiers` trong `backend/app/services/auth_service.py` suy ra `account_tier` từ vai trò + gói đang hiệu lực: `admin` (owner/super_admin/company), `vip` (member có entitlement `pro`/`enterprise`/`platform_root` còn hạn), còn lại `normal`. Trả thêm trường `account_tier` (additive) ở `/api/users`, `/api/users/{id}/overview`, `/api/auth/me`, login, profile và các response user khác; `list_users` gom entitlement một query cho cả danh sách.
- Frontend: thêm `AccountTier` vào `src/types.ts`, helper `resolveAccountTier/getAccountTierLabel/getAccountTierBadgeClass` trong `src/features/users/userDisplay.ts`; `/admin/users` có thêm cột **Cấp bậc**, bộ lọc cấp bậc và 6 thẻ tổng quan (Tổng, Đang hoạt động, Admin, Member VIP, Member normal, Tạm khóa), tìm kiếm theo cấp bậc; badge cấp bậc cũng hiển thị trong drawer chi tiết user và hồ sơ cá nhân (`AdminProfilePanel`). Cấp bậc tự cập nhật theo gói được cấp/thu hồi và hết hạn, không cần migration DB.
- Test/kiểm chứng: thêm `test_account_tier_matches_role_and_active_plan` (owner/company → admin, member thường, member có pro còn hạn → vip, entitlement hết hạn → normal; kiểm tra cả `/api/auth/me`, login và overview). `pytest -q` **107 passed**, `npx tsc --noEmit` sạch, `npx vite build` thành công. Local API trả đúng `admin` cho owner, `vip` cho 2 member có gói, `normal` cho member còn lại; đã xem `/admin/users` trên trình duyệt thấy đủ cột Cấp bậc, thẻ thống kê và giá trị từng dòng. Chưa commit/push/deploy; chưa đụng DB thật/production.

### 2026-12-15 (tiếp 16) — Danh sách `/admin/users` gọn, không tràn ngang

- Sửa lỗi UI danh sách user: bỏ bảng `min-w-[1180px]` (bị tràn ngang 1289px trong khung 499px ở màn hẹp); thay bằng danh sách hàng responsive (`src/features/users/pages/UsersPage.tsx`) chỉ hiển thị vừa đủ: avatar + tên/email, badge Cấp bậc, badge trạng thái tiếng Việt (Đang hoạt động / Tạm khóa), và nút Xem · Sửa · Tạm khóa/Kích hoạt; trên desktop hàng dàn ngang, trên mobile tự xuống dòng, không còn cuộn ngang.
- Chuyển thông tin chi tiết khỏi danh sách sang view/edit: drawer chi tiết (`UserDetailDrawer.tsx`) có thêm nút **Cấp gói dịch vụ** và **Nạp / Trừ token** cho owner (mở modal đè lên drawer, tự làm mới drawer sau khi cấp gói/điều chỉnh token); modal Sửa (`EditUserModal.tsx`) hiển thị tóm tắt Cấp bậc, Công ty (owner có thêm Gói dịch vụ + HSD, Ví token), và có `max-h-[90vh] overflow-y-auto` để không bị cắt chân trên màn thấp.
- Gọn phần đầu trang: bảng chờ duyệt nạp token rút gọn khi trống, 6 thẻ thống kê còn 3 cột trên mobile, bộ lọc/tìm kiếm gọn 2 dòng; sửa chuỗi thông báo tiếng Việt có dấu cho cập nhật trạng thái/tài khoản.
- Kiểm chứng: `npx tsc --noEmit` sạch, `npx vite build` thành công (không đổi backend). Trình duyệt local 525×593: `docScrollWidth = 525`, danh sách rộng 499px đủ 4 hàng; mở drawer thấy nút Cấp gói/Nạp-Trừ, modal Cấp gói đè đúng trên drawer; modal Sửa hiển thị tóm tắt và fits viewport (534px/593px, cuộn được); không có lỗi console. Server local 3101 đang chạy. Chưa commit/push/deploy; chưa đụng DB thật/production.

### 2026-12-15 (tiếp 19) — Danh sách `/admin/properties` gọn trên mobile

- Mobile mặc định mở kiểu danh sách (nếu chưa từng chọn kiểu hiển thị); bảng desktop (`min-w-[1040px]`) được ẩn dưới `md`, thay bằng dòng tin gọn: ảnh 64px, tiêu đề 2 dòng, giá bên phải, vị trí, badge trạng thái/diện tích/hình thức/nổi bật, người đăng + lượt xem, hàng nút thao tác icon gọn.
- Bộ lọc 7 ô trên mobile thu gọn sau nút **Bộ lọc** (cạnh ô tìm BĐS), tự hiện khi có tiêu chí đang lọc; desktop giữ nguyên lưới đầy đủ. Phân trang gọn 1 dòng (ẩn chữ Trước/Sau trên mobile). Thẻ dạng lưới mobile thu gọn ảnh `16/10`, ẩn phần mô tả/đặc điểm/ghi chú ít quan trọng dưới `md`, nút thao tác chỉ còn icon có tooltip.
- Kiểm chứng: `npx tsc --noEmit` sạch, `npx vite build` thành công; trình duyệt local 525×593 không tràn ngang (`docW=525`), danh sách hiện ngay gần đầu trang, nút Bộ lọc mở/đóng đúng, đổi Thẻ/Danh sách đều gọn. Chưa commit/push/deploy.

### 2026-12-15 (tiếp 18) — Khôi phục Lily AI tư vấn bán hàng (public chat + admin chat) trong FastAPI

- **Nguyên nhân:** FastAPI chưa có route `/api/public/chat*` nên widget Lily gọi POST bị rơi vào catch-all SSR/SEO → 405 Method Not Allowed; backend mới cũng chưa có bảng chat, RAG hay client AI provider.
- **Backend:** thêm model/bảng additive `core.chat_messages` + `core.public_chat_guests` (`backend/app/models.py`, `backend/migrations/0002_chat.sql`, rollback `backend/migrations/0002_chat_rollback.sql`); port helper xếp hạng/gợi ý tin (`backend/app/services/chat_helpers.py`), RAG đọc `docs/rag` 60s cache (`backend/app/services/rag_knowledge.py`), client AI fallback Gemini → OpenAI-compatible (Kira) → Ollama đọc key từ `core.settings`/env/`.env` gốc repo không log secret (`backend/app/services/ai.py`), lưu trữ chat + tạo khách `guest-<session_id>` (`backend/app/services/chat.py`), router `backend/app/routers/chat.py` gồm public chat (history/guest/chat, cookie `chat_session_id`, phone mask, huỷ tin khi admin tắt AI, gợi ý tin kèm link slug, fallback khi AI lỗi), admin chat (`/api/chat/guests*`, bật/tắt AI, gửi tin tay, xoá phiên), nội bộ (`/api/ai/chat`, `/api/ai/status`); đăng ký router trong `backend/app/main.py`.
- **Migration local:** backup `pg_dump -Fc` ra `/tmp` trước khi chạy; áp `0002_chat.sql` lên DB local `real_estate_ai_refactor_local` chỉ tạo thêm 2 bảng `core.*` (không đụng schema `public`), số dòng `bds.properties` (38), `bds.crm_customers` (25), `public.chat_history` (59), `public.public_chat_guests` (11) giữ nguyên; đã xoá sạch dữ liệu khách smoke test tự tạo nên 2 bảng mới trống.
- **Kiểm chứng:** thêm `backend/tests/test_public_chat_lily.py` (helper/RAG, history/guest/cookie, chào/hỏi BĐS/đàm phán, RAG fallback, post-process link tin, AI lỗi fallback, admin guest/tắt AI/trả lời/xoá, `/api/ai/chat` + status); `pytest -q` **122 passed**. Khởi động lại uvicorn local 3101 và smoke thật: `/api/ai/status` báo Gemini đã cấu hình, tạo guest + chào + hỏi "Tìm đất nền Nam Hòa Xuân ngân sách 3 tỷ" trả lời tư vấn tiếng Việt kèm 3 tin có link `/dat-nen-...`, history trả 4 tin đúng thứ tự và phone `090****999`, admin xem guest/history, tắt AI thì trả `aiPaused` và bật lại được. Chưa commit/push/deploy; chưa đụng DB thật/production.

### 2026-12-15 (tiếp 20) — Làm lại AI viết bài + Kho API Key AI (backend + frontend + migration)

- **Quyết định người dùng:** bỏ qua lịch xuất bản bài, nhập/xuất CSV-Excel, cảnh báo ảnh mặt tiền, báo cáo tuần tự động, module cũ, import/reconcile production, dual-run/cutover; **giữ lại và làm lại cho chuẩn AI viết bài + Kho API Key AI**.
- **Kho API Key AI:** thêm model/bảng `core.ai_provider_accounts` + `core.blog_ai_drafts` (`backend/app/models.py`, migration additive `backend/migrations/0003_ai.sql`, rollback `backend/migrations/0003_ai_rollback.sql`); `backend/app/services/ai_keys.py` port 10 preset provider, mã hoá AES-256-GCM dùng HKDF-SHA256 `settings-secret:ai_key` tương thích hai chiều với app Node (`enc:k1:iv:tag:ciphertext`, plaintext legacy đọc được, đã kiểm chứng Node↔Python bằng khoá tạm), mask `first3••••last4`, hạn mức token ngày/tháng reset theo UTC, priority + xoay key khi lỗi/hết quota, test key sống, lưu lỗi/usage; `backend/app/services/ai.py` thêm provider `pool` (mặc định `pool` trước rồi fallback Gemini/OpenAI/Ollama; `generate_text` nhận `db`); router `backend/app/routers/ai_keys.py` chỉ super admin (`GET/POST/PUT/DELETE /api/admin/ai-keys`, `/test`, `/{id}/test`, `/{id}/reset-usage`), đăng ký trong `main.py`; thêm `cryptography` vào `requirements.txt`.
- **AI viết bài:** `backend/app/services/blog_prompts.py` port prompt engine phân tầng (system/style/brand/SEO/validator, 21 cụm cấm >2 lần, heading cấm, detector lặp đoạn/heading/câu + FPT dominance, normalize tiếng Việt xử lý `đ`); `backend/app/services/blog_ai.py` sinh bài 900–1400 từ, retry khi vi phạm heading/nội dung, validator rewrite tối đa 2 lượt, parse frontmatter/FAQ, đồng bộ tag, SEO audit + duplicate check; 6 action assist `continue/rewrite/faq/internal-links/meta-title/meta-description`; lưu/job nền `ai-drafts` tạo bài `draft` `source_type=ai_draft`; thay toàn bộ endpoint 501 trong `backend/app/routers/blog.py` (`POST /api/blog/ai/generate`, `POST /api/blog/ai/assist`, `GET/POST /api/blog/ai-drafts`, `GET /api/blog/ai-drafts/{id}`, trả lỗi tiếng Việt).
- **Frontend:** `AiCreateModal.tsx` thêm nút **Viết bài bằng AI** gọi `/api/blog/ai/generate` (giữ Copy Prompt + Dán Markdown fallback, disable khi đang sinh); `PostEditorPanel.tsx` thêm thanh AI assist (Viết tiếp, Viết lại đoạn chọn, Gợi ý FAQ, Chèn link liên quan, Meta title, Meta description) dùng selection từ `RichTextEditor.tsx` (thêm `onSelectionChange`); trang **Kho API Key AI** có sẵn nối đúng API mới; `blogApi.ts` bổ sung type `tagIds`.
- **Migration local:** backup `data/local-backups/pre_0003_ai_20261215.dump` (88MB, ngoài git) trước khi chạy; áp `0003_ai.sql` lên DB local chỉ tạo thêm 2 bảng `core.ai_provider_accounts`, `core.blog_ai_drafts` (rỗng), không đụng schema `public`; số dòng `bds.articles` (9), `core.settings` (3), `public.ai_provider_accounts` (0) giữ nguyên. Legacy `public.ai_provider_accounts` local rỗng nên không copy dữ liệu sang `core`.
- **Kiểm chứng:** `tests/test_ai_keys_blog.py` (CRUD/mask/quyền super admin, mã hoá + legacy plaintext, test key openai/Gemini, xoay key/hạn mức/usage, lỗi pool, detector boilerplate, generate/assist, retry heading/validator, luồng ai-drafts nền); `pytest -q` **130 passed**; `npx tsc --noEmit` sạch, `npx vite build` thành công. Khởi động lại uvicorn local 3101, smoke HTTP: `/api/admin/ai-keys` trả 10 preset/0 key, `/api/blog/ai-drafts` rỗng; smoke trình duyệt `/admin/ai-keys` thêm key thử thấy mask `gsk••••7890` rồi xoá sạch (DB về 0 key), `/admin/seo/posts` mở modal có nút Viết bài bằng AI, editor Bài mới có đủ thanh AI assist. Smoke thật một lần qua Gemini local: sinh được bài (title/slug/category/tags/FAQ, bannedCheck pass, audit 85) nhưng validator báo 2 đoạn giống ~26% và duplicate cảnh báo (bài vẫn là draft chờ người duyệt); đã xoá 4 tag do smoke tạo nên DB local sạch dữ liệu test. Chưa commit/push/deploy; chưa đụng DB thật/production (chờ người dùng duyệt backup/migration/approval riêng).

### 2026-12-15 (tiếp 17) — Sửa BUG-18/19: Đăng nhanh 1 chạm, Quên mật khẩu, tin Saler đã duyệt không vào danh sách công khai

- **Đăng nhanh 1 chạm (405 → 200):** thiếu route POST nên rơi vào catch-all GET của SSR. Port đầy đủ parser `server/modules/properties/quickPropertyParser.ts` sang `backend/app/services/quick_property_parser.py` (loại hình, vị trí/dự án/đường, diện tích, số tầng/PN/WC, hướng, giá, pháp lý, SĐT; sinh tiêu đề SEO, slug, meta description, mô tả chi tiết, điểm bán hàng, JSON-LD) và thêm `POST /api/admin/properties/quick-parse` + `POST /api/properties/quick-parse` trong `backend/app/routers/properties.py` (yêu cầu quyền `property.write`, rỗng → 400 tiếng Việt). Kết quả trả đúng các trường `QuickPostModal` cần nên nút Xuất bản được mở sau khi Phân tích.
- **Quên mật khẩu (405 → 200):** thêm `backend/app/services/email.py` (gửi mail qua Resend/Brevo theo env, không có provider thì chỉ log) và 2 route `POST /api/auth/forgot-password` / `POST /api/auth/reset-password` trong `backend/app/routers/auth.py`: token ngẫu nhiên 32 byte hết hạn sau 30 phút, phản hồi chung tránh dò email, link `${APP_URL}/dang-nhap?reset=<token>`, chỉ trả `data.reset_url` khi `ENV != production` và base là localhost; đặt lại mật khẩu kiểm tra policy, tăng `token_version` (vô hiệu token cũ), xoá mật khẩu legacy trong `data`, token dùng một lần. Khôi phục route `GET /api/auth/me` (bị sửa nhầm sang POST trong lúc thêm route).
- **Tin Saler đã duyệt không hiện trong danh sách/tìm kiếm công khai:** backend vốn đã trả tin `available`; nguyên nhân là cache module-level vĩnh viễn (`cachedPublicProperties`/`publicPropertiesPromise`) trong `src/main.tsx` khiến SPA không tải lại `/api/public/properties` sau khi admin duyệt (trang chi tiết vẫn mở được nhờ fetch riêng `/api/public/listing/{slug}`). Bỏ cache vĩnh viễn, luôn fetch mới khi mount (có huỷ request khi unmount), thêm `cache: 'no-store'` cho các nơi gọi danh sách công khai (`src/main.tsx`, `CategoryListingsPage.tsx`, `PillarClusterPage.tsx`, `propertyService.ts`) và header `Cache-Control: no-store` cho `GET /api/public/properties`.
- Test: thêm `backend/tests/test_quick_parse_password_public.py` (2 route quick-parse + mẫu tiếng Việt + rỗng 400 + chưa đăng nhập 401; luồng quên/đặt lại mật khẩu gồm email lạ, token yếu/sai/dùng lại, token cũ bị vô hiệu, đăng nhập mật khẩu mới, ẩn `reset_url` ở production; tin Saler sau duyệt xuất hiện trong `/api/public/properties` và `/api/public/listing/{slug}`). `pytest -q` **111 passed**, `npx tsc --noEmit` sạch, `npx vite build` thành công. Đã khởi động lại uvicorn local 3101 và smoke-test: `/api/public/properties` trả 35 tin + `cache-control: no-store`, `forgot-password` trả thông báo chung, `quick-parse` trả tiêu đề/giá/diện tích/slug đúng. Chưa commit/push/deploy; chưa đụng DB thật/production.

### 2026-12-15 (tiếp 18) — Sửa danh sách bug QA local 15/12/2026 (công khai, Saler/User thường, Super Admin, chéo vai trò)

- **Validation SĐT (BUG-05):** chặn SĐT không hợp lệ bằng thông báo tiếng Việt `Số điện thoại không hợp lệ (VD: 0905 777 594).` ở hồ sơ cá nhân (`PATCH /api/auth/profile` / `backend/app/routers/auth.py`), user admin (`backend/app/routers/users.py`), CRM khách (`backend/app/services/customers.py`), lead (`backend/app/routers/leads.py`), sale profile (`backend/app/services/sales.py`), khớp với form lead công khai; frontend CRM/Leads hiển thị lỗi ngay trước khi gửi.
- **Giá/địa điểm/nhãn hiển thị (BUG-08/12/26/34, BUG-25/28, BUG-10/14):** dùng `formatPrice`/`formatArea`/`getDisplayTitle`/`getDisplayLocation` thống nhất ở thẻ tin, liên quan, kiểm duyệt (`ModerationPage`), chống trùng (`ListingDedupePage`), đăng nhanh (`QuickPostModal`), form đăng tin (`PropertyFormModal`), danh sách trang chủ/chuyên mục; ô lọc phường/xã hiện nhãn người đọc (`getListingAreaLabel`) khi vào từ `district=nam-hoa-xuan`; làm tròn float diện tích ở so sánh tài sản; form mặc định chọn sẵn nguồn tin/nổi bật nhất quán; lưới ảnh đóng bằng Escape, nút Xóa bộ lọc reset cả sắp xếp; ảnh thẻ/bài viết lỗi có fallback ảnh mặc định/ẩn ảnh lỗi thay vì icon vỡ.
- **Header & phân quyền (BUG-17/02):** `PublicHeader` ẩn Đăng nhập/Đăng tin theo phiên đã đăng nhập; menu nội bộ (team, chatbot, short links) chỉ hiện với staff, MEMBER không còn thấy nút Short link trên dashboard; `/my/short-links` vẫn là khu vực nội bộ (nếu muốn MEMBER tự quản short link riêng cần mở quyền kèm lọc theo chủ sở hữu — việc riêng chưa làm).
- **Xoá/sửa CRM, Leads, Short link, User, lịch xem (BUG-11/20/21):** thêm nút Xóa + xác nhận + gọi `DELETE /api/customers/{id}`, `/api/investor-leads/{id}`, `/api/admin/short-links/{id}`, `/api/users/{id}`, `/api/viewings/{id}` (backend đã có route và kiểm tra quyền); shortlink hiển thị/xoá được, target localhost cũ được chuẩn hoá origin; lead đã chuyển CRM không còn hiện ở tab "Đã chuyển CRM" (lọc theo trạng thái sau khi chuyển), nguồn/mục tiêu lead có fallback nội dung thay vì "—"; khách CRM sửa/xoá được; bộ đếm badge cập nhật lại sau mỗi lần chuyển lead/xoá/tạo.
- **AI & menu (BUG-22):** badge header lấy trạng thái runtime từ `/api/dashboard` (`aiStatus`/`aiStatusLabel`, đang chạy: `Gemini (gemini-2.5-flash)`), không còn mâu thuẫn với dashboard; mở lại menu AI Content, Lead Magnet, Chatbot, Tự động hoá, Nội dung SEO, AI Agent theo quyền (bỏ khỏi `EXCLUDED_MVP_TABS`, thêm nhóm AI Agent trên sidebar); Kho API Key AI vẫn là kho dự phòng 10 preset (0 key là trạng thái bình thường, không phải lỗi "Not found").
- **Tiện ích & báo cáo (BUG-30/32/33):** admin quản lý đủ 24/24 tiện ích công khai, bật/tắt có hiệu lực đồng bộ admin ↔ public (`/api/utilities`, `/api/public/utilities`); API báo cáo trả thêm `lead_records`, `crm_customers` trong totals và `by_day` (kèm contacts/rates), frontend thêm tile Lead mới/Khách CRM + biểu đồ 14 ngày; số CRM 25 / Leads 11 / BĐS 38 là số hiện tại của DB local sau khi xoá các bản ghi test trước đó, không phải lỗi đếm.
- **Kiểm chứng:** `pytest -q` **136 passed**; `npx tsc --noEmit` sạch; `npx vite build` thành công. Khởi động lại uvicorn local 3101, smoke API: dashboard runtime `Working | Gemini (gemini-2.5-flash)`, AI keys 0 key/10 preset, utilities 24/24 cả admin & public, reports totals leads 2/lead_records 2/crm_customers 3 + by_day 31 bucket, navigation-counts crm 25/properties 38/posts 9/investorLeads 11. Smoke trình duyệt: sidebar admin có đủ AI Content/Lead Magnet/Chatbot/Tự động hoá/Nội dung SEO/AI Agent, badge "AI: Gemini (gemini-2.5-flash)", `/admin/utilities` 24 bật/24, `/admin/reports` có tile + 57 cột biểu đồ, `/admin/users` có nút Xóa, `/admin/crm` và `/admin/investor-leads` có Sửa/Xóa, header công khai khi đã đăng nhập ẩn Đăng nhập, `/hoa-xuan` hiển thị giá + giá/m² đúng định dạng, `/tin-tuc` ảnh thiếu fallback không vỡ.
- **Dữ liệu cần chủ dữ liệu xác nhận (KHÔNG tự sửa):** các tin lệch nội dung/giá/pháp lý/hướng/diện tích: `p-1794208484498` (Tế Hanh thẻ 8,5 tỷ vs slug/mô tả 8 tỷ), `p-1795056915185` (slug/alt 4 tỷ vs giá 4,9 tỷ), `p-1795058670942` (tiêu đề cụt `: 7 tỷ`), `p-1794297072541` (Hoàng Minh Giám loại `Đất nền` lệch mô tả), `p-1790231522069` (Cổ Mân Mai địa điểm `Cổ Mân Lan 1`), `p-1782879061699` (F5-15-08: giá 2,388 tỷ vs ảnh 3,09 tỷ; 50m² vs 50,5; hướng Đông Nam vs Tây Nam), `p-1797338057962-ceec` (Căn Hộ Hòa Xuân 29/3 100m² ghi "Giá 7 tỷ" nhưng transaction Cho thuê/price 7.0); 9 bài blog published có cover `/blog-covers/...` không tồn tại và ảnh nội dung `/content-images/...` là file PNG 1x1 33 byte (UI đã fallback, cần bổ sung ảnh thật hoặc chỉnh dữ liệu bài).
- Chưa commit/push/deploy; chưa đụng DB thật/production.

---

## 6. Cách chạy local & test

```bash
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt -r requirements-dev.txt
# Test (SQLite tạm, không đụng DB nào):
.venv/Scripts/python -m pytest -q
# Đối chiếu legacy ↔ schema mới (CHỈ ĐỌC, không ghi DB; thêm --report reconcile-report.json):
.venv/Scripts/python -m scripts.reconcile_legacy --legacy-schema public
# Import thử (rollback toàn bộ) rồi import thật chỉ khi được người dùng duyệt:
.venv/Scripts/python -m scripts.import_legacy --dry-run
# Chạy local:
set DATABASE_URL=postgresql://user:pass@localhost:5432/real_estate_ai
set AUTH_SECRET=<giống app Node nếu muốn dùng chung token>
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 3101
```

Biến môi trường: `DATABASE_URL` (tự đổi `postgresql://` → `postgresql+psycopg://`), `AUTH_SECRET`, `APP_URL`, `IP_HASH_SALT`, `CORS_ORIGINS`, `ENV`. Lily AI chat đọc key provider theo thứ tự `core.settings` (`gemini_api_key`, `openai_api_key`, `openai_model`, ...) → biến môi trường → file `.env` ở thư mục gốc repo (`GEMINI_API_KEY`, `GEMINI_MODEL`, `KIRA_API_KEY`/`OPENAI_API_KEY`, `KIRA_BASE_URL`/`OPENAI_BASE_URL`, `KIRA_MODEL`/`OPENAI_MODEL`, `OLLAMA_ENDPOINT`, `OLLAMA_MODEL`); không in/log giá trị key.

---

## 7. Tiêu chí nghiệm thu & thứ tự làm (theo quyết định người dùng)

**Nghiệm thu:** đăng/sửa/duyệt/ẩn tin trong vài phút không tạo tin trùng; tìm được khách và ghép giỏ hàng theo ngân sách/khu vực; biết tin nào có view/liên hệ/lead thật; biết sale/sàn nào đưa tin chất lượng/phản hồi tốt; URL cũ không gãy, sitemap/canonical đúng, mobile nhanh; hotline & giá hiển thị thống nhất ở chi tiết tin, bài viết, tiện ích, nội dung chia sẻ.

**Thứ tự:**
1. Dọn VPS, backup ngoài VPS, giới hạn log.
2. Dựng CMS lõi FastAPI tối thiểu.
3. Refactor BĐS sang FastAPI + React.
4. Hoàn thiện lọc sale/sàn, kiểm duyệt, chống trùng, lead, traffic, báo cáo hiệu quả.
5. Vận hành kênh BĐS bằng CMS mới và đo số thật.
6. Nối V-Arena → 7. IQ Kids → 8. farm-to-table → 9. CinnamonGo giữ nguyên, xem xét sau.

---

## 8. Bàn giao nhanh cho agent mới

1. Đọc mục 1–2 để nắm quyết định & phạm vi; không tự thêm lại module đã bỏ.
2. `git status`: `scratch/` là untracked của người dùng — không xoá/không commit.
3. Xem bảng trạng thái mục 4 để biết phần còn thiếu; cập nhật bảng + nhật ký mục 5 sau mỗi lát cắt.
4. Giữ contract JSON hiện tại cho frontend cũ; API mới đặt dưới `/api/v2/...` nếu cần khác shape.
5. Mọi thay đổi DB phải có migration SQL trong `backend/migrations/`; không sửa dữ liệu production khi chưa được duyệt.
6. Mọi text/mã lỗi gửi người dùng giữ tiếng Việt như app cũ.
7. Trước khi đụng DB thật/production: đọc **mục 9**, xin phê duyệt từng bước ghi (backup, migration DDL, import, cutover nginx); chỉ chạy `reconcile_legacy.py` (chỉ đọc) khi được phép kết nối.

---

## 9. Dual-run, đối chiếu & kế hoạch cutover/rollback

> **Cổng phê duyệt:** mọi bước ghi DB thật/production, chạy migration, đổi nginx hay đụng VPS đều phải được chủ dữ liệu duyệt trước; chưa có backup + phương án rollback + báo cáo diff thì không chạy. Không tự sửa giá/pháp lý/vị trí tin thật; bản ghi nguồn sai/thiếu chỉ liệt kê trong báo cáo để chủ dữ liệu xác nhận. Không commit/để lên git bản dump/report có dữ liệu khách hàng.

### 9.1 Nguyên tắc dual-run

- App Node (schema `public`) và FastAPI mới (schema `core`/`bds`/`analytics`) chạy song song trên cùng PostgreSQL; **không sửa schema `public`** từ phía FastAPI/script.
- Schema mới là additive (`backend/migrations/0001_init.sql`), có thể bỏ qua khi rollback; Node dùng cache in-memory nên **dual-run chỉ smoke-test đọc/SSR/API** — không ghi dữ liệu nghiệp vụ thật vào schema mới trước cutover để tránh lệch hai bên.
- Dùng chung `AUTH_SECRET` với Node để token đăng nhập cũ còn hiệu lực (kiểm tra trên bản copy trước, không in/in log secret).

### 9.2 Quy trình 7 bước

1. **Chuẩn bị (chỉ đọc, chưa ghi DB)**
   - Chốt commit hash backend/frontend + kiểm tra `backend/migrations/0001_init.sql` khớp ORM.
   - Backup toàn bộ PostgreSQL (`pg_dump -Fc`) ra file ngoài VPS, ghi kích thước + checksum; thử `pg_restore --list` (và restore thử lên DB tạm nếu đủ chỗ) trước khi tin bản backup.
   - Kiểm tra dung lượng đĩa (prod từng 96%), giới hạn log; xác nhận đường dẫn report lưu ngoài thư mục web/git.
2. **Migration DDL (cần duyệt)**
   - Chạy `backend/migrations/0001_init.sql` (additive, không đụng `public`) trên DB đích; xác nhận `core`/`bds`/`analytics` đủ bảng bằng `to_regclass` (script import/reconcile tự kiểm tra `validate_target`).
3. **Import dry-run (rollback toàn bộ)**
   - `python -m scripts.import_legacy --dry-run --report <ngoài-repo>/import-dryrun.json`
   - Đọc kỹ `warnings`, `duplicates` (slug tin, SĐT khách, mã referral), `redirects`, `unmapped_legacy_fields`, `cms_record_collections` (inbox/automations/posts chỉ báo cáo, không có bảng đích), `users_plaintext_password_only`, `customers_pending_supplement`, `viewings` chưa khớp khách CRM. Chưa ghi dữ liệu.
4. **Import thật (cần duyệt)**
   - `python -m scripts.import_legacy --report <ngoài-repo>/import-report.json`
   - Chạy lại lần 2 (idempotent) — số bản ghi/bảng không đổi, không sinh ID mới; nếu lần 2 làm đổi counts thì dừng và xem diff trước khi đi tiếp.
5. **Đối chiếu (chỉ đọc)**
   - `python -m scripts.reconcile_legacy --report <ngoài-repo>/reconcile-report.json`
   - **Tiêu chí go (bắt buộc `ok: true`, `blockers: []`):** đủ ID mọi bảng map được; 0 bản ghi lệch trường nghiệp vụ (giá, diện tích, pháp lý, trạng thái, ảnh, khách, lead, bài viết, shortlink); 0 slug lệch chưa có redirect 301 che; 0 redirect 301 legacy bị thiếu. Báo cáo chỉ chứa key + tên trường lệch, không in giá trị/DSN/mật khẩu.
   - **Warning cần rà + xác nhận chủ dữ liệu:** bản ghi `extra` (không đến từ legacy), bảng/collection legacy không map (inbox/automations/posts), trùng slug/SĐT, khách chờ bổ sung SĐT, field lạ trong `data`, tài khoản chỉ có mật khẩu plaintext.
   - Nếu có blocker: **không cutover**; sửa mapper/plan trong `import_legacy.py` (có unit test), chạy lại import (idempotent) rồi reconcile lại; mọi sửa dữ liệu tin thật chỉ khi chủ dữ liệu xác nhận.
6. **Dual-run & cutover nginx (cần duyệt)**
   - Dựng FastAPI mới ở cổng nội bộ cạnh Node; nginx vẫn trỏ Node. Kiểm tra `/healthz`, `/readyz`, `/api/health`, đăng nhập bằng tài khoản test/lấy từ session hợp lệ, API tin/bài/tiện ích/sitemap/robots/SSR, redirect 301 URL cũ, `/lien-he` đúng brand/hotline. Trong giai đoạn này **không ghi nghiệp vụ** vào schema mới.
   - Cutover: giữ nguyên file cấu hình nginx cũ (backup `nginx.conf` + site trước khi sửa), chuyển upstream sang FastAPI (API + SSR + static bundle `dist/` đã build sẵn ngoài VPS); `nginx -t && reload`. Không đổi tên miền/URL hàng loạt.
   - Smoke sau cutover: trang chủ/tin/bài/tiện ích/liên hệ, đăng nhập + giữ phiên, đăng/sửa/duyệt/ẩn tin test, tìm kiếm/lọc, lead form, sitemap/canonical/301, log 5xx, mobile.
7. **Rollback & theo dõi**
   - **Rollback nhanh (< 5 phút):** khôi phục site nginx về upstream Node đã backup, `nginx -t && reload`; vì schema `public` còn nguyên và Node cache không bị giẫm, hệ thống cũ chạy lại ngay. Nếu cutover đã phát sinh ghi vào `core`/`bds` (lead/khách/tin mới), liệt kê diff các bản ghi đó để chủ dữ liệu quyết định đồng bộ tay hoặc chạy lại import idempotent — **không xoá dữ liệu mới, không drop schema**.
   - Chỉ restore backup `public` khi có sự cố dữ liệu nghiêm trọng và đã được duyệt, kèm ghi nhận mất mát dữ liệu phát sinh sau backup.
   - Sau cutover ổn định: giữ Node (không xoá, không tắt) tối thiểu 7 ngày; backup hằng ngày ra ngoài VPS + log rotation; theo dõi lead/view/5xx 24–48h; chỉ dọn Node/cấu hình cũ khi chủ dữ liệu duyệt và đã có bản backup `public` cuối cùng.

### 9.3 Checklist go/no-go trước khi chuyển nginx

- [ ] Backup `pg_dump -Fc` ngoài VPS + checksum + thử `pg_restore --list`; đã lưu cấu hình nginx cũ.
- [ ] `import_legacy.py --dry-run` và lần import thật lần 2 cho counts ổn định.
- [ ] `reconcile_legacy.py` trả `ok: true`, `blockers: []`; report lưu ngoài repo.
- [ ] Danh sách warning/record cần chủ dữ liệu xác nhận đã được gửi và chốt.
- [ ] Dual-run đọc/SSR/API/đăng nhập/redirect đạt trên bản copy hoặc môi trường staging.
- [ ] Có người trực rollback + quyền đổi nginx ngay; đã test lệnh rollback trên bản copy.
- [ ] Không có ghi nghiệp vụ nào vào schema mới trước thời điểm cutover.

### 2026-12-15 (tiếp 21) — Sửa 3 blocker kỹ thuật trước cutover production

- **Blocker 1 — mã hoá secret settings tương thích Node:** `backend/app/services/settings.py` giải mã `enc:k1:...`/`enc:k0:...` khi đọc theo đúng context cũ (`gemini`, `openai`, `telegram`, `agent_sync`) bằng helper HKDF-SHA256/AES-256-GCM trong `services/ai_keys.py`; khi lưu, giá trị plaintext mới được mã hoá `enc:k1:...`, ciphertext cũ giữ nguyên, bỏ qua giá trị rỗng/masked (không xoá secret), `GET/PUT /api/settings` vẫn chỉ trả mask `••••last4`; `services/ai.py` giải mã thêm nếu nhận chuỗi `enc:` trực tiếp. Thiếu/sai `TOKEN_ENCRYPTION_KEY` khi đọc chỉ log cảnh báo (không log giá trị) và coi secret rỗng để site không sập; khi lưu secret mà thiếu key trả 400 tiếng Việt.
- **Blocker 2 — phục vụ media upload runtime:** `backend/app/routers/seo.py` thêm `_serve_media_file` phục vụ các file trong `MEDIA_ROOT`/`public` thuộc `blog-covers`, `content-images`, `agent-avatars` (chỉ ảnh png/jpg/jpeg/webp/gif/avif, tên hợp lệ, chặn traversal/ẩn file), chạy trước khi fallback dist; URL `/blog-covers/...`, `/content-images/...` do upload trả về không còn 404 sau cutover.
- **Blocker 3 — rate limit + khoá đăng nhập:** thêm `backend/app/rate_limit.py` (in-memory fixed-window, thread-safe) + middleware; port từ Node: login 10 lần/15 phút theo IP ở production (dev 1000 lần, bỏ qua localhost), khoá email lũy tiến 5 lần→15 phút / 7→30 phút / 10→60 phút (reset sau 2 giờ, bỏ qua ở dev/test), register 10 lần/15 phút, mọi `/api/public/*` 120 lần/phút, gửi chat công khai 30 lần/phút, tải lịch sử chat 120 lần/phút; trả 429 JSON tiếng Việt kèm `Retry-After`/`RateLimit-*`; thêm `TRUST_PROXY_HOPS` trong `config.py` để lấy IP thật sau nginx; tắt limiter khi `ENV=test`/`testing` để test không nhiễu.
- **Kiểm chứng:** cập nhật `tests/test_settings_shortlinks_affiliate.py` (secret lưu ciphertext, mask vẫn cuối 4 ký tự, gửi masked/rỗng không ghi đè) + thêm `tests/test_cutover_blockers.py` (giải mã secret legacy cả 4 context + AI resolver, upload ảnh rồi GET được + chặn traversal, rate limit public/chat/login theo IP, X-Forwarded-For theo hops, khoá email lũy tiến, tắt limiter ở env test). `pytest -q` **141 passed**; khởi động lại uvicorn local 3101, smoke `/api/public/settings` 200, trang chủ 200, ảnh `/content-images/*.png` 200 `image/png`, traversal 404, thiếu file 404. Chưa commit/push/deploy; chưa đụng DB thật/production.

### 2026-12-15 (tiếp 22, ecosystem-cms) — Port sửa tương thích deploy từ repo bdsdanang cũ

- Port commit `747256e` của repo cũ sang `ecosystem-cms` (4 file): `backend/app/database.py` + `normalize_database_url` trong `backend/scripts/import_legacy.py` bỏ query param `schema` của Prisma khi nối PostgreSQL (giữ param khác); `public_property_dto` trong `backend/app/services/properties.py` map ảnh base64 thành `/property-images/{id}/{index}.jpg` + `gallery_images` (payload `/api/public/properties` local còn ~169 KB thay vì hàng chục MB).
- Thêm 2 test regression trong `backend/tests/test_cutover_blockers.py` (`test_normalize_database_url_drops_prisma_schema_param`, `test_public_property_dto_maps_base64_images_to_property_image_urls`). `pytest -q` **143 passed**. Đã restart uvicorn local 3101 + Vite 5173 từ `ecosystem-cms`.

---

## 10. Cổng 1 — CMS lõi tối thiểu (ecosystem-cms, chưa deploy production)

### 10.1 Đã triển khai

- **Modular monolith**: `backend/app/modules/` khai báo ranh giới `core`, `bds`, `analytics` (đang hoạt động) và `varena`, `iqkids`, `farm` (planned, schema rỗng); API admin `GET /api/modules` (quyền `settings.system`).
- **Alembic**: `backend/alembic.ini`, `backend/migrations/env.py`, revision `0001_baseline` (PostgreSQL chạy lại DDL `0001_init.sql`/`0002_chat.sql`/`0003_ai.sql` + tạo schema `varena`/`iqkids`/`farm`; SQLite dùng `Base.metadata.create_all` với `schema_translate_map`). Downgrade có sẵn.
- **Registry sản phẩm vệ tinh**: `core.site_products` CRUD admin (`/api/site-products`, quyền `settings.system`, validate key/trạng thái/domain, audit create/update), public `GET /api/public/site-products` chỉ trả sản phẩm active và config an toàn (`path`, `features`, `brand`, `hotline`, `theme`); không lộ secret nội bộ.
- **Auth/RBAC/Bảo mật**: giữ token HMAC có hạn + argon2/scrypt, RBAC theo role/scope hiện có; mọi API ghi yêu cầu đăng nhập + quyền (đã test 401/403). Rate limit login/đăng ký/public/chat giữ nguyên; lỗi thống nhất `{status,message}`; validate chặn field lạ (`extra=forbid`) ở site products.
- **Audit log**: `services/audit.py` tự động che field nhạy cảm (`password`, `token`, `secret`, `api_key`, `otp`, `cookie`, ...) trong `before/after`; UI `/admin/audit` có lọc đối tượng/hành động + phân trang.
- **Affiliate/quảng cáo**: CRUD sản phẩm/link, public `/api/public/affiliate`, click `/a/{slug}` ghi `affiliate_click` (hash IP) rồi 302; báo cáo `GET /api/analytics/affiliate-clicks?days=&site_key=` theo link/sản phẩm/ngữ cảnh (quyền `property.distribute`); UI `/admin/affiliate`.
- **Analytics events**: giữ endpoint công khai đơn/batch, chuẩn hoá loại event (view, utility_use, call_click, zalo_click, lead_submit, affiliate_click...); `sanitize_event_metadata` loại bỏ key/giá trị dạng email/SĐT/họ tên/địa chỉ... trước khi lưu; chỉ lưu `ip_hash`, không IP thô.
- **Cấu hình thương hiệu/tên miền**: `services/site_config.py` ưu tiên env `SITE_URL`, `SITE_DOMAIN`, `BRAND_NAME`, `HOTLINE` → `Settings` → DB `core.settings`; không hard-code `bdsdanang.site`/`nhadatnamdanang.vn` trong code runtime backend/frontend. Frontend hỗ trợ `VITE_SITE_URL`, `VITE_BRAND_NAME`; `src/vite-env.d.ts` thêm type cho `import.meta.env`.
- **Health/version**: `/healthz`, `/readyz`, `/api/health`, `/api/version`, `/api/health/resources` (CPU, load, RAM, disk, uptime); middleware chấp nhận alias `/api/v1/*` và trả header `X-API-Version: v1`.
- **Dev seed tách production**: `backend/scripts/seed_dev.py` từ chối `ENV=production|prod`, bắt buộc `SEED_ADMIN_PASSWORD` đạt chính sách mật khẩu, idempotent; tạo admin dev + 4 sản phẩm (bds active, varena/iqkids/farm planned) + affiliate demo + 4 event mẫu. Không in mật khẩu.
- **Backup/restore**: `backend/scripts/backup_db.sh` (pg_dump custom format + `pg_restore --list` kiểm tra) và `backend/scripts/restore_db.sh` (bắt buộc `CONFIRM_RESTORE=yes`, `--clean --if-exists --no-owner --no-acl --exit-on-error`).
- **Frontend admin**: thêm trang `Sản phẩm vệ tinh`, `Affiliate & Quảng cáo`, `Nhật ký hoạt động` trong sidebar nhóm quản trị (React lazy chunk, không iframe), chọn loại/trạng thái bằng `<select>` thật, hiển thị ranh giới mô-đun.

### 10.2 Cách chạy local/staging

```bash
cd backend
export ENV=development
export DATABASE_URL="postgresql://<user>:<pass>@localhost:5432/<cms_db>"
export SITE_URL="https://<domain-staging>"      # tùy chọn, ưu tiên cao nhất
export SITE_DOMAIN="<domain-staging>"
export BRAND_NAME="<thương hiệu>"
export HOTLINE="<hotline>"
export AUTH_SECRET="<secret-dài-ngẫu-nhiên>"
export APP_URL="http://localhost:5173"

# Migration (khởi tạo mới hoặc nâng cấp)
python -m alembic -c alembic.ini upgrade head
python -m alembic -c alembic.ini current

# Chỉ dev/staging — seed tài khoản + dữ liệu mẫu (tự từ chối production)
export SEED_ADMIN_EMAIL="admin@dev.local"
export SEED_ADMIN_PASSWORD="<mật-khẩu-đủ-mạnh>"
python -m scripts.seed_dev

# Backend local
python -m uvicorn app.main:app --host 127.0.0.1 --port 3101
```

```bash
# Frontend (repo root)
npm install
VITE_SITE_URL="http://localhost:5173" VITE_BRAND_NAME="<thương hiệu>" npm run dev -- --host 127.0.0.1 --port 5173
# hoặc build tĩnh
npm run build   # dist/ ~3.9 MB, 122 file
```

Backup/restore (luôn thử restore ra DB tạm trước khi tin bản backup):

```bash
cd backend
DATABASE_URL="postgresql://<user>:<pass>@<host>:5432/<db>" bash scripts/backup_db.sh /duong-dan/ngoai-repo-backups
CONFIRM_RESTORE=yes bash scripts/restore_db.sh "postgresql://<user>:<pass>@<host>:5432/<db_tam>" /duong-dan/ngoai-repo-backups/cms-YYYYMMDD-HHMMSS.dump
```

Kiểm tra sau restore: đăng nhập admin, mở 3 trang mới, đối chiếu count các bảng `core.users`, `core.site_products`, `core.affiliate_links`, `analytics.events`, `core.audit_logs`.

### 10.3 Bằng chứng kiểm thử (local, 2026-12-15)

- `pytest -q backend/tests`: **150 passed** (gồm 7 test mới `backend/tests/test_gate1_core.py`: CRUD/RBAC/validate/audit site products + modules; mask audit + mask metadata analytics; affiliate CRUD + `/a/{slug}` 302 + báo cáo; event công khai + health `/api/v1` + resources; branding env; Alembic SQLite upgrade/downgrade; seed_dev từ chối production + idempotent).
- **Alembic + seed trên PostgreSQL tạm cục bộ**: tạo DB scratch, `alembic upgrade head` → `0001_baseline (head)`, đủ 6 schema `core,bds,analytics,varena,iqkids,farm`; `seed_dev` chạy 2 lần: lần 1 tạo admin + 3 site product (bds đã có sẵn từ DDL) + 2 affiliate + 4 event; lần 2 idempotent (0 tạo mới). Đã xóa 2 DB scratch sau khi thử.
- **Backup/restore drill trên PostgreSQL tạm**: dump custom format 86.862 bytes, restore từ chối khi thiếu `CONFIRM_RESTORE`, restore thành công sang DB đích với counts khớp `4,1,4,1` (site_products, affiliate_links, events, users). Đã xóa DB scratch.
- **Smoke local**: uvicorn `127.0.0.1:3101` + Vite `127.0.0.1:5173`; đăng nhập `gate1-admin@dev.local`, mở `/admin/site-products`, `/admin/affiliate`, `/admin/audit`; tạo link demo và click `/a/demo-affiliate` 302; báo cáo affiliate 2 click; audit 36 bản ghi; gọi POST site-products không token bị 401.
- **Tài nguyên local (không phải VPS production)**: uvicorn RSS ~161 MB, Vite RSS ~170 MB; `/api/health/resources` báo CPU 10, RAM hệ thống 24.576 MB (dùng 66,1%), đĩa local dùng 94,8% (máy dev). Chưa đo RAM/CPU trên VPS vì chưa deploy.
- **Frontend build**: `vite build` thành công, `dist/` 3,9 MB / 122 file; chunk mới `SiteProductsPage`, `AffiliateAdminPage`, `AuditLogPage` lazy-load. `tsc --noEmit` còn 3 lỗi tồn tại từ trước (`server/ai/prompts/contentValidator.ts`, `vite.config.ts` thiếu type Node), không phát sinh lỗi mới.
- **Kiểm tra hard-code**: grep runtime backend/frontend không còn `bdsdanang.site`/`nhadatnamdanang.vn` trong `backend/app`, `backend/scripts`, `backend/migrations/*.py`, `src`, `server`.

### 10.4 Khoảng trống / cần duyệt ở cổng sau

- Chưa deploy staging/production, chưa đổi nginx/DNS, chưa đụng DB thật; chờ người dùng báo tên miền `nhadatnamdanang.vn` và duyệt cổng tiếp theo.
- Public landing/frontend cũ vẫn còn một số câu chữ thương hiệu/hotline hard-code trong component công khai; cấu hình env đã có cho backend + shell admin, cần đồng bộ nốt khi chuyển tên miền.
- Audit log lịch sử cũ có thể chứa chuỗi email/SĐT trong `before/after`; masking chỉ áp dụng cho bản ghi mới, không tự sửa dữ liệu lịch sử.
- Inbox/automation/desktop license/advanced modules vẫn ngoài MVP; các schema `varena`/`iqkids`/`farm` mới là ranh giới rỗng.
- Chưa chạy load test thực tế nhiều người dùng; rate limit hiện in-memory như thiết kế ban đầu.
- Chưa commit/push (chờ yêu cầu); chưa chạy production migration hay backup production.

---

## 11. Cổng 2 — Nối bất động sản vào CMS, chỉ bổ sung phần thiếu (ecosystem-cms, chưa deploy production)

### 11.1 Phạm vi và nguyên tắc

- Không xây lại frontend bất động sản đã hoàn thiện; giữ nguyên trang công khai/listings/detail, chỉ bổ sung adapter đọc, API/UI còn thiếu và sửa lệch cấu hình.
- Adapter nguồn BĐS chỉ gọi HTTP GET, không ghi/sửa nguồn; đối chiếu chỉ đọc DB CMS. Không đụng dữ liệu thật, nginx, DNS hay CinnamonGo ở cổng này.
- Tên miền, thương hiệu, hotline không hard-code: backend đọc qua `services/site_config.py`, frontend qua `src/seo/siteConfig.ts`. Hotline thống nhất mặc định **0947 92 43 43**, Zalo suy ra từ hotline.

### 11.2 Đã triển khai (phần thật sự thiếu)

- **Thương hiệu/hotline/domain tập trung**: backend `services/site_config.py` ưu tiên `SITE_URL`, `SITE_DOMAIN`, `BRAND_NAME`, `HOTLINE`, `ZALO_URL` → Settings → DB; áp dụng cho SSR, SEO metadata, share-card, mini landing, chatbot, quick property parser, share templates, preview và validate cấu hình. Frontend đọc `VITE_SITE_URL`, `VITE_BRAND_NAME`, `VITE_HOTLINE`/`VITE_HOTLINE_DISPLAY`, `VITE_ZALO_URL`, `VITE_FACEBOOK_URL`, `VITE_MESSENGER_URL`, `VITE_CONTACT_EMAIL`. Đã gỡ số phụ `0984 755 258` khỏi mô tả `/lien-he`; giá thuê hiển thị nhất quán `triệu/tháng` (quy đổi ×1000) giữa UI, share-card/landing và mẫu Fanpage/Group.
- **Adapter/API đọc nguồn BĐS (read-only)**: `backend/app/services/bds_source.py`, router `GET /api/integrations/bds-source/status` và `GET /api/integrations/bds-source/reconcile?days=&sample_limit=` (quyền `settings.system`). Cấu hình `BDS_SOURCE_URL`, `BDS_SOURCE_TOKEN`, `BDS_SOURCE_TIMEOUT`, `BDS_SOURCE_ENABLED`; thiếu URL/tắt cờ hoặc lỗi từng mục được cô lập, không làm sập CMS. Báo cáo đối chiếu các nhóm tin, sale, khách/lead, URL/redirect, ảnh, giá/trạng thái, báo cáo hiệu quả; che token, chuỗi kết nối, SĐT/email/tên khách.
- **CLI đối chiếu ngoài repo**: `backend/scripts/reconcile_bds_source.py` (`--source-url`, `--token`, `--timeout`, `--target-url`, `--days`, `--sample-limit`, `--report` ngoài repo; exit 0 khi không blocker, 1 khi có). Chỉ GET nguồn + SELECT DB CMS.
- **Xem trước như khách**: `GET /api/properties/{property_id}/preview` trả `public_property_dto` theo allowlist (không lộ `internal_notes`), trạng thái công khai, lý do từ chối gần nhất, `public_url`, `hotline`; UI modal `PropertyPreviewModal` mở từ danh sách BĐS.
- **Mẫu nội dung Fanpage/Group cần người duyệt**: API `GET/POST /api/properties/{property_id}/share-templates(/generate)` và `POST .../{template_id}/approve|reject`; lưu trong `Property.meta["share_templates"]`; trạng thái `pending_approval/approved/rejected`; **không tự động đăng** ra nền tảng ngoài, duyệt/từ chối cần quyền `property.distribute`, sale không tự duyệt mẫu của mình, có audit log; UI `ShareTemplatesModal` hiển thị nhãn “không tự đăng”, sao chép nội dung, duyệt/từ chối kèm lý do.
- **Bàn làm việc sale**: `GET /api/sales/workspace` (`services/sale_workspace.py`) tổng hợp tin của tôi kèm lý do từ chối, lượt xem/liên hệ, hạn đăng và nhắc cập nhật/gia hạn, khách được giao, lịch xem, thông báo mới; `POST /api/properties/{id}/renew` gia hạn tin; UI `SalePortalPage` có khối “Bàn làm việc sale” và các thao tác trên từng tin: **Xem trước** (mở `PropertyPreviewModal` như khách), **Sửa tin** (điều hướng `/admin|my/properties?edit=<id>` để mở form sửa, đổi giá/trạng thái), **Gửi duyệt** (gọi `POST /api/properties/{id}/submit` cho tin `draft/rejected/hidden`, sau đó tải lại workspace) và **Gia hạn**. Sửa route guard `src/App.tsx` để URL trực tiếp `/admin/sale-portal` (mục con trong nhóm sidebar) không bị rơi về Dashboard; `PropertiesPage.tsx` hỗ trợ mở form sửa từ query `?edit=`.
- **Frontend liên quan**: `PropertyPreviewModal.tsx`, `ShareTemplatesModal.tsx` (mới); `AdminPropertyDirectory.tsx` thêm nút “Xem trước như khách”, “Mẫu nội dung Fanpage/Group” ở cả 3 kiểu danh sách; `PropertiesPage.tsx` nối modal; `services/api.ts` thêm type/hàm preview, share templates, renew; `salesApi.ts` thêm `getSaleWorkspace`; `QuickPostModal.tsx` cập nhật hotline mẫu.
- **Test mới**: `backend/tests/test_gate2_cms_gaps.py` (4 test: branding/hotline env, preview như khách + không lộ ghi chú nội bộ + lý do từ chối, mẫu Fanpage/Group cần duyệt/không tự đăng/audit, bàn làm việc sale) và `backend/tests/test_gate2_bds_source.py` (5 test: snapshot read-only + che dữ liệu, phát hiện lệch trường/redirect, cô lập lỗi/tắt nguồn, fallback public, CLI SQLite).

### 11.3 Cấu hình chạy local/staging

```bash
cd backend
export ENV=development
export DATABASE_URL="postgresql://<user>:<pass>@<host>:5432/<cms_db>"
export SITE_URL="https://<domain-staging>"          # tùy chọn, ưu tiên cao nhất
export SITE_DOMAIN="<domain-staging>"
export BRAND_NAME="<thương hiệu>"
export HOTLINE="0947 92 43 43"
export ZALO_URL="https://zalo.me/0947924343"        # tùy chọn; bỏ trống sẽ tự suy từ HOTLINE
export APP_URL="http://localhost:5173"

# Adapter nguồn BĐS (chỉ đọc) — bỏ trống/tắt cờ thì CMS chạy bình thường ở trạng thái disabled
export BDS_SOURCE_URL="https://<nguon-bds>"
export BDS_SOURCE_TOKEN="<token>"
export BDS_SOURCE_TIMEOUT="10"
export BDS_SOURCE_ENABLED="true"

python -m uvicorn app.main:app --host 127.0.0.1 --port 3101
```

```bash
# Frontend (repo root)
VITE_SITE_URL="http://localhost:5173" \
VITE_HOTLINE="0947 92 43 43" \
VITE_BRAND_NAME="House & Life" \
npm run dev -- --host 127.0.0.1 --port 5173
```

```bash
# Đối chiếu chỉ đọc nguồn BĐS với CMS (báo cáo ghi ngoài repo)
cd backend
BDS_SOURCE_URL="https://<nguon-bds>" BDS_SOURCE_TOKEN="<token>" \
DATABASE_URL="postgresql://<user>:<pass>@<host>:5432/<cms_db>" \
python -m scripts.reconcile_bds_source --report /duong-dan/ngoai-repo/reconcile-bds.json
```

API kiểm tra nhanh (cần token admin có `settings.system`): `GET /api/integrations/bds-source/status`, `GET /api/integrations/bds-source/reconcile`.

### 11.4 Bằng chứng kiểm thử (local, 2026-12-15)

- `pytest -q backend/tests`: **159 passed**, 1 warning (gồm **9 test Cổng 2** nêu trên; 4/4 `test_gate2_cms_gaps.py`, 5/5 `test_gate2_bds_source.py`).
- **Frontend build**: `npm run build` thành công (Vite 6.4.6, 2241 module, 1.71s); `tsc --noEmit` chỉ còn lỗi tồn tại từ trước (`server/ai/prompts/contentValidator.ts`, `vite.config.ts`), không phát sinh lỗi trong file Cổng 2.
- **Smoke trình duyệt local** (uvicorn `127.0.0.1:3101` + Vite `127.0.0.1:5173`, đăng nhập admin local):
  - Danh sách BĐS → mở “Xem trước như khách”: modal hiển thị đúng tin theo dạng khách, hotline `0947 92 43 43`, trạng thái công khai/nháp, lý do từ chối (nếu có), không có ghi chú nội bộ.
  - Mở “Mẫu nội dung Fanpage/Group”: hiển thị cảnh báo không tự đăng, tạo mẫu Fanpage + Group có tiêu đề/giá/hotline/Zalo/link/hashtag; duyệt mẫu đổi trạng thái “Đã duyệt” nhưng vẫn ghi “Không tự đăng”.
  - Mở trực tiếp `/admin/sale-portal`: sau khi sửa route guard hiển thị đúng “Hồ sơ Sale” + khối “Bàn làm việc sale”; khi tạm gán 1 tin local cho admin, khối hiển thị đúng tin của tôi (tiêu đề, giá thuê `7.000 triệu/tháng`, diện tích, trạng thái, lượt xem/liên hệ) và đã **khôi phục nguyên trạng** phân công tin trong DB local sau khi kiểm tra.
  - Smoke tiếp các thao tác tin trong bàn làm việc sale (dùng tin local `hidden` tạm gán cho admin, sau đó **khôi phục** `status=hidden`, `assigned_sale_id=null`, `expires_at=null` và xóa dòng lịch sử trạng thái phát sinh khi smoke): bấm **Xem trước** mở modal “Xem trước như khách” (hiển thị tiêu đề/giá/vị trí/mô tả, hotline `0947 92 43 43`, link công khai, không có ghi chú nội bộ); bấm **Sửa tin** điều hướng `/admin/properties?edit=<id>` và mở modal “Chỉnh sửa bất động sản” đúng tin; bấm **Gửi duyệt** gọi `POST /api/properties/{id}/submit`, hiện thông báo “Đã gửi duyệt tin …”, trạng thái cập nhật sang “Đang đăng” (super_admin được auto-approve theo chính sách) và nút Gửi duyệt ẩn đi.
- **Kiểm tra hotline/tên miền**: grep runtime không còn hotline phụ `0984 755 258`/`0984755258` (chỉ còn fixture có chủ đích trong `backend/tests/test_local_qa_fixes.py`) và không hard-code tên miền trong code runtime; dữ liệu mô tả cũ trong DB local có thể còn số cũ do nội dung seed, không phải code.
- Chưa chạy đối chiếu với nguồn BĐS thật/DB thật vì chưa được cấp URL/token và chưa mở Cổng 3; các test dùng fixture HTTP/SQLite giả lập.

### 11.5 Khoảng trống / cần duyệt ở Cổng 3

- Chưa deploy CMS lên staging/VPS, chưa chạy `reconcile_bds_source.py` với dữ liệu thật (cần duyệt Cổng 3, dữ liệu che/mask), chưa đồng bộ theo chiều nào.
- Chưa đổi nginx/DNS/tên miền sang `nhadatnamdanang.vn`; khi có tên miền mới cần cấu hình env và lập redirect map URL cũ trước khi đổi, có duyệt riêng.
- Chưa đối chiếu traffic/lead/revenue thực tế trên mẫu event thật và chưa có số liệu “doanh thu/1000 lượt xem” thật để kết luận — không bịa số liệu.
- Dữ liệu mô tả/tin cũ trong DB thật nếu còn hotline cũ cần chủ dữ liệu duyệt kế hoạch cập nhật dữ liệu; không tự sửa dữ liệu production.
- Chưa commit/push (chờ yêu cầu); chưa chạy production migration/backup; CinnamonGo không bị tác động.

## 12. Full local (2026-12-16)

Phạm vi: hoàn thiện và kiểm chứng mọi phần có thể làm **hoàn toàn ở local** (chuẩn bị artefact, drill backup/restore, chạy production-like và smoke toàn bộ trang). Không deploy production, không đổi nginx/DNS/tên miền, không sửa database production, không commit/push. CinnamonGo không bị tác động.

### 12.1 Bổ sung / sửa lỗi phát sinh khi smoke local

- **Lead Magnet nội dung**: thêm endpoint admin `GET /api/lead-magnet-content` (metadata), public `GET /api/public/lead-magnets` và `GET /api/public/lead-magnets/{slug}/content?token=...` (thiếu/sai token trả 403 `requires_form`); nội dung tĩnh từ `backend/app/services/lead_magnet_content.json`; ghi `LeadEvent` (`download_report` / `ebook_download`) khi mở khóa thành công. Sửa `LeadMagnetContentAdmin.tsx` dùng `apiRequest` có header Authorization (trước đó gọi `fetch` trần nên 401).
- **Automations**: thêm `GET /api/automations`, `POST /api/automations/{task_id}/toggle`, `POST /api/automations/run-demo`; trạng thái lưu trong `core.settings` (`key='automations'`), mặc định 3 tác vụ tắt; chỉ mô phỏng, không tự đăng/gửi ra ngoài; có audit log.
- **Track view**: `POST /api/public/track-view` với `{type:'site'}` trước đây 404 khi không có property; nay ghi `AnalyticsEvent` loại `page_view` (site_key `bds`) và trả `{tracked: true}`; nhánh property giữ nguyên (property không tồn tại vẫn 404).
- **Ảnh BĐS không có ảnh**: `src/utils/propertyImage.ts` chỉ gọi `/property-images/{id}/{index}.jpg` khi BĐS thật sự có ảnh nhúng, tránh 404 ảnh fallback trên trang chủ; BĐS có ảnh vẫn tải qua route ảnh như cũ.
- Test mới: `backend/tests/test_local_full_endpoints.py` (3 test: lead magnet, automations, track-view site) và `backend/tests/test_local_full_artifacts.py` (3 test: redirect map khớp app, 301 đầy đủ, template không hard-code tên miền/secret thật).

### 12.2 Artefact chuẩn bị sẵn (chỉ local, placeholder)

Tất cả nằm trong `deploy/`, dùng placeholder `<...>`, không chứa tên miền thật hay secret thật:

- `deploy/env/ecosystem-cms.env.example` — mẫu biến môi trường (`PORT`, `DATABASE_URL`, `AUTH_SECRET`, `TOKEN_ENCRYPTION_KEY`, `IP_HASH_SALT`, `DEDUPE_HASH_SALT`, `APP_URL`, `SITE_URL`, `SITE_DOMAIN`, `CORS_ORIGINS`, `BRAND_NAME`, `HOTLINE`, `ZALO_URL`, `TRUST_PROXY_HOPS`, `MEDIA_ROOT`, các biến `BDS_SOURCE_*` tùy chọn, email tùy chọn...).
- `deploy/systemd/ecosystem-cms.service.template` — unit systemd chạy uvicorn `127.0.0.1:${PORT}` từ venv, đọc `EnvironmentFile`.
- `deploy/nginx/ecosystem-cms.conf.template` — vhost tên miền mới (HTTP→HTTPS, TLS placeholder, reverse proxy kèm forwarded headers).
- `deploy/nginx/old-domain-redirect.conf.template` — chuyển hướng 301 toàn bộ path tên miền cũ sang tên miền mới.
- `deploy/scripts/rollback_nginx.sh.template` — khôi phục cấu hình nginx đã backup + `nginx -t` + reload; từ chối chạy nếu còn placeholder; đã kiểm tra `bash -n`.
- `deploy/redirects/path-redirects.json` — redirect map path do `backend/scripts/export_redirect_map.py` sinh từ `backend/app/routers/seo.py` (schema `cms-path-redirects-v1`, 18 mục: 8 hardcoded + 10 pillar, tất cả 301).
- `deploy/README.md` — danh mục artefact, trạng thái local-only, thứ tự triển khai khi được duyệt, rollback mục tiêu < 5 phút, lưu ý redirect/tên miền.

Kiểm chứng tự động: redirect map xuất ra khớp hoàn toàn `ALL_REDIRECTS` của app, không tự chuyển chính nó, không có chuỗi redirect; mọi path nguồn trả 301 đúng đích; không có file nào trong `deploy/` chứa tên miền thật hoặc secret.

### 12.3 Bằng chứng kiểm thử local

- **Test suite**: `pytest -q backend/tests` → **165 passed**, 1 warning (29.45s).
- **Frontend build**: `npm run build` thành công (Vite 6.4.6, `dist/` mới; lưu ý backend cache `index.html` trong `_TEMPLATE_CACHE` nên phải restart API sau khi build lại).
- **Production-like local** (`ENV=production`, static `dist` + API chung `127.0.0.1:3102`, DB local; dev API `127.0.0.1:3101` và Vite `127.0.0.1:5173` vẫn chạy):
  - **131 URL public** lấy từ sitemap đều trả **200** HTML có `<title>` SSR (`<title data-seo-ssr="1">`); toàn bộ **56 route admin/auth** trả 200 shell SPA.
  - **Smoke trình duyệt SPA** toàn bộ menu admin + SEO + agent trên 3102: các trang lõi (danh mục BĐS, khách hàng, lead, sale, cài đặt, SEO...) render dữ liệu, không có lỗi console/network nghiêm trọng; trang chủ sạch lỗi sau 2 sửa trên; trang chi tiết BĐS tải ảnh bình thường.
  - **Lead Magnet admin**: mở `/admin/lead-magnet-content`, hiển thị đủ 43 mục báo cáo / 19 mục playbook, console sạch; **public** `/tai-lieu-dau-tu`: gửi form mở khóa nhận nội dung báo cáo, ghi nhận event; dữ liệu lead smoke local đã được dọn sạch (xóa 3 `lead_events` + 1 `leads`, `core.settings` automations xóa để về mặc định).
  - **Automations**: bật/tắt tác vụ và chạy thử `run-demo` hoạt động, có audit log; đã khôi phục trạng thái mặc định (3 tác vụ tắt).
  - **Khoảng trống ngoài MVP (ghi nhận, không mở rộng phạm vi)**: một số màn agent/AI/content/inbox/posts gọi endpoint nền tảng agent cũ (`/api/agent/*`, `/api/executive/snapshot`, `/api/social/*`, `/api/planning/*`, `/api/knowledge/*`, `/api/decision-center/*`, `/api/marketing-org/*`, `/api/ai-gateway/*`...) chưa được port nên trả 404 và UI hiện khung lỗi “Not found Thử lại” hoặc dữ liệu rỗng có xử lý mềm. Đây là khoảng trống đã biết, cần quyết định riêng nếu muốn port nền tảng agent.
  - **Hồ sơ broker của chủ tin**: trang chi tiết BĐS gọi `/api/public/agents/<slug>` cho tác giả là role `owner` bị 404 do quy tắc công khai hiện hành/legacy loại role quản trị khỏi hồ sơ môi giới; frontend đã bắt lỗi và fallback — hành vi đúng như thiết kế, không sửa.
- **Backup/restore drill local**: dump `/Users/linhnguyen21/workspace/backups/ecosystem-cms-local/cms-20261216-071312.dump` (88M, sha256 `32ee552435c6b893c5366db06ba8242614b0dd95d1087093beedcd91fccbcf62`); restore thử vào DB tạm khớp số dòng cả 43 bảng.
- **Đối chiếu adapter masked local**: `/Users/linhnguyen21/workspace/backups/ecosystem-cms-local/reconcile-local-masked.json` → `ok: true`, 0 blocker, 2 cảnh báo (`properties: dùng nguồn công khai thay thế`, `properties: CMS có thêm 2 bản ghi không có ở nguồn`), không lộ dữ liệu nhạy cảm.
- **Baseline DB local sau dọn dẹp**: properties 38, crm_customers 25, leads 13, articles 9, users 7 (analytics events tăng do event smoke local, không phải dữ liệu nguồn).
- **Server local đang chạy**: dev API `127.0.0.1:3101`, production-like `127.0.0.1:3102`, Vite `127.0.0.1:5173` (log `/tmp/ecosystem-cms-local-uvicorn.log`, `/tmp/ecosystem-cms-local-prodlike.log`).

### 12.4 Chưa làm / chờ duyệt Cổng 3

- Chưa deploy lên VPS/staging, chưa sửa nginx/DNS/tên miền, chưa backup ra ngoài VPS thật, chưa chạy adapter/đồng bộ với dữ liệu thật, chưa đổi bất kỳ thứ gì trên production, chưa commit/push.
- Khi được duyệt Cổng 3: dùng các template trong `deploy/` với giá trị thật qua env, chạy backup ngoài VPS + restore test, xác nhận redirect map 18 path + redirect tên miền cũ, rồi mới cutover; rollback theo `deploy/README.md`.

## 13. CMS dịch vụ (local, tạm bằng IP — 2026-12-16)

Phạm vi: hoàn thiện CMS dịch vụ chạy local (dev `127.0.0.1:3101`, production-like `127.0.0.1:3102`, Vite `127.0.0.1:5173`). **Chưa deploy production, chưa đổi tên miền/nginx/DNS, chưa sửa database production, chưa commit/push; CinnamonGo không bị tác động.** BĐS vẫn là dịch vụ mũi nhọn; tên miền trong DB local vẫn là `https://bdsdanang.site` (chưa đổi sang `nhadatnamdanang.vn`).

### 13.1 Backend đã bổ sung

- `services_registry.py`: registry `bds` (flagship, active), `varena`, `iqkids`, `farm` (satellite, planned); chuẩn hóa `domain`, `admin_url`, `service_key`, `admin_enabled` (StrictBool), `status`, `kind`, `hotline`, `notes`.
- `services/service_cms.py`: sự kiện đo lường dùng chung (page view, CTA click, utility use, affiliate click, lead/contact; kênh traffic, thiết bị, trang đích, nội dung) lưu trong `core.settings` dạng JSON, không cần migration; tách rõ **real / sample / not_connected** (event mẫu `meta.seeded`/`meta.sample`/`utm_source=dev-seed` chỉ tăng bucket sample, không cộng vào views/actions/affiliate/lead thật). Dashboard tổng + dashboard từng dịch vụ, báo cáo theo `day/week/service/channel/source/device/content/utility/affiliate_link/page`, health check (online/offline, response_ms, last_error, disk/memory/load/cpu, log nếu cấu hình `CMS_LOG_FILE`).
- `services/content_plan.py`: kế hoạch thử nghiệm 14 ngày (12 mục mặc định, `2026-12-16` → `2026-12-30`) gồm trạng thái đăng, nguồn phân phối, metrics, `metrics_source` (`not_connected/sample/manual/analytics`), quyết định `keep/fix/stop`.
- `services/satellite_articles.py` + mẫu bài vệ tinh (V-Arena, IQ Kids, Nông Sản Xanh): mỗi bài 1–3 link ngữ cảnh về BĐS có UTM (`utm_source=<service>&utm_medium=satellite&utm_campaign=...&utm_content=<slug>`), link nội bộ trong dịch vụ trước link BĐS, link affiliate tách riêng `rel="sponsored nofollow"`, kiểm tra hidden/sitewide/footer/sidebar, độ dài nội dung, trùng lặp shingle Jaccard, canonical/sitemap/robots.
- Affiliate: metadata sản phẩm/link theo dịch vụ (`service_key`, `position`, ghi chú hoa hồng, doanh thu); bắt buộc `revenue_evidence` khi ghi `revenue_amount`, hiển thị `revenue_recorded` / `needs_evidence` / `not_recorded`; redirect `/a/{slug}` ghi nhận click.
- Router `service_cms.py` + `satellite.py` đăng ký trước router `seo.py` (catch-all `/{full_path:path}`); toàn bộ API `/api/service-cms/*` yêu cầu scope `settings.system` + audit khi sửa cấu hình.

### 13.2 Frontend đã bổ sung

- Menu chính: `Tổng quan dịch vụ` (dashboard tổng) và nhóm **Dịch vụ** dạng accordion gồm **BĐS**, **V-Arena**, **Nông Sản Xanh**, **IQ Kids**; thêm `Báo cáo dịch vụ`, `Kế hoạch 14 ngày`, `Bài vệ tinh`, `Affiliate`.
- Đã bỏ các mục lead/tin đăng khỏi menu CMS chung và bỏ nút `Đăng tin` nhanh ở sidebar/header; không còn link `/dang-tin` trong shell CMS.
- Trang mới: `ServiceCmsPage` (tổng quan + 4 dashboard, form cấu hình dịch vụ có URL + bật/tắt nút sang quản trị riêng, health), `ServiceReportsPage` (lọc ngày/dịch vụ/nhóm/kênh, bảng KPI + nhãn dữ liệu thật/mẫu/chưa nối), `ContentPlanPage` (sửa trạng thái, nguồn phân phối, metrics, quyết định), `SatelliteArticlesPage` (hiển thị link nội bộ/BĐS/UTM/affiliate/lỗi kiểm tra), mở rộng `AffiliateAdminPage` (dịch vụ, vị trí, ghi chú hoa hồng/doanh thu, evidence, lọc click theo dịch vụ).
- `tabPaths.ts` thêm map `/admin/services/{bds,varena,iqkids,farm}`; `main.tsx` thêm route lồng `/admin/services/:serviceKey`; `SiteProductsPage` khi lưu config merge giữ field hiện có.

### 13.3 Bằng chứng kiểm thử local

- **Backend test**: `python -m pytest -q` (venv dùng chung) → **172 passed**, 1 warning (34.12s), gồm test phân quyền `settings.system`, đo lường sự kiện, affiliate click + revenue evidence, cấu hình dịch vụ, báo cáo, content plan, satellite validator.
- **Frontend**: `npm run build` thành công (Vite 6.4.6); `npm run typecheck` chỉ còn lỗi có sẵn từ trước (`server/ai/prompts/contentValidator.ts`, `vite.config.ts` thiếu type Node), không phát sinh lỗi mới.
- **Smoke API local có xác thực** (token admin local, không in secret):
  - `/api/service-cms/overview` trả 4 dịch vụ: `bds` data_status `real`, `varena/iqkids/farm` data_status `not_connected`.
  - `/api/service-cms/health`: CMS `online`, DB `ok`; `disk.free_gb=13.46` (5.9%), `memory.used_mb=16827.1/24576` (68.5%), `load_avg=[2.47,2.58,2.44]`, `cpu_count=10`; log `available=false` (chưa cấu hình `CMS_LOG_FILE`). Đây là số liệu **máy local**, không phải VPS production. Dịch vụ: `bds` `not_checked`, 3 dịch vụ còn lại `not_connected` (chưa có domain/URL).
  - `/api/service-cms/satellite/articles`: tổng 3 bài, hợp lệ 3, 0 lỗi; mỗi bài 2 link BĐS + 2 link nội bộ + 0 affiliate.
  - `/api/service-cms/content-plan`: 12 mục, kỳ `2026-12-16` → `2026-12-30`.
- **Smoke trình duyệt SPA local** (`http://localhost:5173`, build dev, phiên admin local):
  - Đăng nhập admin local, menu hiển thị `Tổng quan dịch vụ`, nhóm `Dịch vụ` với 4 submenu; không còn mục lead/tin đăng hay link đăng tin nhanh.
  - Mở đúng cả 4 dashboard `/admin/services/bds`, `/admin/services/varena`, `/admin/services/iqkids`, `/admin/services/farm`: BĐS hiển thị **109 sự kiện thật, 4 sự kiện mẫu tách riêng** (32 lượt xem, 77 tương tác, 6 dùng tiện ích, 1 affiliate click, 2 lead); 3 dịch vụ vệ tinh hiển thị `Chưa nối dữ liệu`.
  - Cấu hình nút `Quản trị riêng` cho BĐS qua UI: nhập URL `http://127.0.0.1:3102/admin/properties`, bật `on`, lưu → toast thành công, nút thành link đúng URL; sau đó **đã khôi phục** về tắt/trống để không để lại cấu hình thử.
  - Các trang `Báo cáo dịch vụ`, `Kế hoạch 14 ngày`, `Bài vệ tinh`, `Affiliate`, `Sản phẩm vệ tinh`, `Nhật ký hoạt động`, `Tổng quan dịch vụ` render dữ liệu, không lỗi console; log audit ghi nhận thay đổi cấu hình dịch vụ.
  - Viewport hẹp 524px: không tràn ngang (`scrollWidth` = viewport); console chỉ có log Vite/React DevTools.
- **Production-like 3102**: `/api/health` và `/admin/dashboard` trả 200; serve asset build mới (`ServiceCmsPage`, `ServiceReportsPage`, `ContentPlanPage`, `SatelliteArticlesPage`).
- **Backup/restore local**: dump `/Users/linhnguyen21/workspace/backups/ecosystem-cms-local/cms-20261216-071312.dump` (88M, sha256 `32ee552435c6b893c5366db06ba8242614b0dd95d1087093beedcd91fccbcf62`); drill restore vào DB tạm đã khớp 43 bảng (mục 12.3). Không chạy backup/restore trên production.

### 13.4 Chưa làm / giới hạn / việc cần duyệt riêng

- CMS chung mới dựng và smoke **local**, chạy tạm bằng IP; **chưa deploy lên VPS**, chưa nối dữ liệu thật của V-Arena/IQ Kids/Nông Sản Xanh, chưa nối đo lường/sitemap/robots của các dịch vụ vệ tinh, chưa có bài thật nào được publish.
- Dữ liệu BĐS local là dữ liệu local (có event thật từ smoke local và 4 event mẫu seeded); sản phẩm/link affiliate hiện là dữ liệu demo/local; doanh thu chỉ ghi khi có `revenue_evidence` thật.
- Chưa kiểm tra health probe thực tế tới domain ngoài; health chỉ gọi khi bấm kiểm tra. Log đọc an toàn cần cấu hình `CMS_LOG_FILE` khi triển khai.
- **Cần duyệt riêng trước khi triển khai/đổi miền**: deploy CMS lên VPS; tạo DNS/TLS/vhost; áp dụng redirect 301 (map 18 path + tên miền cũ); cập nhật canonical/sitemap/robots theo miền mới `nhadatnamdanang.vn`; backup production và diễn tập restore; cấu hình env/secret thật (không dùng giá trị local); nối sự kiện đo lường + admin URL cho từng dịch vụ; xuất bản nội dung/bài vệ tinh; bất kỳ thay đổi nào với production hoặc CinnamonGo (CinnamonGo phải giữ nguyên).
- Server local vẫn đang chạy để người dùng smoke: dev API `127.0.0.1:3101`, production-like `127.0.0.1:3102`, Vite `127.0.0.1:5173`.

## 14. Staging CMS bằng IP + đo lường thật BĐS + kho deal/affiliate vệ tinh + nội dung nháp (2026-12-16)

Phạm vi đã làm trong đợt này: deploy CMS staging lên VPS bằng IP riêng (`http://112.213.87.124:3180`), không đổi DNS/TLS/nginx/canonical/sitemap/robots/redirect của BĐS production, không sửa database production, CinnamonGo không bị tác động. Tên miền BĐS đang chạy thật là **bdsnamdanang.vn** (`bdsdanang.site` đã 301 per-URL); không chuyển sang `nhadatnamdanang.vn` trong đợt này. CMS chạy tạm bằng IP, chưa có tên miền chính thức.

### 14.1 Nhánh/commit và deploy staging

- Nhánh: `feature/cms-staging-20261216` (đã push lên remote); commit đo lường `661149f`, kho deal `15d2d25`, nội dung nháp/duyệt `3c28743`.
- VPS: `112.213.87.124`, thư mục `/var/www/ecosystem-cms`, systemd `ecosystem-cms-staging` lắng nghe `0.0.0.0:3180`; env server `/etc/ecosystem-cms/ecosystem-cms.env` (chmod 600, không nằm trong Git/không in ra báo cáo); log `/var/log/ecosystem-cms/app.log`; PostgreSQL staging `ecosystem_cms_staging` (alembic `0001_baseline`).
- Deploy bằng tar loại trừ `.git/node_modules/__pycache__/._*`; sau khi giải nén đã xóa `._*`, `chown -R ecosystem-cms:ecosystem-cms`, restart service. Không sửa cấu hình nginx production.
- Tài liệu vận hành/deploy vẫn dùng placeholder cho tên miền; tên miền thật chỉ cấu hình qua env/DB.

### 14.2 Đo lường thật BĐS vào CMS

- Endpoint public `/api/public/track-view` và `/api/public/events` (cùng `/api/public/leads/event`, tiện ích, `/a/{slug}`) ghi `AnalyticsEvent` kèm `site_key`, thiết bị, referrer, UTM, landing page, nội dung, property/affiliate; hash IP + loại bỏ PII; event mẫu (`meta.seeded`/`meta.sample`/`utm_source=dev-seed`) tách bucket sample, không cộng vào số thật.
- Frontend CMS (trang BĐS/leadGen) gọi tracking endpoint; khi chạy trên staging IP thì ghi vào DB staging. Trang BĐS production `bdsnamdanang.vn` **chưa được sửa/trỏ** sang staging trong đợt này.
- Dashboard/`api/service-cms/reports` tách `real_events`/`sample_events`, views, CTA clicks, call clicks, affiliate clicks, kênh traffic, top CTA, landing/content.
- Smoke staging: trước smoke `affiliate_clicks=1, real_events=8`; sau khi bấm thử link deal smoke tăng `affiliate_clicks=2, real_events=9` (đây là event smoke staging, không phải traffic thật từ production).

### 14.3 Kho deal Shopee + affiliate vệ tinh

- `services/deal_vault.py` + `routers/deal_vault.py`: lưu trong `core.settings` key `deal_vault_v1` (deals/history/carts/assignments/meta.version), không cần migration; tự tạo/cập nhật `AffiliateLink` theo deal để dashboard đếm click.
- Provider: Shopee Affiliate Open API (`SHOPEE_AFFILIATE_APP_ID`, `SHOPEE_AFFILIATE_SECRET`, endpoint `SHOPEE_AFFILIATE_ENDPOINT` mặc định GraphQL) có probe đọc an toàn; ACCESSTRADE (`ACCESSTRADE_API_KEY`, `ACCESSTRADE_PUBLISHER_ID`, `ACCESSTRADE_CAMPAIGN_APPROVED`, `ACCESSTRADE_FEED_URL`) chờ duyệt chiến dịch; nhập thủ công luôn dùng được.
- Trạng thái staging: `shopee` = `waiting_credentials` thiếu `SHOPEE_AFFILIATE_APP_ID/SECRET`; `accesstrade` = `waiting_credentials` thiếu `ACCESSTRADE_API_KEY/PUBLISHER_ID`; probe Shopee báo `waiting_credentials`, không gọi ra ngoài; chưa tạo deal tự động nào.
- Kho deal: chuẩn hóa item (bắt buộc product/shop/name/link/giá thật), dedupe theo hash service+source+product+shop, lịch sử thay đổi, tính điểm 0–100 kèm lý do, ẩn tự động khi tắt/link lỗi/hết hàng/hết ưu đãi/quá 168h, cảnh báo; bộ lọc danh mục/từ khóa/giảm giá/hoa hồng/giá/lượt bán/đánh giá/loại shop/còn hàng/sắp hết hạn/sắp xếp; hoa hồng ước tính chỉ khi dữ liệu thật đủ.
- Giỏ/vị trí: mã vị trí `bds:trang-chinh`, `varena:ket-qua-cong-cu`, `iqkids:cuoi-bai`, `nongsan:trang-chinh` (và mẫu trong bài/sidebar/sticky-mobile); mỗi vị trí chỉ 1 lịch hoạt động trùng giờ (chống 409), bật/tắt, đổi giỏ theo khung giờ; giỏ không xóa khi còn gán.
- Widget/API: `GET /api/public/deal-widget?placement=...` cache `max-age=60`, ETag + 304; `GET /go/deal/{id}` ghi `affiliate_click` rồi 302 sang link thật kèm tag `ec_service/ec_placement/ec_cart/ec_deal/ec_product/ec_page`; `GET /widgets/deal-widget.js` script nhẹ; card có `rel="sponsored nofollow noopener"`, `target="_blank"`, disclosure affiliate rõ ràng, empty state an toàn.
- CMS UI mới: menu `Kho deal & vị trí` (`DealVaultPage`) gồm trạng thái provider/probe/sync, nhập thủ công, bộ lọc, danh sách deal/điểm/lý do/cảnh báo, quản lý giỏ + thứ tự + ghi chú + lịch, gán vị trí, xem trước trang vệ tinh mô phỏng + mã nhúng.
- Smoke staging: API nhập 1 deal **SMOKE TEST** (nhãn rõ không phải deal thật, link `example.com`) → tạo giỏ/vị trí → widget 200 có item + disclosure, `If-None-Match` trả 304 → `/go/deal/...` trả 302 kèm tag, dashboard affiliate_clicks +1; sau smoke đã **tắt deal, xóa lịch gán và giỏ**, widget về empty state `no_active_cart`. Không có dữ liệu sản phẩm/giá/hoa hồng/link Shopee thật nào được bịa.

### 14.4 Bài vệ tinh + kế hoạch 14 ngày dạng nháp

- 3 bài vệ tinh (V-Arena, IQ Kids, Nông Sản Xanh) đánh dấu `approval_status: pending`, `approval_note` nháp chờ duyệt chính xác từng chữ, `robots: noindex,nofollow`, `sitemap: false`; public API/sitemap chỉ trả bài `approved` nên hiện công khai rỗng, chi tiết trả 404.
- Mỗi bài có 1–2 link ngữ cảnh về BĐS (đường dẫn nội bộ thuộc danh sách trang BĐS cho phép, render ra URL đầy đủ theo miền BĐS cấu hình), UTM `utm_source=<service>&utm_medium=satellite&utm_campaign=<service>_14d&utm_content=<slug>`, anchor tự nhiên đa dạng, có đoạn ngữ cảnh; không footer/sidebar/sitewide, không link ẩn, không nhồi anchor 1 từ, thân bài đủ dài, kiểm tra trùng lặp shingle.
- Kế hoạch 14 ngày (12 mục dịch vụ BĐS/V-Arena/IQ Kids/Nông Sản Xanh) mặc định trạng thái `draft`, `approval_status: pending`, `metrics_source: not_connected`; đích BĐS gắn UTM `utm_source=<service>&utm_medium=content_plan&utm_campaign=content_14d&utm_content=<id>`. API chặn đánh dấu `published` nếu chưa `approval_status=approved`.
- UI `Kế hoạch 14 ngày` hiển thị badge duyệt và cho chọn trạng thái duyệt; `Bài vệ tinh` hiển thị badge nháp chờ duyệt/đã duyệt, robots/sitemap.

### 14.5 Bằng chứng kiểm thử cuối

- Backend: `pytest -q backend/tests` → **181 passed**, 1 warning (33.49s), gồm test mới cho kho deal, widget/ETag/click, đo lường BĐS, chặn nội dung chưa duyệt và UTM kế hoạch.
- Frontend: `npm run build` thành công (Vite 6.4.6), có chunk `DealVaultPage`, `ContentPlanPage`, `SatelliteArticlesPage`; staging serve đúng các chunk mới (HTTP 200).
- Staging smoke (IP `http://112.213.87.124:3180`): `/healthz`, `/readyz`, `/`, `/admin`, `/api/health` = 200; widget 4 vị trí đều empty state `no_active_cart`; RBAC các API admin không token = 401; satellite public `[]`; content plan 12 mục `draft/pending`; provider waiting_credentials; health CMS `online`, DB `ok`.
- Tài nguyên VPS thật tại thời điểm smoke: disk `/` 4.3G trống (78% đã dùng; API ghi 4.27GB/21.8% trống), RAM tổng 1976MB, còn trống ~658–668MB (dùng 66.2%), 1 CPU, load average `0.13 / 0.10 / 0.09`.
- Backup staging: `/root/backups/ecosystem-cms-staging/prechange-20261216-085656/` (state + system-config trước deploy), `prechange-20261216-0914-code.tgz` (code trước deploy mới); dump DB staging `/root/backups/ecosystem-cms-staging/staging-db-20261216-0916.dump` (89K, sha256 `5df78862eb95176993f8a05b684fc6bcf081dfef0e4674fca865b8c600cc1742`), đã copy ra ngoài VPS tại `/Users/linhnguyen21/workspace/backups/ecosystem-cms-staging/`; drill restore vào DB tạm `ecosystem_cms_staging_restore_check` khớp **44 bảng, 1 user**, sau đó đã xóa DB tạm.
- Rollback nhanh: giải nén `prechange-20261216-0914-code.tgz` vào `/var/www/ecosystem-cms`, `chown -R ecosystem-cms:ecosystem-cms`, `systemctl restart ecosystem-cms-staging`; nếu cần khôi phục dữ liệu staging dùng dump trên. Không đụng production/nginx/DNS.
- Backup local trước đó vẫn giữ: `/Users/linhnguyen21/workspace/backups/ecosystem-cms-local/cms-20261216-071312.dump` (88M) và drill local 43 bảng (mục 12.3).

### 14.6 Báo cáo ba cột (thật đã nối / mẫu-demo / chưa nối-chờ quyền)

| Thật đã nối (staging CMS bằng IP) | Mẫu-demo / nháp (không tính là thật) | Chưa nối / chờ quyền hoặc chờ duyệt |
| --- | --- | --- |
| CMS staging chạy systemd cổng 3180, health DB ok, RBAC admin 401/403, audit log; 4 dashboard dịch vụ; báo cáo kênh/nguồn; đo lường `/api/public/track-view`, `/api/public/events`, tiện ích, affiliate `/a/{slug}` ghi `AnalyticsEvent` tách real/sample; kho deal nhập thủ công, dedupe/lịch sử/ẩn tự động/lọc/điểm, giỏ + lịch vị trí chống trùng, widget API ETag/304 + JS + empty state, `/go/deal/{id}` 302 gắn tag và cộng affiliate_click; CMS UI mới cho kho deal, kế hoạch, bài vệ tinh; backup staging + dump + restore drill 44 bảng. | 3 bài vệ tinh đang là **nháp chờ duyệt** (`pending`, noindex, không public/sitemap); kế hoạch 14 ngày 12 mục **draft/pending**, metrics `not_connected`; 1 deal **SMOKE TEST** đã tắt và xóa giỏ/lịch gán sau smoke (vẫn còn bản ghi deal tắt trong kho staging, link auto `example.com`); 1 click smoke trong analytics staging (real_events 8→9, affiliate_clicks 1→2); event mẫu/seed tách riêng bucket sample; dữ liệu demo/local không trộn vào số thật. | Trang BĐS production `bdsnamdanang.vn` chưa được sửa/trỏ để gửi sự kiện về CMS staging; chưa deploy production, chưa đổi DNS/TLS/nginx/canonical/sitemap/robots/redirect; chưa có tên miền CMS chính thức; Shopee Affiliate Open API thiếu `SHOPEE_AFFILIATE_APP_ID/SECRET` (probe không gọi ngoài); ACCESSTRADE thiếu `ACCESSTRADE_API_KEY/PUBLISHER_ID` và chưa có chiến dịch được duyệt; chưa có sản phẩm/giá/hoa hồng/doanh số/đánh giá/link Shopee thật hay auto-sync; V-Arena/IQ Kids/Nông Sản Xanh chưa nối admin/đo lường thật; chưa xuất bản bài vệ tinh/nội dung thật (chờ duyệt chính xác từng chữ). |

**Dừng tại đây chờ duyệt riêng** trước khi: xuất bản nội dung thật/bài vệ tinh, nối đo lường thật từ `bdsnamdanang.vn` sang CMS, nối admin/đo lường các dịch vụ vệ tinh khác, cấp credential Shopee/ACCESSTRADE, đổi DNS/domain/nginx production, sửa database production, hoặc mở CMS trên tên miền chính thức.


## 15. Đợt cắt gọn và sửa sai CMS staging (2026-12-16, tiếp theo kiểm tra chỉ đọc)

Phạm vi: chỉ sửa CMS staging bằng IP `http://112.213.87.124:3180` và code nhánh `feature/cms-staging-20261216`; không deploy production, không đổi DNS/domain/nginx/canonical/sitemap/robots/redirect của `bdsnamdanang.vn`, không sửa DB production BĐS, không đụng CinnamonGo, không publish nội dung thật. Đây là đợt cắt gọn/sửa sai, không thêm tính năng.

### 15.1 Backup và baseline trước khi sửa

- Timestamp backup: `cut-20261216-102642`. Trên VPS: `/root/backups/ecosystem-cms-staging/cut-20261216-102642/` gồm `code.tgz`, `staging-db.dump`, `env.backup` (env không được đọc/in ra, không nằm trong Git). Bản ngoài VPS: `/Users/linhnguyen21/workspace/backups/ecosystem-cms-staging/cut-20261216-102642/` gồm `code.tgz`, `staging-db.dump`, `local-code.tgz`.
- Baseline menu 19 mục gồm nhiều màn BĐS cũ (Lead/CRM/Sales/tin đăng/token/VIP/Pillar/Cluster/Integrations/AI Agent/SEO Posts/Categories/Tags/Team/Phân quyền & Gói...). Baseline overview báo `real=20`, `sample=1`; top kênh là host staging `112.213.87.124:3180`; kế hoạch mặc định 12 mục có tiêu chí lead/order và link BĐS gượng ép; kho deal 1 deal `[SMOKE TEST]` link `example.com`; 3 bài vệ tinh còn link BĐS không phù hợp (chi phí sinh hoạt/đi chợ, chọn khu dân cư, sân cầu lông).

### 15.2 Kết quả cắt/sửa chính

- **Menu & màn chung**: cắt còn `Tổng quan dịch vụ`, `Dịch vụ` (đúng thứ tự BĐS, V-Arena, Nông Sản Xanh, IQ Kids), `Báo cáo dịch vụ`, `Kế hoạch 14 ngày`, `Bài vệ tinh`, `Kho deal & vị trí`; nhóm quản trị gồm `Người dùng & quyền` (gộp Team + Phân quyền & Gói + Users, bỏ hồ sơ môi giới/ví/gói), `Nhật ký hoạt động`, `Cấu hình hệ thống`. Route cũ bị bỏ (ví dụ `/admin/leads`, `/admin/affiliate`) chuyển an toàn về `/admin/dashboard`; không còn màn Not found/trắng.
- **Phân loại dữ liệu**: `services/analytics.py` phân loại `real`/`sample`/`smoke` theo marker (`seeded`, `dev-seed`, `smoke`, `staging`, `test`, `qa`, `/mau-staging`, host staging `112.213.87.124`/`:3180`/localhost/127.0.0.1). KPI/kênh/nguồn/click affiliate chỉ tính `real`; event `call_click`/lead cũ không còn là KPI dùng chung. Cùng chuẩn hóa kênh/nguồn, bỏ host/tag test khỏi kênh, gộp tiện ích vay `loan`/`tinh_lai_vay` → `tinh-lai-vay`, loại `/mau-staging`, CTA lạ. Hiển thị thời gian theo `Asia/Saigon` dạng `HH:mm dd/mm/yyyy`, không in ISO UTC thô/micro giây trên UI.
- **Số liệu trước → sau trên staging (30 ngày)**: DB có 21 event (1 `call_click` bị loại theo thiết kế vì là KPI liên hệ cũ) → trước sửa UI báo **20 sự kiện thật** (sai do gộp nhầm session `smoke-bds-*`, `staging_smoke`, referrer host staging...); sau sửa báo **0 sự kiện thật, 19 smoke + 1 mẫu bị loại khỏi KPI/kênh/click affiliate**; `total_deals=1` là deal kiểm thử (`real_deals=0, test_deals=1`), `total_carts=0, total_assignments=0`.
- **Dashboard/đội ngũ vận hành**: overview chỉ KPI tổng + thẻ 4 dịch vụ có nút `Quản trị riêng` (BĐS hiển thị đúng `bdsnamdanang.vn`; URL quản trị riêng chưa cấu hình nên nút tắt kèm lý do `Chưa cấu hình URL quản trị riêng`, không tự bịa URL). 3 dịch vụ chưa nối dữ liệu hiển thị màn gọn `Chưa nối dữ liệu` + checklist quản trị riêng/đo lường/affiliate/sức khỏe + nút cấu hình, không dashboard số 0. Báo cáo chi tiết chỉ ở `Báo cáo dịch vụ`, có định nghĩa kênh/nguồn và bộ lọc kênh theo giá trị thật đã chuẩn hóa; bảng rỗng ghi rõ chưa nối dữ liệu thay vì số 0 giả.
- **Kho deal/affiliate**: gộp luồng `Kho deal → Giỏ → Vị trí → Xem trước/mã nhúng → Đếm click`; bỏ menu Affiliate CRUD riêng; deal kiểm thử gắn nhãn, bị backend/UI chặn khỏi giỏ thật/widget/KPI; click thật lấy từ báo cáo `affiliate_link`, hiển thị số smoke/mẫu bị loại; provider Shopee/ACCESSTRADE chờ quyền, nút Đồng bộ/Kiểm tra bị tắt kèm lý do, không lộ tên biến env; mã nhúng staging ghi rõ chỉ dùng thử HTTP/IP, có cờ `is_production_ready` để chỉ xuất bản HTTPS khi CMS có tên miền HTTPS thật; deep link `/admin/deal-vault` giữ nguyên khi refresh.
- **Nội dung**: kế hoạch đúng **14 mục/14 ngày** (không còn 12), tiêu chí chỉ views/clicks/utility use/affiliate click/chất lượng kênh; mục dịch vụ chưa nối hiển thị `Chưa nối dữ liệu`; bỏ tiêu chí lead/order/Zalo sale. 3 bài vệ tinh đã bỏ link BĐS gượng ép (Nông Sản Xanh 0 link BĐS; IQ Kids chỉ giữ ngữ cảnh khu dân cư gần trường; V-Arena giữ ngữ cảnh Nam Hòa Xuân hợp lý), rõ nguồn, canonical tương đối khi chưa có tên miền, vẫn nháp/chưa công khai.
- **Người dùng/quyền, nhật ký, cấu hình**: `Người dùng & quyền` hiển thị đúng 1 tài khoản staging (khớp số hiển thị menu), không ví/gói/token/VIP/hồ sơ công khai; `Nhật ký hoạt động` diễn giải câu chữ tiếng Việt, thời gian Saigon, chi tiết thay đổi mở rộng; `Cấu hình hệ thống` gộp một nơi cấu hình chung + khóa AI (khóa che, không lộ key), trạng thái AI lấy từ nguồn duy nhất; bỏ Telegram lead alert/OTP/agent sync khỏi UI chung.
- **Rà soát từ khóa sót**: UI/route CMS chung không còn `Lead Intelligence`, `Pillar & Cluster`, `tin đăng`, `CRM`, `VIP`, `token`, `example.com`, `CONNECTED`, `Runtime`, `probe`, `deal_vault`. Các tên kỹ thuật nội bộ còn trong code nhưng không hiển thị (query param `probe`, giá trị trạng thái `connected`/`not_connected`, `entity_type=deal_vault` được map nhãn `Kho deal`) và code bộ định tuyến BĐS public/legacy (ví dụ public site route trong `src/main.tsx`, router cũ backend) được giữ nguyên có chủ đích để không phá trang BĐS đã xong và tránh mở rộng phạm vi; menu/route chung không dẫn tới các màn/API kế thừa đó.

### 15.3 Kiểm thử và bằng chứng staging

- Backend: `/Users/linhnguyen21/workspace/real-estate-ai-marketing-agent-cms/backend/.venv/bin/python -m pytest -q backend/tests` → **184 passed**, 1 warning.
- Frontend: `npm run build` thành công (Vite); deploy staging bằng rsync `backend/app`, `content`, `dist` + restart `ecosystem-cms-staging`.
- Smoke staging bằng browser headless 2 viewport (desktop 1440×900, mobile 390×844) và browser in-app 524×593 trên 12 màn CMS chung: không tràn ngang (`scrollWidth-clientWidth=0`) ở cả desktop/mobile, không nút bị cắt; menu mobile mở được đủ 9 mục, thứ tự đúng; ảnh chụp lưu tạm tại `/tmp/ec_shot_*.png` (không commit).
- Luồng kho deal smoke trên staging: tạo giỏ kiểm thử → gán vị trí `bds:trang-chinh` → xem trước/mã nhúng staging có cảnh báo HTTP/IP → xóa lịch gán/giỏ về `0/0` (audit ghi nhận). Không nhập thêm deal thật, không publish nội dung.
- Health: `GET /api/service-cms/services/bds/health?probe=1` (đọc public) trả `online`, HTTP 200, ~419ms, ngưỡng chậm >1200ms/quá giờ >1500ms, `checked_at` giờ Saigon; 3 dịch vụ vệ tinh `probe_enabled=false` kèm lý do và nút kiểm tra bị tắt.
- Route cũ: `/admin/leads` → `/admin/dashboard`; deep link `/admin/deal-vault` refresh vẫn đúng màn; API classification/health/audit/users/content-plan/satellite-deal đều trả nhãn tiếng Việt và timestamp Saigon.

### 15.4 Báo cáo ba cột sau đợt cắt/sửa

| Thật đã nối (staging) | Mẫu/mock/nháp (không tính là thật) | Chưa nối / chờ quyền hoặc chờ duyệt |
| --- | --- | --- |
| CMS staging systemd cổng 3180; menu/màn chung sau cắt; đo lường thật BĐS có phân loại provenance (real/sample/smoke) và chuẩn hóa kênh/nguồn/tiện ích; báo cáo KPI thật + loại trừ smoke/mẫu; kho deal nhập thủ công, giỏ/lịch vị trí, preview/embed staging, widget API, click thật từ báo cáo; health BĐS thử probe thật; nhật ký câu chữ; người dùng & quyền; cấu hình/AI status một nguồn; backup staging + code trước thay đổi. | 1 deal `[SMOKE TEST]` ẩn, link `example.com`, không vào giỏ/widget/KPI; 19 event smoke + 1 event mẫu bị loại khỏi KPI; 3 bài vệ tinh nháp chờ duyệt (noindex, chưa public); kế hoạch 14 ngày nháp/chờ duyệt, metrics `Chưa nối dữ liệu`; mã nhúng chỉ dùng thử staging HTTP/IP. | `bdsnamdanang.vn` production chưa được sửa/trỏ gửi sự kiện về CMS; chưa có tên miền HTTPS chính thức cho CMS nên chưa xuất bản mã nhúng production; URL quản trị riêng BĐS chưa cấu hình nên nút tắt kèm lý do; V-Arena/Nông Sản Xanh/IQ Kids chưa nối dữ liệu/đo lường/health; Shopee Affiliate/ACCESSTRADE thiếu credential/quyền nên chưa đồng bộ; chưa publish nội dung thật; chưa deploy production/đổi DNS/nginx/DB production. |

**Dừng tại đây chờ duyệt riêng** trước khi deploy production, đổi DNS/domain/nginx/canonical/sitemap/robots/redirect, sửa DB production BĐS, cấp quyền/credential thật Shopee/ACCESSTRADE, nối dữ liệu thật cho 3 dịch vụ vệ tinh, hoặc publish nội dung/bài vệ tinh.


## 16. Landing thương hiệu mẹ House & Life trên staging (2026-12-16)

Phạm vi: triển khai landing `House & Life` trên **staging bằng IP** `http://112.213.87.124:3180/house-and-life` và code nhánh `feature/cms-staging-20261216`. Người dùng xác nhận đã mua tên miền `houseandlife.vn`, nhưng **chưa có phê duyệt riêng** cho DNS/TLS/nginx production, deploy production, Search Console/sitemap production, sửa DB production BĐS hay đụng CinnamonGo; tất cả các phần đó vẫn giữ nguyên. Trang BĐS `bdsnamdanang.vn` không bị sửa/xây lại và không bị CMS chặn; sale vẫn tự đăng bài trên trang BĐS.

### 16.1 Phần đã triển khai trong code

- **Backend landing**: `services/house_and_life.py`, `routers/house_and_life.py` (gắn trước router `seo` để không bị fallback legacy nuốt route), template SSR `templates/house_and_life.html`, asset tĩnh `static/house_and_life/assets/` (`styles.css`, `app.js`, 2 ảnh gia đình WebP đã nén, không dùng ảnh biệt thự sang trọng).
- **Route**: `GET /house-and-life` (SSR tiếng Việt, title/meta/canonical/OG/JSON-LD Organization+WebSite, heading đúng thứ bậc, ảnh có alt); `GET /house-and-life/assets/{path}` (chặn traversal/file lạ); `GET /house-and-life/game/{slug}` (chỉ mở game đã duyệt đủ checklist, hiện chưa có game nào); `GET /house-and-life/sitemap.xml` (404 trên host preview/staging, XML khi host production); `GET /api/public/house-and-life/config`; `POST /api/public/house-and-life/house-lead`; `POST /api/public/house-and-life/life-registration`; `GET /api/house-and-life/summary` (yêu cầu quyền `settings.system`).
- **Nội dung landing**: thông điệp `More than living.`, định vị `Kiến tạo giá trị sống, từ ngôi nhà đến cuộc sống mỗi ngày.`, hai cửa House (đứng trước, CTA `Tìm nơi ở phù hợp`, slogan House `Vững tâm an cư, kiến tạo tương lai.`, link sang `bdsnamdanang.vn` kèm UTM `utm_source=houseandlife`) và Life (`Sống tốt trong ngôi nhà đó`, `Khám phá Life`); hành trình 4 giai đoạn; 3 tiện ích vay/sang tên/giá mỗi m² dùng đúng công thức + giả định + ngày cập nhật của CMS, có link tra giá đất Nam Hòa Xuân; khối Life ghi đúng trạng thái `Đang chuẩn bị`/`Sắp mở` (V-Arena, IQ Kids, Nông Sản Xanh, Giải trí HTML tách khỏi IQ Kids, không gắn nhãn giáo dục); bài viết theo hành trình lấy từ kho bài vệ tinh (3 bài nháp chờ duyệt, gắn nhãn staging); khối deal chỉ hiện khi có cấu hình/vị trí `houseandlife:trang-chinh` (staging hiện rỗng, production ẩn khi không có deal thật); phần niềm tin, chính sách riêng tư/điều khoản/công bố affiliate, footer cấu hình từ config/hotline.
- **Đo lường**: `services/analytics.py` bổ sung alias `house_click`, `house_lead_submit`, `life_registration`, `game_play`, `game_duration`; event landing ghi `site_key=houseandlife`, UTM/kênh/nguồn/thiết bị, `cta_location`, `tool_key`, thời lượng chơi, lượt quay lại; PII bị lọc khỏi metadata. Utility calculate nhận `site_key` và ghi `utility_use`. KPI trong CMS tại **Báo cáo dịch vụ** có khối `Landing House & Life — chỉ số thật` gọi `/api/house-and-life/summary`, tách `real` khỏi `sample`/`smoke` (traffic staging/kiểm thử không vào KPI thật), hiển thị tỷ lệ quay lại, click House, dùng tiện ích, game, affiliate, đăng ký Life, nhu cầu House, số đăng ký Life test/thật.
- **Tách form House/Life**: form House chỉ gửi sang CRM BĐS qua webhook `HOUSE_CRM_LEAD_WEBHOOK` cấu hình ở server, **không lưu lead trong CMS chung**; chưa cấu hình webhook thì staging chạy chế độ test ghi rõ, production trả 503 báo chưa nối CRM. Form Life lưu bảng riêng `analytics.house_and_life_registrations` (đánh dấu `is_test` theo host preview) để đo nhu cầu theo dịch vụ, không lưu giá trị liên hệ vào event analytics. Có honeypot, kiểm tra thời gian điền tối thiểu, validation, consent, rate limit riêng 2 form.
- **Deal vault**: thêm dịch vụ `houseandlife`, danh mục đồ nhà ở/nội thất/thiết bị gia dụng/đồ chuyển nhà, vị trí `houseandlife:trang-chinh`; deal card trỏ qua `/go/deal/{id}` để server đếm `affiliate_click` một lần (tránh đếm đúp phía client), kèm `sync_time`/`updated_at`/affiliate disclosure; chưa có credential Shopee/ACCESSTRADE nên chưa đồng bộ deal thật.
- **Game floor**: `content/house-and-life/games.json` giữ trạng thái `pending_prompt_file`, danh sách rỗng; **không tự bịa danh mục 12 game** vì chưa có file prompt sàn game đã chốt. Khung chơi lazy iframe sandbox, nút thoát/quay lại, đo `game_play`/`game_duration` đã sẵn trong code nhưng chưa mở game nào.
- **Migration & cấu hình**: `deploy/sql/20261216_house_and_life.sql` tạo bảng đăng ký Life trong schema `analytics`; `deploy/env/ecosystem-cms.env.example` bổ sung biến tùy chọn `HOUSE_SITE_URL`, `HOUSE_AND_LIFE_URL`, `VARENA_PUBLIC_URL`, `IQKIDS_PUBLIC_URL`, `NONGSAN_PUBLIC_URL`, `GAME_PUBLIC_URL`, `HOUSE_CRM_LEAD_WEBHOOK` (không điền secret thật vào repo).

### 16.2 Backup, deploy staging và bằng chứng kiểm thử

- **Backup trước thay đổi**: `/root/backups/ecosystem-cms-staging/house-and-life-20261216-112905/` gồm `code.tgz`, `staging-db.dump`, `env.backup` (env chmod 600, không đọc/in ra); đã copy bản ngoài VPS về `/Users/linhnguyen21/workspace/backups/ecosystem-cms-staging/house-and-life-20261216-112905/` (`code.tgz`, `staging-db.dump`).
- **Deploy staging**: rsync `backend/app`, `content`, `dist`, `deploy/sql`; chạy migration `20261216_house_and_life.sql` trên DB staging `ecosystem_cms_staging` (CREATE TABLE + 2 index, không đụng DB BĐS production); restart `ecosystem-cms-staging` (active, 0.0.0.0:3180). Route cũ `/`, `/admin/dashboard`, `/api/health` vẫn 200.
- **Backend tests**: `/Users/linhnguyen21/workspace/real-estate-ai-marketing-agent-cms/backend/.venv/bin/python -m pytest -q backend/tests` → **189 passed**, 1 warning (Starlette TestClient cũ). 5 test mới cho landing bao phủ SSR/SEO preview vs production, config/asset/an toàn đường dẫn, tiện ích + analytics `site_key`, tách form/lưu trữ/validation/chế độ trung thực, vị trí deal + phân quyền summary + KPI real.
- **Frontend**: `npm run build` thành công (Vite, có chunk mới cho Báo cáo dịch vụ/Kho deal).
- **Smoke staging headless Chrome**:
  - Desktop 1440×900 và mobile 390×844 trên `/house-and-life?utm_source=smoke_test&utm_medium=qa&utm_campaign=landing_smoke`: không tràn ngang (`scrollWidth-clientWidth=0`), không còn token `{{`, title/h1/canonical/robots đúng, `noindex,nofollow` trên IP staging, 11 link sang `bdsnamdanang.vn` đều có UTM, 2 ảnh WebP tải thành công (kể cả lazy sau khi cuộn), menu mobile mở đủ 5 mục + 2 CTA, không lỗi console sau khi submit đúng.
  - Tiện ích vay thử trên trình duyệt (1 tỷ, 10%/năm, 12 tháng): hiển thị kết quả và bước tiếp theo, không bị chặn.
  - Form Life staging: gửi V-Arena với SĐT test → thông báo `Đã ghi nhận đăng ký quan tâm V-Arena (bản ghi test staging). Chưa gửi liên hệ thật.`, lưu 1 bản ghi `is_test=true`.
  - Form House staging: gửi nhu cầu với dữ liệu test → thông báo `Form test staging: nhu cầu House đã được ghi nhận để kiểm thử, chưa gửi tới CRM BĐS và không lưu thành lead trong CMS dùng chung.`; API summary xác nhận không có lead, event `house_lead_submit` được ghi smoke.
  - Sau smoke: summary staging báo `provenance {real: 0, smoke: 6}`, `registrations {total: 1, test: 1, real: 0, by_service: varena}`, `games_status: pending_prompt_file`, `deal_placement: houseandlife:trang-chinh` — đúng thiết kế tách dữ liệu staging khỏi KPI thật.
  - CMS `/admin/service-reports` (desktop + mobile): khối KPI landing hiển thị đúng, không tràn ngang, không lỗi console.
  - `/house-and-life/sitemap.xml` trên IP staging trả 404 (chưa index staging); `/house-and-life/game/not-a-game` trả 404; POST form House thiếu dữ liệu trả 400; asset CSS/JS trả 200.
- **Tài nguyên VPS lúc smoke**: load average ~0.21/0.10/0.02; RAM dùng ~1.09/1.97 GB (còn ~632 MB khả dụng); ổ đĩa `/` 15G/20G (còn 4.3G, 78%); service staging active, bộ nhớ tiến trình ~82 MB.

### 16.3 Báo cáo ba cột

| Thật đã nối (staging) | Mẫu/mock/nháp (không tính là thật) | Chưa nối / chờ quyền hoặc chờ duyệt |
| --- | --- | --- |
| Landing SSR + CSS/JS/ảnh WebP chạy trên staging IP với đúng thương hiệu, 2 cửa House/Life, hành trình 4 giai đoạn, link House có UTM; 3 tiện ích vay/sang tên/giá mỗi m² tính bằng công thức + giả định thật của CMS; đo lường `site_key=houseandlife` (page_view, house_click, utility_use, game_play/game_duration, affiliate_click, life_registration, house_lead_submit) có phân loại provenance và KPI hiển thị trong Báo cáo dịch vụ; form Life lưu bảng riêng có đánh dấu test/thật; form House chế độ test staging không lưu lead vào CMS chung; vị trí deal `houseandlife:trang-chinh` + API widget/summary; backup staging/code/env + migration bảng mới; 189 test pass, build pass, smoke desktop/mobile/CMS không tràn ngang. | 1 bản ghi đăng ký Life test staging (V-Arena, SĐT test) và 6 event smoke bị loại khỏi KPI thật; khối deal staging hiển thị trạng thái rỗng (chưa có deal thật); 3 bài vệ tinh nháp chờ duyệt; sàn game để trống chờ file prompt 12 game; banner cảnh báo bản staging/dùng thử. | Tên miền `houseandlife.vn` đã mua nhưng **chưa cấu hình DNS/TLS/nginx production, chưa deploy production, chưa đăng ký Search Console/sitemap production** — cần phê duyệt riêng; form House production trả 503 cho tới khi có `HOUSE_CRM_LEAD_WEBHOOK` trỏ CRM BĐS thật; deal đồ nhà ở thật chưa có vì thiếu credential Shopee Affiliate/ACCESSTRADE; V-Arena/IQ Kids/Nông Sản Xanh chưa mở, chưa nối URL thật; danh mục 12 game chưa triển khai do **thiếu file prompt sàn game** (chưa có file ở mọi nơi đã kiểm tra); subdomain `varena./iqkids./nongsan./game./cms.` chưa cấu hình; chưa đụng DB production BĐS, `bdsnamdanang.vn` production hay CinnamonGo. |

**Dừng tại đây chờ duyệt riêng** trước khi: cấu hình DNS/TLS/nginx/HTTPS cho `houseandlife.vn` (và `www`/`.com.vn` redirect nếu có), deploy production landing/CMS, đổi canonical/sitemap/robots production, đăng ký Search Console, cấp webhook CRM BĐS thật cho form House, cấp credential Shopee/ACCESSTRADE, nối URL thật cho các dịch vụ Life, hoặc mở sàn game khi đã có file prompt 12 game.

---

## 17. Chuyển staging CMS sang VPS 45.117.170.118 (2026-12-16)

Phạm vi: theo yêu cầu dùng VPS `45.117.170.118` (cùng VPS bdsnamdanang.vn), ngừng dùng `112.213.87.124`. Không sửa `bds-fastapi` :3102, CinnamonGo, các vhost nginx cũ hay DB production `real_estate_ai`; không commit/push.

### 17.1 DNS, backup, triển khai

- `houseandlife.vn` + `www.houseandlife.vn` đã có A record `45.117.170.118` (NS `ns1/ns2.dotvndns.vn`).
- Backup trước thay đổi (112 → local ngoài repo `F:\workspace\backups\ecosystem-cms-staging\move-45-20261216` và trên 45): `code.tgz` sha256 `3012be5a…4431`, `staging-db.dump` sha256 `42341537…8a0f`, `env.backup` (không in secrets); snapshot nginx 45 `nginx-config.tgz` sha256 `0a56facf…3391`.
- VPS 45: user `ecosystem-cms`; code tại `/var/www/ecosystem-cms` (copy từ 112, không gồm `.venv`); venv mới 39 package; PostgreSQL role `ecosystem_cms` + DB `ecosystem_cms_staging` restore từ dump (45 bảng); env `/etc/ecosystem-cms/ecosystem-cms.env` chmod 600 cập nhật `APP_URL/SITE_URL=https://houseandlife.vn`, `SITE_DOMAIN=houseandlife.vn`, `CORS_ORIGINS=https://houseandlife.vn,https://www.houseandlife.vn`, `TRUST_PROXY_HOPS=1`, `HOUSE_AND_LIFE_URL=https://houseandlife.vn/house-and-life`, `DATABASE_URL` trỏ role/DB mới; systemd `ecosystem-cms-staging` bind `127.0.0.1:3180` (`--proxy-headers --forwarded-allow-ips=127.0.0.1`).
- Nginx 45: vhost mới tách biệt `/etc/nginx/sites-available/houseandlife.vn` (đã enable) cho `houseandlife.vn www.houseandlife.vn` trên cổng 80 proxy `127.0.0.1:3180`, giữ `/.well-known/acme-challenge/` root `/var/www/html`, `location = /` trả 302 sang `/house-and-life`. Không sửa vhost cũ.
- VPS 112: đã `disable --now ecosystem-cms-staging`, cổng 3180 đóng; code/DB/backup cũ vẫn giữ nguyên.

### 17.2 Kiểm thử và khoảng trống

- Smoke public HTTP: `http://houseandlife.vn/house-and-life` 200, `www` 200, `/` 302 → `/house-and-life`, `/admin` 200, `/api/public/house-and-life/config` 200, `/house-and-life/sitemap.xml` 200, asset WebP 200, `/healthz`, `/api/health`, `/api/version`, `/api/public/site-products`, `/api/public/deal-widget?placement=houseandlife:trang-chinh`, `/api/public/satellite/articles` đều 200; log 0 lỗi; service ~82 MB RSS.
- Config landing trả `canonical=https://houseandlife.vn/house-and-life`, `robots=index,follow`, `is_preview=false`, `house_url=https://bdsnamdanang.vn`, 3 dịch vụ Life `Đang chuẩn bị`, game `Sắp mở`, deal rỗng.
- Dịch vụ cùng VPS không bị ảnh hưởng: `bds-fastapi` active (:3102 200), v-arena (:3050 200), CinnamonGo 3 container Up; public HTTPS `bdsnamdanang.vn`, `cinnamongo.com`, `v-arena.zukatek.com`, `khoailang.asia`, `bdsdanang.site` đều 200; RAM còn ~386 MB, đĩa `/` còn ~20 GB.
- **HTTPS đã bật sau xác nhận của chủ dự án (2026-12-16 17:43)**: Let's Encrypt cert tên `houseandlife.vn` (SAN `houseandlife.vn`, `www.houseandlife.vn`), hết hạn 2027-03-16, cấp qua webroot `/var/www/html` bằng account `d6200e12…` (ACME v2), tự động gia hạn qua `certbot.timer` (renewal config `/etc/letsencrypt/renewal/houseandlife.vn.conf`). Vhost 443 apex proxy `127.0.0.1:3180`, `location = /` 302 sang `/house-and-life`; `www` → apex 301; HTTP 80 → HTTPS 301 và giữ ACME. Đã kiểm tra `https://houseandlife.vn/house-and-life` 200, `https://www.houseandlife.vn/house-and-life` 301 → apex, `http://` 301 → `https://`, `/admin`, config, sitemap, health, asset đều 200; `bdsnamdanang.vn`, `cinnamongo.com` vẫn 200.
- Do landing chạy trên host thật `houseandlife.vn` (không còn IP preview): robots `index,follow`, sitemap 200, form House trả 503 nếu chưa có `HOUSE_CRM_LEAD_WEBHOOK`, đăng ký Life ghi nhận không gắn `is_test`. Cần quyết định riêng nếu muốn noindex/chế độ test trên domain này.
