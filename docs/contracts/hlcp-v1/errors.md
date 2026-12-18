# Error envelope và mã lỗi

Mọi endpoint hlcp/1 trả lỗi bằng **một envelope duy nhất**:
[schemas/error.schema.json](schemas/error.schema.json).

```json
{
  "error": {
    "code": "invalid_event",
    "message": "event_name is not registered",
    "request_id": "3b0f7d0e-2f6c-4a57-9a2b-71f3c3f1a001",
    "details": [
      { "field": "event_name", "value": "unknown_event" }
    ]
  }
}
```

- `code`: snake_case, lấy từ bảng dưới.
- `message`: tiếng Anh ngắn gọn cho developer, không chứa secret/PII.
- `request_id`: UUID/chuỗi 8–128 ký tự, trả kèm header `X-Request-Id` để đối chiếu log.
- `details`: mảng tùy chọn (tối đa 50 phần tử) mô tả từng lỗi field.

## Mã lỗi và HTTP status

| `code` | HTTP | Khi nào |
| --- | --- | --- |
| `invalid_request` | 400 | JSON sai cú pháp, thiếu trường cấp cao/thiếu `protocol` |
| `invalid_event` | 422 | Event vi phạm schema (sai kiểu, trường lạ, metadata quá giới hạn) |
| `unregistered_event` | 422 | `event_name` không có trong event catalog hoặc chưa khai trong manifest |
| `invalid_service_key` | 400/422 | `service_key` không thuộc 6 mã |
| `unauthorized` | 401 | Thiếu/sai public key, sai chữ ký, timestamp lệch quá 300s, nonce đã dùng |
| `forbidden` | 403 | Service key không khớp tài nguyên/event; browser cố gửi event server-only |
| `origin_not_allowed` | 403 | `Origin` không nằm trong allowlist của site key |
| `not_found` | 404 | Không tìm thấy service, placement, deal hoặc tài nguyên |
| `conflict_duplicate` | 409 | `event_id` đã tồn tại với payload khác |
| `payload_too_large` | 413 | Event > 8 KB, batch > 50 event hoặc > 256 KB |
| `rate_limited` | 429 | Vượt rate limit; kèm `Retry-After` (giây) |
| `version_unsupported` | 400/426 | `protocol` hoặc version API không được hỗ trợ |
| `manifest_invalid` | 422 | Manifest dịch vụ sai schema/không khớp registry |
| `summary_unavailable` | 503 | Summary vệ tinh chưa sẵn sàng dữ liệu |
| `upstream_unavailable` | 503 | CMS/vệ tinh phụ thuộc không phản hồi (dùng trong adapter nội bộ) |
| `internal_error` | 500 | Lỗi không mong đợi phía server; không lộ stack trace/secret |

Quy tắc: không dùng 200 cho lỗi; không trả HTML lỗi cho client gọi JSON; `message` không chứa
payload gốc hay thông tin nội bộ (DSN, đường dẫn file, tên biến môi trường).

## Mapping legacy

Endpoint legacy của CMS đang trả format cũ:

```json
{ "status": "error", "message": "...", "code": "..." }
```

kèm HTTP status tương ứng (ví dụ 404 cho không tìm thấy dịch vụ/placement). Trong giai đoạn chuyển
đổi:

- Endpoint legacy giữ nguyên format cũ để không phá client đang chạy (V-Arena).
- Endpoint hlcp/1 luôn dùng envelope mới; nếu gọi cùng service layer thì adapter chuyển lỗi nội bộ
  sang mã trong bảng trên.
- Response thành công legacy bọc `{"status":"success","data":...}`; hlcp/1 trả payload trực tiếp.

## Contract test

`backend/tests/test_hlcp_contract.py` kiểm tra `error.schema.json` hợp lệ, các lỗi OpenAPI tham
chiếu đúng schema, và tài liệu không chứa secret/PII. Mọi mã lỗi mới phải bổ sung vào bảng này cùng
lúc với code và test.
