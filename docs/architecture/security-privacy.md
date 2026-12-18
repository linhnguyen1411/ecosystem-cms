# Bảo mật và quyền riêng tư

## Secret và khóa

- Mỗi dịch vụ có secret riêng để ký HMAC service-to-service (tên biến môi trường đề xuất:
  `HLCP_<SERVICE>_HMAC_SECRET`, ví dụ `HLCP_VARENA_HMAC_SECRET`). Secret lưu ở biến môi trường/secret
  manager phía server, không commit, không in log, không đưa vào docs/tài liệu, không gửi xuống
  frontend.
- Public site key (`X-HLCP-Public-Key`) **không phải bí mật**: xuất hiện trong bundle browser. Nó chỉ
  định danh nguồn; bảo vệ thật nằm ở allowlist `Origin`, kiểm tra schema, rate limit, chống bot và
  việc event quan trọng bắt buộc gửi từ server bằng HMAC.
- Xoay vòng secret: hỗ trợ 2 khóa cùng lúc trong thời gian chuyển (header chọn version chữ ký
  `v1`/`v2`), đổi khóa theo quy trình có ghi nhật ký, không ghi giá trị khóa.
- Secret/config production của CMS nằm ở `/etc/ecosystem-cms/ecosystem-cms.env` (quyền `root:root 600`);
  không được in nội dung ra log/tài liệu. Biến môi trường BĐS nằm ở `/var/www/bds-refactor/.env`.

## Xác thực theo luồng

| Luồng | Cơ chế | Ghi chú |
| --- | --- | --- |
| Browser → CMS ingestion/placement/config | `X-HLCP-Public-Key` + allowlist `Origin` + rate limit | Site key gắn service_key; event `service_key` phải khớp |
| Server vệ tinh → CMS ingestion/config/placement | `X-HLCP-Service-Key`, `X-HLCP-Timestamp`, `X-HLCP-Nonce`, `X-HLCP-Signature` (HMAC-SHA256) | Timestamp lệch > 300 giây hoặc nonce đã dùng bị từ chối |
| CMS → vệ tinh summary | `X-HLCP-Service-Key: houseandlife` + `X-HLCP-Timestamp`, `X-HLCP-Nonce`, `X-HLCP-Signature` (HMAC-SHA256 bằng `HLCP_<SERVICE>_HMAC_SECRET` của vệ tinh) | Chỉ đọc đúng service key đã đăng ký; timeout 5 giây; nonce dùng một lần; secret chia sẻ giữa CMS và vệ tinh qua biến môi trường, không truyền xuống frontend |
| Vệ tinh tự xác thực người dùng nội bộ | JWT/session của vệ tinh | Không truyền token người dùng sang CMS; BĐS không dùng token owner cho CMS |

Chuỗi ký HMAC:

```
message = "{timestamp}.{method}.{path}.{sha256(body)}"
X-HLCP-Signature = "v1=" + hex(HMAC_SHA256(secret, message))
```

`path` là path API đầy đủ không gồm query (ví dụ `/api/v1/analytics/events/batch`); body rỗng dùng
`sha256("")`. Server so sánh bằng thời gian hằng (`hmac.compare_digest`).

Quy ước caller khi CMS đọc summary: header `X-HLCP-Service-Key` là `houseandlife`, ký bằng secret
của vệ tinh (`HLCP_VARENA_HMAC_SECRET` cho V-Arena, `HLCP_BDS_HMAC_SECRET` cho BĐS) — cùng giá trị
được cấu hình ở CMS và phía vệ tinh; vệ tinh chỉ chấp nhận đúng service key caller đã cấu hình,
kiểm tra timestamp lệch tối đa 300 giây và nonce chưa dùng (TTL 600 giây). Giá trị secret không
ghi trong docs/code/test/log.

## Chống spam, bot và rate limit

- Allowlist `Origin` theo từng site key; kiểm tra `Origin`/`Referer` phù hợp, không dựa vào public
  key.
- Rate limit theo IP **đúng IP sau proxy**: cấu hình số hop proxy tin cậy (`trust_proxy_hops`) và chỉ
  tin `X-Forwarded-For` từ hop đó. Không lấy mù quáng phần tử đầu tiên của `X-Forwarded-For`.
- Rate limit theo site key và service key; thêm kiểm tra mẫu hình bất thường (quá nhiều event cùng
  loại, thiếu `session_id`/`anonymous_id`, payload lặp) để chặn/đánh dấu.
- Giới hạn payload: 8 KB/event, 50 event/batch, 256 KB/batch.
- Kiểm tra schema nghiêm (`additionalProperties: false`), từ chối trường lạ.
- Event quan trọng phải gửi từ server bằng HMAC; browser gửi `event_source=server` bị trả `403`.

## Quyền riêng tư

- `anonymous_id`/`session_id` chỉ dùng khi có consent/cookie policy của trang; không dùng để xác
  định danh tính cá nhân.
- Không gửi dữ liệu cá nhân vào analytics (danh sách cấm ở
  [data-boundaries.md](data-boundaries.md)).
- Dữ liệu trẻ em: IQ Kids không gửi bất kỳ dữ liệu trẻ em nào cho CMS/analytics/quảng cáo cá nhân
  hóa; chỉ tổng hợp và sự kiện phụ huynh cần thiết.
- Log: không ghi payload chứa PII, không ghi header chứa chữ ký/secret; dùng `request_id`.
- Lưu trữ: event thô tối thiểu 13 tháng, tổng hợp 25 tháng; IP chỉ lưu dạng băm (`ip_hash`).
- Quyền truy cập dữ liệu CMS theo role/scope hiện có; báo cáo chi tiết chỉ cho vai trò được duyệt.

## Kiểm tra trước khi commit (docs/code)

- Không có secret/token/mật khẩu thật, không có số điện thoại/email/CCCD thật trong docs, ví dụ hay
  test.
- Ví dụ dùng dữ liệu giả rõ ràng (`example`, `anon-...`, UUID mẫu).
- Contract test tự động quét mẫu nguy hiểm trong `docs/` (xem
  [contract-testing.md](../implementation/contract-testing.md)).
