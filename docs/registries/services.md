# Registry dịch vụ

Sáu service key duy nhất, không alias, không nhận song song mã cũ (`farm`, `game`, `entertainment`).
Mọi bảng, schema, manifest, placement, event đều dùng đúng các mã này.

## Bảng dịch vụ

| service_key | Tên | Public URL | Admin URL | Manifest URL | Health URL | Summary URL | Trạng thái | data_state (2026-12-18) | Chủ sở hữu kỹ thuật |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `houseandlife` | House & Life | https://houseandlife.vn (landing `/house-and-life`) | https://houseandlife.vn/admin | https://houseandlife.vn/.well-known/house-life-service.json *(chưa công bố)* | https://houseandlife.vn/api/health *(format legacy, chưa theo schema hlcp/1)* | https://houseandlife.vn/api/cms/summary *(chưa có; hiện có endpoint nội bộ `/api/house-and-life/summary`)* | active | partial | Chủ sở hữu House & Life (vận hành CMS trên VPS chung) |
| `bds` | Bất động sản | https://bdsnamdanang.vn | Chưa xác minh trong repo CMS (admin nằm phía BĐS) | https://bdsnamdanang.vn/.well-known/house-life-service.json *(live 2026-12-18, `data_state: partial`)* | https://bdsnamdanang.vn/api/health *(live 2026-12-18, schema hlcp/1)* | https://bdsnamdanang.vn/api/cms/summary *(live 2026-12-18, HMAC service-to-service)* | active | partial | Chủ sở hữu BĐS (repo `bds-fastapi`, không rebuild) |
| `varena` | V-Arena | https://v-arena.houseandlife.vn | https://v-arena.houseandlife.vn/super-admin | https://v-arena.houseandlife.vn/.well-known/house-life-service.json *(live 2026-12-18, file tĩnh trong dist)* | https://v-arena.houseandlife.vn/api/health *(live 2026-12-18, schema hlcp/1; giữ `/api/v1/health` legacy)* | https://v-arena.houseandlife.vn/api/cms/summary *(live 2026-12-18, HMAC service-to-service)* | active | partial | Chủ sở hữu V-Arena |
| `iqkids` | IQ Kids | https://iqkids.houseandlife.vn | https://iqkids.houseandlife.vn/admin | https://iqkids.houseandlife.vn/.well-known/house-life-service.json *(live 2026-12-18, định dạng riêng `contractVersion: 2026-12-satellite-v1`, chưa theo schema hlcp/1)* | https://iqkids.houseandlife.vn/api/health *(live 2026-12-18, trả `status: online`, chưa theo schema hlcp/1)* | https://iqkids.houseandlife.vn/api/cms/summary *(live 2026-12-18, yêu cầu HMAC; chưa xác minh payload theo schema hlcp/1)* | active | real *(manifest khai; chưa có số liệu đối chiếu)* | Chủ sở hữu IQ Kids |
| `nongsan` | Nông Sản Xanh | https://nongsan.houseandlife.vn *(dự kiến, chưa live)* | — | — *(chưa có)* | — *(chưa có)* | — *(chưa có)* | planned | not_connected | Chưa bàn giao |
| `giaitri` | Giải trí | https://game.houseandlife.vn *(subdomain dự kiến, chưa live; service key là `giaitri`)* | — | — *(chưa có)* | — *(chưa có)* | — *(chưa có)* | planned | not_connected | Chưa bàn giao |

Ghi chú:

- `farm` chỉ là tên schema/module kỹ thuật cũ, đã đổi thành `nongsan`; `game` chỉ là subdomain
  `game.houseandlife.vn` của `giaitri`. Không tạo hai dịch vụ/module cho cùng một sản phẩm.
- `bdsdanang.site` là host cũ của BĐS, không phải dịch vụ hay kênh riêng.
- URL ghi "dự kiến" không được quảng bá là link live, không đưa vào sitemap/nav cho tới khi dịch vụ
  thật sự mở.
- `CinnamonGo` không thuộc CMS chung, không nằm trong registry này.

## Quy ước cột

- **Trạng thái** trong registry: `active` (đang phục vụ người dùng thật), `planned` (chưa mở).
  Đây là trạng thái vận hành, khác `service_status` trong config (`active`/`paused`/`disabled`).
- **data_state** theo enum manifest: `real`, `partial`, `demo`, `not_connected`. Chỉ khai `real` khi
  toàn bộ dữ liệu và luồng đều thật, không còn demo/mock/legacy chưa đối chiếu.
