# THUẬT NGỮ BẤT ĐỘNG SẢN & KỸ THUẬT HỆ THỐNG (GLOSSARY)
**Mã tài liệu:** `RAG-GLOSS-09`  
**Phiên bản:** `v2.0.0`  
**Commit tham chiếu:** `9acc7e5` (20/11/2026)  
**Ngày cập nhật:** 20/11/2026

---

## 1. THUẬT NGỮ BẤT ĐỘNG SẢN & THỊ TRƯỜNG ĐÀ NẴNG

- **Sổ đỏ / Sổ hồng (Certificate of Land Use Rights):** Giấy chứng nhận quyền sử dụng đất, quyền sở hữu nhà ở và tài sản khác gắn liền với đất do cơ quan nhà nước cấp. Đây là pháp lý cao nhất và an toàn nhất của BĐS.
- **HĐMB (Hợp đồng mua bán):** Hợp đồng ký kết trực tiếp giữa chủ đầu tư dự án và người mua nhà khi dự án đang trong quá trình xây dựng hoặc đang chờ cấp sổ hồng.
- **Đất nền dự án:** Các lô đất đã được quy hoạch hạ tầng (đường sá, điện nước) nằm trong các khu đô thị được phê duyệt tỷ lệ 1/500 (như Nam Hòa Xuân, FPT City, Hòa Xuân...).
- **Shophouse (Nhà phố thương mại):** Loại hình nhà liền kề kết hợp giữa không gian kinh doanh thương mại tại tầng trệt và không gian sinh hoạt gia đình ở các tầng trên.
- **Mặt cắt đường (Road width):** Độ rộng lòng đường quy hoạch trước bất động sản (phổ biến tại Đà Nẵng: 5.5m, 7.5m, 10.5m, 15m, 33m) cộng thêm vỉa hè mỗi bên. Đường càng lớn thì giá trị kinh doanh càng cao.
- **Hướng nhà đất:** Hướng chính của cửa ra vào hoặc mặt tiền lô đất theo phong thủy (Đông, Tây, Nam, Bắc, Đông Nam, Tây Nam, Đông Bắc, Tây Bắc).
- **Môi giới (Broker):** Bất động sản nhận liên kết từ các sàn hoặc đồng nghiệp môi giới khác.
- **Chính chủ (Owner):** Bất động sản do chính chủ sở hữu gửi trực tiếp cho chuyên viên của sàn.

---

## 2. THUẬT NGỮ KỸ THUẬT & QUẢN TRỊ HỆ THỐNG

- **RBAC (Role-Based Access Control):** Cơ chế kiểm soát quyền truy cập dựa trên vai trò người dùng kết hợp phạm vi dữ liệu (all, team, own, none).
- **Ma trận quyền 2D:** Giao diện bảng tương tác 2 chiều cho phép tick chọn bật/tắt quyền hạn theo từng vai trò cụ thể.
- **Team Lead (Trưởng nhóm):** Người đứng đầu một nhóm kinh doanh, quản lý thành viên gia nhập qua mã giới thiệu của mình.
- **Pending Member (Thành viên chờ duyệt):** Người mới đăng ký qua mã giới thiệu, chưa thể truy cập giỏ hàng team cho đến khi được Leader phê duyệt.
- **Entitlement:** Gói tính năng thuê bao cấp phép sử dụng các module cao cấp (CRM, Leads đầu tư, Radar AI, Desktop Tool).
- **License Key:** Chuỗi mã bản quyền dùng để kích hoạt phần mềm máy tính `HouseAndLife-Agent-Setup.exe`.
- **RAG (Retrieval-Augmented Generation):** Kiến trúc kết hợp giữa việc truy xuất tri thức chính xác từ cơ sở dữ liệu tài liệu nội bộ với khả năng sinh ngôn ngữ tự nhiên của AI, giúp câu trả lời chuẩn xác và không bị ảo giác.
- **Optimistic Locking:** Cơ chế khóa dữ liệu lạc quan bằng số phiên bản (`version`), giúp ngăn chặn việc hai người cùng sửa một tin dẫn đến mất dữ liệu.
- **Đa đội nhóm (Multi-team membership):** Một người dùng có thể đồng thời là trưởng nhóm của team mình và thành viên của nhiều team khác; quan hệ thành viên được lưu theo cặp `(team_id, user_id)` với trạng thái duyệt riêng từng team.
- **Mã giới thiệu (Referral Code):** Mã dạng `REF-XXXXXX` gắn với mỗi tài khoản/team; nhập mã khi đăng ký hoặc trong Hồ sơ cá nhân để xin vào team tương ứng.
- **Cấp quyền xem (Access Grant):** Thao tác của Trưởng nhóm ghi ID thành viên vào trường `assigned_member_ids` của tin/khách hàng/lead để thành viên đó được xem dữ liệu ở chế độ chỉ đọc.
- **Ví token (Token Wallet):** Ví điện tử nội bộ lưu số dư token khả dụng và token đang khóa, dùng để nâng cấp gói dịch vụ và kích hoạt Desktop Tool.
- **Token:** Đơn vị thanh toán nội bộ, quy đổi **1 token = 10.000 VNĐ**.
- **Gói Pro / Enterprise:** Hai gói bản quyền mua bằng token (30 ngày): Pro giá 20 token, tối đa 3 thiết bị; Enterprise giá 100 token, tối đa 10 thiết bị, mở toàn bộ tính năng AI/automation.
- **Đăng tin nhanh (Quick Post):** Chức năng dán văn bản thô từ Zalo/Facebook/SMS để hệ thống bóc tách thông số BĐS, không tự bịa dữ liệu thiếu.
- **Lịch hẹn xem nhà (Viewing Appointment):** Bản ghi khách đặt lịch xem BĐS, lưu bền vững với trạng thái `pending/confirmed/completed/cancelled` và mốc nhắc follow-up sau 2 giờ.
- **Vùng thị trường (Market Zone):** Nhóm khu vực dùng để phân loại và lọc BĐS (Nam Đà Nẵng, Trung tâm, Ven biển/Non Nước, FPT City & phía Tây, Khu vực khác); danh mục có thể tùy chỉnh trong quản trị.
- **Bản local / Bản production (Desktop):** `HouseAndLife-Agent-Local-Setup.exe` là bản thử nghiệm cài song song; `HouseAndLife-Agent-Setup.exe` là bản chính thức dùng cho chuyên viên.
