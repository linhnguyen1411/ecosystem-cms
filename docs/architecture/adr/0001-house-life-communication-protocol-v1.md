# ADR 0001 — House & Life Communication Protocol v1 (`hlcp/1`)

- Ngày: 2026-12-17
- Trạng thái: Đề xuất — chờ duyệt
- Phạm vi: CMS chung House & Life và 6 dịch vụ (`houseandlife`, `bds`, `varena`, `iqkids`, `nongsan`,
  `giaitri`)

## Bối cảnh

Các trang vệ tinh được xây dựng ở thời điểm khác nhau, mỗi nơi tự tích hợp CMS hoặc tự làm analytics:

- V-Arena gọi các endpoint legacy của CMS (`/api/public/satellites/varena/config`,
  `/api/public/affiliate/placements/...`) với format riêng (camelCase, bọc `data`), có
  `/api/v1/health` và `/api/v1/config` riêng.
- BĐS ghi analytics vào database riêng (`real_estate_ai`) với bộ event riêng (`property_view`,
  `menu_click`, `popup_shown`...); CMS production không có event BĐS; CMS có adapter đọc-ghiện
  `bds_source.py` (chưa bật) để đối chiếu.
- Landing House & Life ghi lead/đăng ký nhận tin vào CMS và phát một số event legacy không có
  `event_id`.
- IQ Kids, Nông Sản Xanh, Giải trí chưa live, chưa nối chuẩn.
- Đã thống nhất đổi service key thẳng `farm` → `nongsan`, `game`/`entertainment` → `giaitri`, không
  alias.

Hệ quả: cùng một câu hỏi "bao nhiêu lượt xem/đăng ký/click" có nhiều câu trả lời khác nhau; không
thể thêm vệ tinh mới mà không sửa lõi CMS hoặc chép code tích hợp; không phân biệt được dữ liệu thật
với demo/smoke/staging một cách thống nhất.

## Quyết định

1. Khóa một giao thức chung `hlcp/1` trong repo CMS (`docs/contracts/hlcp-v1/`) làm nguồn sự thật
   duy nhất; JSON Schema và OpenAPI là nguồn máy kiểm tra, Markdown chỉ giải thích.
2. Sáu service key duy nhất: `houseandlife`, `bds`, `varena`, `iqkids`, `nongsan`, `giaitri`.
3. Mỗi vệ tinh công bố manifest (`/.well-known/house-life-service.json`), health (`/api/health`),
   summary (`/api/cms/summary`) theo schema chung.
4. Mọi analytics dùng một envelope duy nhất; `event_id` UUID v4 bắt buộc cho event mới, là khóa
   chống trùng; CMS lưu `received_at` làm mốc chính, `occurred_at` để phân tích, cờ lệch > 5 phút.
5. Ingestion chuẩn `POST /api/v1/analytics/events` và `/batch`: browser dùng public site key +
   allowlist origin + rate limit; server vệ tinh dùng service key + HMAC + timestamp + nonce.
6. Placement affiliate dạng `<service_key>:<placement_name>` do CMS quyết định giỏ; click luôn qua
   CMS (`/go/deal/{deal_id}?placement=...`); vệ tinh không hard-code deal; chạy được khi CMS offline.
7. Nguồn số chuẩn: view/click/CTA/affiliate click từ CMS events; đăng ký/CLB/trận/đơn từ summary vệ
   tinh; hoa hồng từ nhà cung cấp; analytics riêng của vệ tinh chỉ đối chiếu.
8. Endpoint legacy giữ làm adapter chạy song song trên cùng service layer; không tắt đột ngột; gỡ
   khi log xác nhận không còn client và số liệu khớp.
9. BĐS nối API-first bằng adapter, không rebuild trang đang chạy, không đọc thẳng DB BĐS làm kiến
   trúc chính, không dùng token owner.
10. Giai đoạn 1 chỉ khóa các phần trên; hoãn rollup phức tạp, SSE/WebSocket, iframe game chi tiết,
    metric của vệ tinh chưa ra mắt.

## Hệ quả

- Tích cực: thêm vệ tinh mới không sửa lõi CMS; số liệu có một định nghĩa; truy vết được event;
  có thể đối chiếu và ngừng legacy có bằng chứng.
- Tiêu cực/chi phí: phải triển khai lớp ingestion chuẩn, sửa SDK/adapter từng vệ tinh, cập nhật
  schema DB (thêm `event_id`, `received_at`...), làm manifest/health/summary cho vệ tinh, viết
  contract test.
- Rủi ro: trùng lặp số liệu trong giai đoạn chuyển (legacy + chuẩn) — giảm bằng cách tách nguồn,
  không cộng trùng, đối chiếu trước khi gỡ legacy; lệch giờ — giảm bằng `received_at` + cờ lệch;
  event giả mạo từ browser — giảm bằng allowlist, rate limit, HMAC cho event quan trọng.

## Phương án đã cân nhắc và loại

- **Giữ tích hợp riêng từng vệ tinh**: loại vì không đồng nhất số liệu và không mở rộng được.
- **CMS đọc thẳng DB từng vệ tinh**: loại vì vi phạm ranh giới dữ liệu, phụ thuộc schema nội bộ,
  rủi ro bảo mật; chỉ giữ adapter đọc-ghiện tạm cho BĐS để đối chiếu, không phải kiến trúc chính.
- **Dùng hạ tầng streaming/microservice (Kafka, Redis...)**: loại ở giai đoạn này vì chưa có số liệu
  chứng minh nhu cầu; ưu tiên JSON API đơn giản trên một VPS.
- **Bắt buộc dữ liệu cũ có `event_id`**: loại vì sẽ phải bịa lịch sử; để trống và không tính chống
  trùng cho dữ liệu cũ.