- **Chủ sở hữu kỹ thuật**: người/team chịu trách nhiệm code, secret, health và manifest của dịch vụ.

## Ma trận tuân thủ hlcp/1 (tóm tắt — chi tiết ở kiểm toán)

Ghi chú (2026-12-18): CMS đã deploy giai đoạn 1–2 production (migration `0003_hlcp_ingestion` đã
chạy, endpoint chuẩn ingestion/config/placement + client summary hoạt động); V-Arena và BĐS đã
công bố manifest, `/api/health`, `/api/cms/summary` live và gọi được bằng HMAC. IQ Kids đã live
ngày 2026-12-18 với trang chính, `/admin`, manifest (`status: live`, `data_state: real`,
`contractVersion: 2026-12-satellite-v1`) và `/api/health` phản hồi thật; manifest/health chưa theo
schema `hlcp/1`. Ma trận dưới phản ánh trạng thái **production thực tế**: chưa vệ tinh nào đạt chuẩn
onboarding đầy đủ, chưa có số liệu đối chiếu thực tế và chưa quan sát event chuẩn mới nào từ traffic
production tại thời điểm kiểm tra.

| Dịch vụ | Trạng thái tuân thủ | Điểm lệch chính |
| --- | --- | --- |
| V-Arena | Đã deploy `hlcp/1` một phần (2026-12-18) | Đã live: manifest (`data_state: partial`), `/api/health` schema hlcp/1, `/api/cms/summary` HMAC, SDK browser (`hlcp_varena_public` trong bundle), HMAC event server (`signup`, `club_create`, `match_record`, `tournament_create`), config/placement canonical có fallback legacy; `/api/v1/health`, `/api/v1/config` legacy vẫn hoạt động. Còn thiếu/khác: manifest khai `partial` (summary trả `null` visits/page_views/active_users), placement production tắt (`affiliate_placements=false`), chưa quan sát event chuẩn mới từ traffic thật, chưa có số liệu đối chiếu; chưa đạt chuẩn onboarding đầy đủ |
| BĐS | Đã deploy `hlcp/1` một phần (adapter API-first, 2026-12-18) | Đã live: manifest (`data_state: partial`), `/api/health` schema hlcp/1, `/api/cms/summary` HMAC (đọc bảng analytics riêng của BĐS), adapter relay server-side từ endpoint legacy sang ingestion chuẩn (map `property_view`→`listing_view`, …), HMAC cho `lead_submit`. Còn thiếu/khác: browser BĐS chưa nhúng SDK chuẩn trực tiếp (adapter là cầu nối); lúc kiểm tra CMS chưa nhận event chuẩn nào từ BĐS (tổng event CMS vẫn 103 legacy); placement rỗng; chưa có số liệu đối chiếu; khai `partial` |
| House & Life | Kết nối một phần | Landing gửi lead/đăng ký vào CMS và có một số event CMS cùng nguồn, nhưng chưa theo envelope hlcp/1; chưa có manifest/health/summary chuẩn; game trong landing là nội dung tĩnh |
| IQ Kids | Chưa đạt chuẩn hlcp/1 đầy đủ | Đã live 2026-12-18: trang chính, `/admin`, manifest (`status: live`, `data_state: real`, `contractVersion: 2026-12-satellite-v1`) và `/api/health` (`status: online`, `cms: connected`) phản hồi thật; `/api/cms/summary` yêu cầu HMAC (401 nếu thiếu). Còn thiếu/khác: manifest/health chưa theo schema `hlcp/1`, chưa có số liệu đối chiếu CMS ↔ IQ Kids, chưa xác nhận đủ checklist onboarding |
| Nông Sản Xanh | Chưa kết nối chuẩn | Chưa live, chưa có endpoint nào; mới có đăng ký nhận tin trên landing House & Life |
| Giải trí | Chưa kết nối chuẩn | Chưa live; game chơi thử nằm trong landing House & Life, không phải dịch vụ riêng đã nối CMS |

## Thêm vệ tinh mới

1. Chỉ dùng một trong 6 service key; không tạo mã mới ngoài registry khi chưa được duyệt.
2. Thực hiện [satellite-onboarding-checklist.md](../implementation/satellite-onboarding-checklist.md).
3. Cập nhật bảng trên trong cùng thay đổi với code/contract test.
