# QUY TẮC NGHIỆP VỤ CỐT LÕI (CORE BUSINESS RULES)
**Mã tài liệu:** `RAG-RULE-04`  
**Phiên bản:** `v2.0.0`  
**Commit tham chiếu:** `9acc7e5` (20/11/2026)  
**Ngày cập nhật:** 20/11/2026  
**Trạng thái xác minh:** `VERIFIED_WORKING`  
**Nguồn bằng chứng:** Mã nguồn backend `server/security/`, `server/modules/`, `prisma/schema.prisma`

---

## 1. QUY TẮC ĐĂNG TIN & QUẢN TRỊ BẤT ĐỘNG SẢN

### 1.1 Quy Định Về Quyền Sở Hữu Tin (Owner Immutability)
- Khi một chuyên viên tạo tin đăng mới, trường `owner_user_id` sẽ được backend tự động gán cứng bằng ID của người tạo (`req.user.id`).
- Hệ thống **tuyệt đối không cho phép** client tự ý gửi `owner_user_id` trong payload nhằm triệt tiêu nguy cơ chiếm đoạt tin đăng của người khác.
- Quyền sở hữu tin là **bất biến**, chỉ có duy nhất Quản trị viên tối cao (Super Admin) mới có thẩm quyền chuyển giao quyền sở hữu tin trong trường hợp nhân sự nghỉ việc.
- Quyền sở hữu tin này là cơ sở duy nhất để tính toán và chia hoa hồng khi phát sinh giao dịch thành công.

### 1.2 Bắt Buộc Phân Loại Nguồn Tin (Broker vs Owner)
- Mọi tin đăng tạo mới trên hệ thống bắt buộc phải được đánh dấu:
  - **`owner` (Chính chủ):** Nhà đất do chính chủ gửi trực tiếp cho chuyên viên hoặc sàn.
  - **`broker` (Môi giới):** Nhà đất liên kết qua đầu chủ hoặc sàn liên kết khác.
- Không được phép để trống trường thông tin này.

### 1.3 Quy Chuẩn Đơn Vị Đo Lường
- **Đơn vị Giá bán/Thuê:** Luôn luôn quy đổi và lưu trữ dưới dạng **Tỷ đồng VNĐ**.
  - Ví dụ: 850 triệu đồng nhập là `0.85`. 3 tỷ 200 triệu đồng nhập là `3.2`. 15 tỷ nhập là `15`.
- **Đơn vị Diện tích:** Luôn tính bằng **Mét vuông ($m^2$)**.
- **Độ rộng đường:** Luôn tính bằng **Mét (m)** (Ví dụ: đường 5.5m, đường 7.5m, đường 10.5m).

### 1.4 Quy Tắc Hiển Thị Công Khai (Public Visibility)
- Tin BĐS chỉ được xuất hiện trên Cổng thông tin công khai (`https://bdsdanang.site`) khi thỏa mãn đồng thời:
  1. Trạng thái kinh doanh `sale_status` là `available` (Đang mở bán).
  2. Bất động sản có đầy đủ tiêu đề, vị trí và ít nhất một mức giá hợp lệ.
- Nếu BĐS được chuyển sang `sold` (Đã bán) hoặc `hidden` (Tạm ẩn): Tin sẽ lập tức bị gỡ khỏi sitemap công khai và trả về mã chuyển hướng phù hợp.

### 1.5 Quy Tắc Sắp Xếp & Phân Trang Danh Mục Công Khai
- Danh mục **"BĐS nổi bật"** trên `/bat-dong-san` mặc định hiển thị dạng **danh sách (list)**; người dùng có thể chuyển sang dạng **lưới (grid)** và lựa chọn này được ghi nhớ trên trình duyệt.
- Mỗi trang hiển thị tối đa **20 tin**. Tin **nổi bật (`is_featured`)** luôn được ưu tiên lên trước; trong cùng nhóm, tin mới hơn được xếp trước theo thời gian cập nhật (`updated_at`), nếu chưa có thì dùng `created_at`.
- Bộ lọc (từ khóa, loại hình, khoảng giá, diện tích, hướng, dự án/khu vực) thuộc **tầng dữ liệu biến động**; Chatbot AI không được cam kết số lượng tin hoặc thứ tự cụ thể mà phải hướng người dùng mở danh mục công khai để xem bảng hàng hiện tại.

