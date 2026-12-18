# SDK và adapter dùng chung

Mục tiêu: mỗi vệ tinh không tự viết `fetch`/event riêng. Mọi trang dùng chung SDK/adapter phát đúng
envelope `hlcp/1`, tự gắn ngữ cảnh và không làm sập trang khi CMS lỗi.

## Gói đã có trong repo (giai đoạn 1)

| Gói | Dùng cho | Vị trí |
| --- | --- | --- |
| JS/TS SDK | React, trang static, game shell | `shared/hlcp-sdk/` (ESM + type declarations + `dist/hlcp-sdk.umd.js`) |
| Python client | Backend FastAPI của vệ tinh | `shared/hlcp-python/` (package `hlcp`) |
| Adapter BĐS | Stack hiện có của BĐS (không rebuild) | Đã làm trong repo BĐS dạng adapter relay server-side (`backend/app/hlcp.py` + router analytics/public), không đặt trong `shared/` |

Test SDK: `shared/hlcp-sdk/test/sdk.test.mjs` (Node test: retry, offline queue, no-op, UMD, payload)
và `backend/tests/test_hlcp_sdk.py` (unit Python client, tích hợp HMAC qua TestClient, validate payload
JS/Python với JSON Schema). CMS và SDK đã deploy production ngày 2026-12-18. V-Arena đã build
frontend với `VITE_HLCP_CMS_URL`/`VITE_HLCP_PUBLIC_KEY` (`hlcp_varena_public` có trong bundle) và
deploy; BĐS dùng adapter relay (browser chưa nhúng SDK trực tiếp, khai `partial`).

## API tối thiểu (JS/TS)

```ts
const hlcp = createHlcpClient({
  serviceKey: 'varena',            // bắt buộc, thuộc 6 mã
  publicKey: '<public site key>',  // không phải secret
  endpoint: 'https://houseandlife.vn/api/v1/analytics/events/batch',
  environment: 'production',
  enabled: true,                   // false = tắt hoàn toàn, không gọi mạng
  sampleRate: 1.0                  // nội bộ, mặc định 1
});

hlcp.setAttribution();             // đọc UTM từ URL + referrer, lưu session
hlcp.pageView({ page: { path: location.pathname } });
hlcp.track('cta_click', { object: { type: 'tool', id: 'club-finder' }, metadata: { position: 'hero' } });
await hlcp.flush();                // gửi batch còn tồn, thường không cần gọi tay
```

SDK tự gắn:

- `protocol: 'hlcp/1'`, `service_key`, `environment`, `event_id` (UUID v4), `occurred_at` (ISO-8601 có
  múi giờ);
- `session_id` (ẩn danh, sessionStorage), `anonymous_id` (ẩn danh ổn định sau consent, localStorage),
  không dùng thông tin cá nhân;
- `page.path`, `page.host`, `page.title`, `page.referrer_host`;
- `attribution` (UTM `source`/`medium`/`campaign`/`content`/`term` + referrer chuẩn hóa);
- `device` (`class`, `browser_family`, `os_family` từ user-agent rút gọn, không gửi full UA).

Quy tắc vận hành:

- `track()` không bao giờ ném lỗi ra UI; lỗi mạng được nuốt và ghi hàng đợi.
- Batch tối đa 20 event hoặc mỗi 5 giây; khi rời trang hoặc ẩn tab dùng `fetch` với `keepalive`
  (không dùng `navigator.sendBeacon` vì không gắn được header `X-HLCP-Public-Key`).
- Timeout 3 giây; retry tối đa 3 lần với backoff 2s/4s/8s + jitter; không retry 4xx (trừ 429).
- Hàng đợi offline tối đa 20 event/5 phút, lưu sessionStorage; đầy thì bỏ event cũ nhất.
- `enabled: false` hoặc thiếu cấu hình (thiếu endpoint/key) → SDK thành no-op, không gọi mạng.
- `event_source: 'browser'` cố định; SDK browser không bao giờ gửi event server-only (`signup`,
  `lead_submit`, `club_create`, `match_record`, `tournament_create`, `order_submit`,
  `affiliate_click`).

## Python client (server vệ tinh)

```python
from hlcp import HlcpClient

hlcp = HlcpClient(
    service_key="varena",
    secret=settings.HLCP_HMAC_SECRET,   # từ env/secret manager, không log
    base_url="https://houseandlife.vn",
    environment="production",
)

hlcp.track(
    "signup",
    event_source="server",
    object={"type": "user", "id": "user-example-0002"},
    metadata={"role": "player", "signup_channel": "web_form"},
)
hlcp.flush()  # gửi đồng bộ hoặc nền, timeout 3s, retry 3 lần
```

Python client tự sinh `event_id`, ký HMAC (`X-HLCP-Service-Key`, `X-HLCP-Timestamp`, `X-HLCP-Nonce`,
`X-HLCP-Signature`), không đưa secret ra response/log. Event quan trọng gửi sau khi nghiệp vụ đã
thành công và trả về đúng `object.id` (mã nội bộ, không PII). Lỗi CMS không làm rollback nghiệp vụ:
client bắt lỗi, ghi log không chứa PII, có thể retry nền.

## Adapter BĐS

- Không rebuild trang BĐS đang chạy. BĐS thêm adapter ánh xạ event cũ sang event chuẩn (bảng map
  trong [analytics-events.md](analytics-events.md)), hoặc đổi tên ngay tại nơi phát nếu an toàn.
- Bổ sung manifest, health, summary bằng service token riêng của BĐS; browser gửi view/click qua SDK
  chuẩn. Không dùng token owner, không đọc thẳng DB BĐS làm kiến trúc chính.
- Chưa xong đủ ba phần (manifest/health/summary + SDK events) thì ghi trạng thái "kết nối một phần",
  không ghi "đạt chuẩn".

## Game shell và game con (iframe) — hoãn chi tiết đến giai đoạn sau

Nguyên tắc đã chốt, chưa triển khai trong đợt 1:

- Game con trong iframe **không giữ secret, không gọi thẳng CMS**.
- Game con gửi `postMessage` theo schema event chuẩn cho shell.
- Shell kiểm tra `event.origin` đúng origin game con và kiểm tra schema trước khi gửi CMS bằng SDK.
- Nếu origin/schema sai thì shell bỏ qua và log nội bộ (không gửi).

## Danh sách kiểm tra SDK

- Không nhúng secret; public key có thể xuất hiện trong bundle.
- Không gửi PII; không đọc nội dung form.
- Không chặn render/first paint; không gọi mạng khi `enabled: false`.
- Có contract test cho payload sinh ra (validate với `analytics-event.schema.json`).
- Có test cho CMS offline, timeout, 429, 500, batch và offline queue.
