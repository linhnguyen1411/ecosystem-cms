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
