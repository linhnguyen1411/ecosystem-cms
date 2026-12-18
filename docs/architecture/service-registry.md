# Service registry và đăng ký vệ tinh

## Danh sách chuẩn

Sáu service key duy nhất (nguồn: `backend/app/services/services_registry.py`):

| service_key | Tên | Loại | Trạng thái mặc định |
| --- | --- | --- | --- |
| `houseandlife` | House & Life | `brand` (thương hiệu mẹ) | active |
| `bds` | Bất động sản | `flagship` | active |
| `varena` | V-Arena | `satellite` | planned |
| `iqkids` | IQ Kids | `satellite` | planned |
| `nongsan` | Nông Sản Xanh | `satellite` | planned |
| `giaitri` | Giải trí | `satellite` | planned |

Chi tiết URL, data state, chủ sở hữu: [registries/services.md](../registries/services.md).

## Nguyên tắc nhận diện

- Service key là khóa ổn định dùng ở mọi nơi: registry dịch vụ, event, placement, config, schema DB.
- **Không alias, không nhận song song hai mã.** Mã cũ `farm` → `nongsan`, `game`/`entertainment` →
  `giaitri` đã được đổi thẳng trong code, config, seed, test, placement, schema/module và dữ liệu
  CMS (migration `0002_hlcp_service_keys`).
- `farm` chỉ còn là tên schema/module kỹ thuật cũ nếu có trong lịch sử; hiện module là `nongsan`.
- `game` chỉ là subdomain `game.houseandlife.vn` của dịch vụ `giaitri`; không tạo dịch vụ/module
  riêng tên `game`.
- `CinnamonGo` không thuộc CMS chung, không đăng ký ở đây.

## Dữ liệu đăng ký trong CMS

- Bảng `core.site_products`: mỗi dịch vụ một dòng với `key`, `name`, `kind`, `status`, `domain`,
  config JSON (`path`, `features`, `public_url`, `admin_url`, `admin_enabled`, `hotline`, `notes`).
- Registry tĩnh `DEFAULT_SERVICES` trong `services_registry.py` là giá trị khởi tạo/seed.
- Module dự kiến (`backend/app/modules/<key>`): `core`, `bds`, `analytics`, `varena`, `iqkids`,
  `nongsan`, `giaitri` — schema riêng tương ứng (trừ `core`, `bds`, `analytics` đã dùng).

## Quy trình thêm hoặc đổi dịch vụ

1. Đề xuất và được duyệt (vì thay đổi service key là thay đổi phá vỡ tương thích dữ liệu).
2. Cập nhật `SERVICE_KEYS`, `DEFAULT_SERVICES`, module, seed, migration dữ liệu cũ nếu có.
3. Cập nhật [registries/services.md](../registries/services.md), schema JSON (enum `service_key`),
   placement catalog, event catalog nếu dịch vụ dùng event mới.
4. Thêm/cập nhật contract test và migration test.
5. Không giữ mã cũ song song; nếu buộc phải chuyển tiếp thì chỉ trong migration một lần, không nhận
   mã cũ ở API.

## Trạng thái kết nối

Trạng thái `active`/`planned` trong registry chỉ nói dịch vụ đang mở hay chưa. Mức tuân thủ giao
tiếp `hlcp/1` được theo dõi riêng bằng ma trận trong
[registries/services.md](../registries/services.md) và
[current-state-audit.md](../implementation/current-state-audit.md) — hiện chưa dịch vụ nào đạt đầy
đủ.
