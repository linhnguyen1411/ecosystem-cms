# Affiliate placements

Placement cho phép CMS quyết định giỏ deal, sản phẩm, thứ tự, lịch bật/tắt; vệ tinh chỉ hiển thị
theo `placement_code` và **không hard-code deal**. Schema:
[schemas/affiliate-placement.schema.json](schemas/affiliate-placement.schema.json). OpenAPI:
`getAffiliatePlacement`.

## Mã placement

- Định dạng ổn định: `<service_key>:<placement_name>`, lowercase, `placement_name` gồm `a-z0-9-`,
  dài 2–40 ký tự.
- Phải có trong [placement-catalog.md](../../registries/placement-catalog.md) và khai báo trong
  manifest của dịch vụ.
- Không tự đặt mã mới tại vệ tinh; không dùng tiền tố dịch vụ khác.

Mã canonical theo mẫu của CMS (`deal_vault.PLACEMENT_TEMPLATES`):

| `placement_name` | Ý nghĩa | Vị trí |
| --- | --- | --- |
| `trang-chinh` | Trang chính | Đầu trang chủ/danh mục |
| `trong-bai` | Trong bài viết | Giữa nội dung |
| `cuoi-bai` | Cuối bài viết | Sau nội dung |
| `ket-qua-cong-cu` | Kết quả công cụ | Sau kết quả tính toán/công cụ |
| `sidebar` | Sidebar | Cột bên |
| `sticky-mobile` | Thanh dính mobile | Cuối màn hình mobile |

`houseandlife` chỉ dùng `houseandlife:trang-chinh`.

## Endpoint chuẩn

`GET /api/v1/affiliate/placements/{placement_code}` (query `page` tùy chọn).

Xác thực: public site key (`X-HLCP-Public-Key` + allowlist `Origin`) cho browser/embed, hoặc service
key + HMAC cho server vệ tinh. Service key trong request phải khớp tiền tố của `placement_code`
(lệch trả `404`/`403`).

Response - [affiliate-placement.schema.json](schemas/affiliate-placement.schema.json):

```json
{
  "protocol": "hlcp/1",
  "placement_code": "varena:trang-chinh",
  "service_key": "varena",
  "cart_id": null,
  "data_state": "empty",
  "items": [],
  "disclosure": "Một số liên kết là liên kết tiếp thị; chúng tôi có thể nhận hoa hồng.",
  "updated_at": "2026-12-17T13:54:00Z"
}
```

- `data_state`: `real` (deal thật từ kho CMS), `demo` (deal demo, không hiển thị như deal thật trên
  production), `empty` (không có giỏ/bị tắt).
- `items[].click_url`: đường dẫn qua CMS `/go/deal/{deal_id}?placement=<placement_code>` (có thể
  kèm `cart`, `page`). **Không trả link nhà bán trực tiếp** cho client.
- Mỗi item có `product_id`, `name`, `shop_name`, `price_vnd`, `original_price_vnd`, `image_url`,
  `click_url`, `in_stock`, `expires_at`.

## Component/embed dùng chung

- Component nhận `placementCode`, gọi CMS lấy giỏ đang hoạt động, cache ngắn (60 giây, có ETag hoặc
  `updated_at`), timeout 2 giây.
- Trạng thái rỗng/tắt/CMS offline: ẩn component, giữ khoảng trống dự phòng (`min-height` theo từng
  placement, xem placement catalog) để trang không nhảy layout. Không hiển thị khối lỗi.
- Không hard-code deal, URL nhà bán, giá hoặc mã giảm giá trong code vệ tinh.
- Chỉ hiển thị `disclosure` lấy từ CMS (hoặc chuỗi mặc định đã duyệt nếu CMS lỗi).

## Click tracking và chuyển hướng

1. Người dùng bấm item → trình duyệt mở `GET /go/deal/{deal_id}?placement=<placement_code>` trên CMS.
2. CMS kiểm tra deal còn hiệu lực, còn hàng, link nhà bán hợp lệ; nếu không ẩn/trả `404`.
3. CMS ghi event `affiliate_click` (`event_source=server`, `service_key` theo placement, `object`
   `{type: deal, id: deal_id}`, metadata `placement_code`, `cart_id`, `product_id`) với
   `occurred_at = received_at`.
4. CMS trả `302` sang link nhà bán, gắn tham số nguồn (`ec_service`, `ec_placement`, `ec_cart`,
   `ec_deal`, `ec_product`, `ec_page`).
5. Hoa hồng lấy từ nhà cung cấp (Shopee/AccessTrade hoặc báo cáo đối tác); CMS không bịa hoa hồng.

Ghi nhận `affiliate_impression`: khi item thực sự hiển thị trong viewport (tối thiểu 50% trong 1
giây), gửi một lần theo `(placement_code, product_id, session_id)`; không gửi khi component ẩn/rỗng.

## Đo lường

Event `affiliate_impression` và `affiliate_click` có thể phân tích theo: service, page, placement,
basket (`cart_id`), product, campaign. Nguồn số chuẩn cho click affiliate là CMS; analytics riêng
của vệ tinh chỉ để đối chiếu.

## Deal hết hạn/hết hàng/link hỏng

CMS tự ẩn deal khỏi placement khi hết hạn sử dụng, hết hàng hoặc link nhà bán hỏng (kiểm tra định
kỳ và khi trả placement). Deal demo (`demo=true`) không được trả trong `data_state=real` trên
production.

## Legacy adapter (chạy song song, chưa gỡ)

- `GET /api/public/affiliate/placements/{placement_code}?service_key=...` — format cũ bọc
  `{"status":"success","data":{...}}`, trường camelCase (`serviceKey`, `placementCode`, `cartId`,
  `dataState`, `items[].productId`, `clickUrl`...). Vẫn phục vụ V-Arena đang chạy.
- Alias legacy đang được map: `varena:home` → `varena:trang-chinh`, `varena:tool-result` →
  `varena:ket-qua-cong-cu`, `iqkids:parent-article-end` → `iqkids:cuoi-bai`, `iqkids:result` →
  `iqkids:ket-qua-cong-cu`. Alias chỉ tồn tại cho client cũ; client mới phải dùng mã canonical.
  Không thêm alias mới.
- `GET /api/public/deal-widget?placement=...` và `/widgets/deal-widget.js` là embed cũ; giữ hoạt
  động cho tới khi có embed hlcp/1 thay thế.
- Chỉ gỡ legacy/alias khi log chứng minh không còn client gọi và số liệu đối chiếu khớp.

## Hiện trạng (2026-12-18, sau deploy giai đoạn 1–2)

- CMS đã có code + test `GET /api/v1/affiliate/placements/{placement_code}` và deploy production:
  xác thực public site key + allowlist `Origin` hoặc service key + HMAC, credential phải khớp
  `service_key` của placement (lệch trả `403`), trả payload trực tiếp theo schema; mã canonical
  (alias cũ trả `404`); alias cũ chỉ còn ở endpoint legacy `/api/public/...`. Đã gọi thử production
  `varena:trang-chinh` với `hlcp_varena_public` + `Origin: https://v-arena.houseandlife.vn`: `200`,
  `data_state: empty`, `items: []`, `cart_id: null` (đúng vì `affiliate_placements=false`).
- V-Arena đã deploy backend/frontend đọc config/placement canonical và fallback legacy khi
  canonical trả `404/405`; production vẫn tắt `affiliate_placements=false` (xác nhận qua
  `GET /api/v1/config/varena`, tất cả placement `enabled: false`). BĐS khai
  `affiliate_placements: []` trong manifest. Endpoint/widget legacy giữ nguyên.