### 1.6 Quy Tắc "Đăng Tin Nhanh" (Quick Post)
- Chức năng **Đăng tin nhanh** cho phép chuyên viên dán nguyên văn tin nhắn Zalo/Facebook/SMS; hệ thống tự bóc tách dự án/phân khu, lô, đường, diện tích đất/sàn, giá, pháp lý, hướng, số tầng, số phòng và số điện thoại.
- Hệ thống **không được tự bịa số liệu**: trường không tìm thấy trong văn bản gốc được để trống hoặc gán `0` ("Thỏa thuận"), không tự điền giá/diện tích/pháp lý mặc định.
- Sau khi bóc tách, chuyên viên bắt buộc rà soát và có thể sửa từng trường trước khi lưu; tiêu đề SEO, mô tả và dữ liệu schema được sinh từ chính các trường đã xác nhận.
- Tối đa **8 ảnh** mỗi tin; ảnh được tự động thu nhỏ tối đa 1600px, ảnh đầu tiên là ảnh chính.

---

## 2. QUY TẮC ĐỘI NHÓM & MÃ GIỚI THIỆU (REFERRAL & TEAMS)

### 2.1 Quan Hệ Đa Đội Nhóm (Multi-Team Membership)
- Một người dùng **có thể thuộc nhiều Đội nhóm cùng lúc**: đồng thời là Trưởng nhóm của team mình tạo và là thành viên của nhiều team khác được mời qua mã giới thiệu.
- Quan hệ thành viên được lưu theo cặp `(team_id, user_id)` — một người chỉ có tối đa **một quan hệ thành viên trên mỗi team**, nhưng không giới hạn tổng số team.
- Mỗi quan hệ có trạng thái riêng: `pending` (chờ duyệt) hoặc `approved` (chính thức). Việc được duyệt ở team này **không tự động** duyệt ở team khác.
- Tài khoản tạo team riêng không bị rời khỏi các team đang tham gia; Trưởng nhóm **không được rời team do chính mình sở hữu** khi vẫn còn là chủ team.
- Khi truy vấn dữ liệu theo phạm vi `team`, hệ thống hợp nhất dữ liệu từ **tất cả các team** mà người dùng là thành viên đã duyệt hoặc là trưởng nhóm.

### 2.2 Quy Chế Thành Viên Chờ Duyệt (Pending Member Policy)
- Khi đăng ký tài khoản có nhập mã giới thiệu:
  - Tài khoản không được mở quyền xem toàn bộ giỏ hàng của nhóm ngay lập tức.
  - Phải trải qua bước phê duyệt chính thức (`approved`) của Trưởng nhóm hoặc Super Admin **theo từng team**.
  - Trong thời gian chờ duyệt, thành viên chỉ có quyền đăng tin của chính mình và xem hồ sơ cá nhân.

### 2.3 Cơ Chế Mã Giới Thiệu
- Mỗi tài khoản khi tạo ra đều được cấp một mã giới thiệu duy nhất dạng `REF-XXXXXX` (tiền tố `REF-` và 6 ký tự chữ/số).
- Riêng tài khoản Quản trị tối cao có mã cố định hệ sinh thái: `REF-UOWNER`.
- Người dùng nhập mã của ai thì được thêm vào danh sách chờ duyệt của team do người đó quản lý. Người sở hữu mã được phong hàm Trưởng nhóm (Team Lead) khi có thành viên đầu tiên kích hoạt.
- Nhập mã giới thiệu **không làm mất** các team hiện có; người dùng có thể lần lượt tham gia nhiều team bằng nhiều mã khác nhau.

### 2.4 Quy Tắc Cấp Quyền Xem Dữ Liệu (Access Grants)
- Trưởng nhóm có thể **cấp quyền xem** giỏ hàng BĐS, khách hàng CRM hoặc lead đầu tư cho từng thành viên trong team mình quản lý.
- Danh sách người được cấp quyền lưu tại trường `assigned_member_ids` của bản ghi (với lead đầu tư là cột `assigned_member_ids` kiểu mảng trong PostgreSQL).
- Người được cấp quyền chỉ có quyền **xem (chỉ đọc)**; **không được sửa, xóa, đổi trạng thái hay phân phối lại** tài nguyên không do mình tạo.
- Chỉ **người tạo ban đầu** (owner) được sửa tài nguyên của mình. Trưởng nhóm **không mặc nhiên** có quyền sửa tin/khách hàng của thành viên; chỉ Super Admin hoặc quản trị viên cấp công ty được quản lý chéo mọi tài nguyên.
- Thành viên thường (`member`) chỉ thấy lead đầu tư được cấp cho mình; Trưởng nhóm và Super Admin thấy toàn bộ lead trong phạm vi của mình.

