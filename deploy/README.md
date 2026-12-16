# Artefact triển khai / redirect / rollback (chuẩn bị local — CHƯA áp dụng)

Các file trong thư mục này là **template/artefact đã chuẩn bị ở local**, chưa được đưa lên VPS,
chưa sửa nginx/DNS, chưa deploy production và chưa đổi tên miền. Mọi bước ghi trên VPS đều cần
người dùng duyệt riêng theo từng cổng.

## Danh mục

| File | Mục đích |
| --- | --- |
| `env/ecosystem-cms.env.example` | Mẫu biến môi trường production (domain/brand/hotline/DB/secret đều là placeholder). |
| `systemd/ecosystem-cms.service.template` | Mẫu unit systemd chạy uvicorn nội bộ sau nginx. |
| `nginx/ecosystem-cms.conf.template` | Mẫu virtual host tên miền mới, proxy API + SSR + static `dist/` sang FastAPI. |
| `nginx/old-domain-redirect.conf.template` | Mẫu redirect 301 tên miền cũ → mới, giữ nguyên path + query (cần duyệt riêng). |
| `redirects/path-redirects.json` | Bản đồ 301 path do FastAPI xử lý, xuất từ `backend/app/routers/seo.py`. |
| `scripts/rollback_nginx.sh.template` | Mẫu rollback nhanh nginx về file backup upstream cũ; từ chối chạy nếu còn placeholder. |

Xuất lại redirect map khi danh sách redirect trong code thay đổi:

```bash
cd backend
ENV=test DATABASE_URL=sqlite:// python -m scripts.export_redirect_map \
  --out ../deploy/redirects/path-redirects.json
```

Test `backend/tests/test_local_full_artifacts.py` kiểm tra file JSON khớp code và mọi redirect
path trả 301 đúng đích, không tự vòng/không chuỗi.

## Thứ tự triển khai khi được duyệt (chưa chạy)

1. **Chốt phạm vi + backup**: ghi commit hash, `pg_dump -Fc` ra ngoài VPS qua
   `backend/scripts/backup_db.sh`, thử `restore_db.sh` lên DB tạm, lưu bản cấu hình nginx hiện tại.
2. **Build + đóng gói local**: `npm run build`; copy `dist/`, `backend/`, `deploy/` theo cách đã duyệt.
3. **Cấu hình**: tạo `/etc/ecosystem-cms/ecosystem-cms.env` từ `env/ecosystem-cms.env.example`
   (chmod 600, thay placeholder bằng domain/brand/hotline/secret thật; không commit).
4. **Migration + kiểm tra dữ liệu**: chỉ chạy migration/import khi được duyệt; đối chiếu bằng
   `reconcile_bds_source.py` (masked) và xác nhận `ok: true`, `blockers: []`.
5. **Service nội bộ**: cài unit từ `systemd/ecosystem-cms.service.template`, start uvicorn nội bộ,
   kiểm tra `/healthz`, `/readyz`, SSR, đăng nhập trên cổng nội bộ (chưa đổi nginx).
6. **Cutover nginx (cần duyệt riêng)**: backup site hiện tại → thay bằng template đã điền →
   `nginx -t && systemctl reload nginx`. Nếu đổi tên miền, thêm `old-domain-redirect.conf.template`
   sau khi DNS/TLS tên miền cũ + mới đã sẵn sàng.
7. **Smoke sau cutover**: trang chủ, danh sách/chi tiết tin, bài viết, tiện ích, liên hệ, lead form,
   lead magnet, đăng nhập admin, sitemap/robots/canonical, redirect 301 cũ, mobile, log 5xx.
8. **Rollback (< 5 phút)**: chạy `scripts/rollback_nginx.sh.template` đã điền biến để trả site về
   upstream Node cũ + `nginx -t && reload`; giữ nguyên schema mới, không drop dữ liệu. Nếu có ghi
   nghiệp vụ mới trong lúc cutover, liệt kê diff để chủ dữ liệu quyết định, không tự xóa.

## Lưu ý tên miền / redirect

- Không hard-code tên miền thật trong code/template: mọi chỗ dùng `<NEW_DOMAIN>`, `<OLD_DOMAIN>`,
  `SITE_URL`, `SITE_DOMAIN`, `APP_URL`, `CORS_ORIGINS`.
- `path-redirects.json` chỉ chứa path do ứng dụng xử lý (`/bds-da-nang` → `/bat-dong-san`, ...).
  Redirect slug tin cũ → slug mới do DB/`slug_history` và `ALL_REDIRECTS` đảm nhiệm.
- Redirect tên miền cũ → mới là bước riêng, cần duyệt riêng; không bật đồng thời với cutover
  nginx lần đầu nếu chưa có xác nhận.
- Không có bước nào trong thư mục này tự động chạy hoặc tự ghi ra ngoài local.

## Trạng thái thực tế 2026-12-16 (staging bằng IP, chưa cutover production)

- Tên miền BĐS đang chạy thật là **bdsnamdanang.vn**; `bdsdanang.site` đã 301 per-URL. Đợt này **không** đổi DNS/TLS/nginx/canonical/sitemap/robots/redirect production và **không** chuyển sang `nhadatnamdanang.vn`.
- CMS staging đang chạy trên VPS `112.213.87.124` bằng IP `http://112.213.87.124:3180` (systemd `ecosystem-cms-staging`), tách khỏi BĐS production; không có vhost nginx production nào bị sửa.
- Các template trong thư mục này vẫn dùng placeholder, không hard-code tên miền/secret; khi được duyệt cutover mới điền giá trị thật từ env/DB.
- Backup/rollback staging và báo cáo 3 cột chi tiết ở `docs/refactor/PYTHON-REACT-MVP.md` mục 14.