---

## 3. QUY TẮC AN TOÀN TRÍ TUỆ NHÂN TẠO (AI SAFETY GUARDRAILS)

### 3.1 Chống Sai Lệch Thông Tin BĐS (Fact Checking Guardrail)
- Khi AI tự động sinh bài viết tiếp thị cho bất động sản, hệ thống sẽ thực hiện kiểm tra chéo (Cross-verification) giữa văn bản AI sinh ra và dữ liệu gốc trong DB:
  - **Pháp lý:** Nếu DB ghi "Đang chờ sổ" hoặc "HĐMB", cấm tuyệt đối AI tự ý viết "Đã có sổ đỏ/sổ hồng riêng".
  - **Giá bán & Diện tích:** Số liệu trong bài viết bắt buộc phải trùng khớp 100% với giá và diện tích trong DB.
  - Nếu phát hiện sai lệch, hệ thống lập tức gắn cờ `requires_manual_review: true` và cấm đăng tự động lên mạng xã hội.

### 3.2 Che Chắn Dữ Liệu Cá Nhân (PII Masking)
- Số điện thoại cá nhân và email của khách hàng được tự động che chắn trước khi đưa vào các prompt gửi lên mô hình ngôn ngữ lớn (LLM), bảo vệ quyền riêng tư theo tiêu chuẩn bảo mật dữ liệu.

### 3.3 Cơ Chế Con Người Phê Duyệt (Human-in-the-Loop)
- Mọi hành động đăng bài tự động lên Fanpage, Zalo OA hay gửi tin nhắn hàng loạt bắt buộc phải được tạo dưới dạng bản đề xuất (`AgentActionProposal`) ở trạng thái `proposed`.
- Chỉ khi chuyên viên hoặc quản trị viên bấm duyệt (`approved`), hành động mới được thực thi ngoài thực tế.

---

## 4. QUY TẮC VÍ TOKEN & GÓI BẢN QUYỀN (WALLET & LICENSING)

- **Tỷ giá token:** 1 token = 10.000 VNĐ. Ví có **số dư khả dụng** và **số dư khóa** riêng; chỉ số dư khả dụng mới được dùng để nâng cấp gói.
- **Nạp token:** tối thiểu 10 token, tối đa 10.000 token mỗi yêu cầu; mỗi người dùng có tối đa 5 yêu cầu đang chờ duyệt cùng lúc. Yêu cầu nạp tạo mã chuyển khoản VietQR; tiền chỉ được cộng vào ví sau khi quản trị viên **duyệt**.
- **Gói bản quyền mua bằng token (chu kỳ mặc định 30 ngày):**
  - Gói **Pro**: 20 token, tối đa 3 thiết bị.
  - Gói **Enterprise**: 100 token, tối đa 10 thiết bị.
- **Gói Pro** mở: Desktop Tool (`tool.exe`), nguồn quét AI, runtime agent, báo cáo, thông báo, Radar lead, CRM, lead đầu tư.
- **Gói Enterprise** mở toàn bộ nhóm `agent.*` và bổ sung `fb_inbox`, nhóm `automation.*`, quản lý đội nhóm.
- Mọi giao dịch trừ/cộng token phải có ghi chú lý do và được ghi vào lịch sử giao dịch; thao tác nâng cấp gói được thực hiện trong một transaction để tránh trừ token mà không cấp được bản quyền.

---

## 5. QUY TẮC BẢO MẬT TÀI KHOẢN

- Mật khẩu đăng ký/đổi mật khẩu phải có **tối thiểu 10 ký tự**, không trùng mật khẩu phổ biến và không chứa nguyên tên email/tên miền của chính người dùng.
- Hệ thống **không có mật khẩu Super Admin mặc định** và không có cơ chế bỏ qua kiểm tra mật khẩu. Tài khoản quản trị tối cao chỉ được tạo hoặc khôi phục bằng script seed chạy trực tiếp trên máy chủ.
- Phiên đăng nhập dùng token có thời hạn; đổi mật khẩu hoặc bị khóa tài khoản sẽ thu hồi các phiên cũ.
