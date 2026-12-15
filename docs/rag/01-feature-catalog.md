# DANH MỤC TÍNH NĂNG CHI TIẾT (FEATURE CATALOG)
**Mã tài liệu:** `RAG-FEAT-01`  
**Phiên bản:** `v2.0.0`  
**Commit tham chiếu:** `9acc7e5` (20/11/2026)  
**Ngày cập nhật:** 20/11/2026  
**Trạng thái xác minh:** `VERIFIED_WORKING`  
**Nguồn bằng chứng:** Audit thực tế trên `bdsdanang.site`

---

## 1. BẢNG TỔNG HỢP CÁC TÍNH NĂNG HỆ THỐNG

| Mã tính năng | Tên tính năng | Đối tượng | Phân quyền cần có | Trạng thái xác minh |
| :--- | :--- | :--- | :--- | :--- |
| `FEAT-CATALOG` | Tìm kiếm & Lọc BĐS Công khai | Khách vãng lai, Nhà đầu tư | Công khai | `VERIFIED_WORKING` |
| `FEAT-MAGNET` | Đăng ký Nhận Tài liệu Quy hoạch/Đầu tư | Khách hàng tiềm năng | Công khai | `VERIFIED_WORKING` |
| `FEAT-AUTH-REG` | Đăng ký Thành viên & Mã Giới thiệu | Môi giới, Thành viên mới | Công khai | `VERIFIED_WORKING` |
| `FEAT-AUTH-LOG` | Đăng nhập & Thu hồi Phiên Token | Người dùng đã đăng ký | Công khai / Bearer | `VERIFIED_WORKING` |
| `FEAT-TEAM-MGR` | Quản lý Đội nhóm & Duyệt Thành viên | Team Lead, Super Admin | `team.members.manage` | `VERIFIED_WORKING` |
| `FEAT-PROP-MGR` | Đăng & Quản trị Bất động sản | Super Admin, Leader, Sale | `property.write` | `VERIFIED_WORKING` |
| `FEAT-QUICK-POST` | Đăng tin nhanh bằng cách dán văn bản thô | Super Admin, Leader, Sale | `property.write` | `VERIFIED_WORKING` |
| `FEAT-PROP-DIST` | Phân phối Giỏ hàng Cho Thành viên | Team Lead, Super Admin | `property.distribute` | `IMPLEMENTED_UNVERIFIED` |
| `FEAT-TEAM-DIR` | Danh bạ đa đội nhóm & Rời nhóm | Toàn bộ thành viên | `team.members.manage` | `VERIFIED_WORKING` |
| `FEAT-ACCESS-GRANT` | Cấp quyền xem Giỏ hàng / Khách hàng / Lead | Team Lead, Super Admin | `property.write`, `crm`, `investor_leads` | `VERIFIED_WORKING` |
| `FEAT-CRM-MGR` | Quản lý Khách hàng & Phễu Chăm sóc | Super Admin, Leader, Sale | `crm` (Kèm gói Premium) | `VERIFIED_WORKING` |
| `FEAT-AI-CHAT` | Trợ lý Chatbot AI Nội bộ | Toàn bộ thành viên | `chatbot.use` | `VERIFIED_WORKING` |
| `FEAT-LEAD-RADAR` | Radar Quét Khách Hàng Tiềm Năng (Finding) | Admin, Sale có gói AI | `lead.intel` (Kèm gói) | `VERIFIED_WORKING` |
| `FEAT-RBAC-2D` | Ma trận Phân quyền Bảng 2D | Super Admin | `rbac.matrix` | `VERIFIED_WORKING` |
| `FEAT-LIC-TOOL` | Cấp Gói & Kích hoạt Desktop Tool EXE | Super Admin, Chuyên viên | `license.manage`, `tool.download` | `VERIFIED_WORKING` |
| `FEAT-EXEC-DASH` | Dashboard Chỉ Huy Trực Tuyến | Toàn bộ thành viên | `dashboard` | `VERIFIED_WORKING` |
| `FEAT-SHORTLINK` | Quản lý Link Tiếp Thị Ngắn (Shortlinks) | Chuyên viên môi giới | `shortlink.manage` | `VERIFIED_WORKING` |
| `FEAT-WALLET` | Ví Token, Nạp Token VietQR & Gói Pro/Enterprise | Toàn bộ thành viên | `license.manage` (admin), người dùng tự nâng cấp | `VERIFIED_WORKING` |
| `FEAT-APPOINTMENT` | Đặt lịch hẹn xem nhà & nhắc follow-up | Khách công khai, Sale, Leader | Công khai (tạo); `appointments.manage` (quản lý) | `VERIFIED_WORKING` |

---

## 2. CHI TIẾT TỪNG TÍNH NĂNG TIÊU BIỂU

### 2.1 FEAT-CATALOG: Tìm kiếm & Lọc Bất Động Sản Công Khai
- **Mục đích:** Hỗ trợ người mua và nhà đầu tư tìm kiếm chính xác nhà đất theo nhu cầu thực tế tại Đà Nẵng.
- **Vị trí:** Trang chủ (`/`), `/bat-dong-san`, `/bat-dong-san/:facet`.
- **Chế độ hiển thị:** Mặc định là **danh sách (list)** gọn với ảnh thumbnail; người dùng có thể chuyển sang **lưới (grid)**. Lựa chọn được ghi nhớ trên trình duyệt.
- **Sắp xếp & phân trang:** Tin nổi bật (`is_featured`) lên trước, sau đó tin mới cập nhật (`updated_at`, dự phòng `created_at`) lên trước; tối đa **20 tin/trang** kèm điều hướng trang rõ ràng.
- **Đầu vào:** Loại hình (Đất nền, Nhà phố, Căn hộ, Shophouse, Villa), khoảng giá (tính theo tỷ đồng), hướng nhà, diện tích tối thiểu/tối đa, từ khóa tìm kiếm, dự án và **vùng thị trường** (Nam Đà Nẵng, Trung tâm, Ven biển/Non Nước, FPT City & phía Tây, Khu vực khác — danh mục có thể tùy chỉnh trong phần quản trị).
- **Đầu ra:** Danh sách thẻ BĐS hiển thị hình ảnh đại diện, giá bán, diện tích, vị trí, số phòng, pháp lý và số điện thoại chuyên viên phụ trách.
- **Lưu ý:** Chỉ các tin ở trạng thái `available` mới hiển thị. Các tin ở trạng thái `sold` (đã bán) hoặc `hidden` (tạm ẩn) sẽ tự động bị loại khỏi danh mục công khai.

---

### 2.2 FEAT-AUTH-REG: Đăng Ký Tài Khoản Kèm Mã Giới Thiệu
- **Mục đích:** Kết nối chuyên viên môi giới mới vào mạng lưới đội nhóm của sàn.
- **Vị trí:** `/dang-nhap?mode=register` hoặc `/dang-ky`.
- **Đầu vào:** Họ tên, email, mật khẩu (tối thiểu 10 ký tự), mã giới thiệu (ví dụ: `REF-UOWNER` hoặc mã riêng của Team Lead).
- **Quy trình:**
  - Nếu nhập mã hợp lệ: Tài khoản được xếp vào trạng thái `pending_member` trong team của chủ mã.
  - Nếu không có mã: Tài khoản trở thành `independent` (Môi giới độc lập).
  - Người dùng có thể nhập thêm mã giới thiệu khác sau khi đã có tài khoản để tham gia thêm team, không mất team cũ.
- **Lưu ý:** Thành viên chờ duyệt (`pending_member`) chỉ có thể đăng và xem tin của chính mình, chưa thể xem giỏ hàng nội bộ của Team cho đến khi được Trưởng nhóm duyệt.

---

### 2.3 FEAT-TEAM-MGR & FEAT-TEAM-DIR: Quản Lý Đội Nhóm, Danh Bạ Đa Team & Phê Duyệt Thành Viên
- **Mục đích:** Trao quyền cho Trưởng nhóm quản lý nhân sự cấp dưới, đồng thời cho phép mỗi người tham gia nhiều đội nhóm.
- **Vị trí:** Mục **Quản lý Team** trong menu bên trái của dashboard.
- **Thao tác chính:**
  - Xem danh sách thành viên đang chờ duyệt **theo từng team**.
  - Bấm nút **Duyệt (Approve)** để kích hoạt tài khoản thành viên chính thức (`member`).
  - Tạm dừng/Khóa thành viên vi phạm quy chế (`suspended`).
  - Thu hẹp quyền hạn của cả nhóm nếu cần (không được vượt quá trần quyền của Super Admin).
  - **Danh bạ đội nhóm:** xem mọi team mình đang tham gia hoặc đang lãnh đạo, kèm vai trò và trạng thái duyệt.
  - **Tạo team riêng:** người dùng có thể tạo team do mình làm chủ mà vẫn giữ tư cách thành viên ở các team khác.
  - **Rời nhóm:** thành viên có thể tự rời team mình không sở hữu; Trưởng nhóm không thể rời team do chính mình làm chủ.

---

### 2.4 FEAT-PROP-MGR: Đăng Tin & Quản Lý Giỏ Hàng
- **Mục đích:** Xây dựng kho hàng bất động sản phong phú và chính xác cho cá nhân và toàn sàn.
- **Vị trí:** Tab `Danh sách Bất động sản` trong menu bên trái của dashboard (không có URL riêng).
- **Đầu vào bắt buộc:** Tiêu đề, loại hình, giá bán (tỷ đồng), diện tích ($m^2$), vị trí địa chỉ, pháp lý, phân loại nguồn tin: **Môi giới** hoặc **Chính chủ**.
- **Cơ chế bảo vệ:** Hệ thống tự động gán `owner_user_id` theo ID của người đang đăng nhập. Quyền sở hữu tin là bất biến để phục vụ ghi nhận công sức và chia hoa hồng sau này.
- **Xử lý xung đột:** Ứng dụng kỹ thuật Optimistic Locking qua trường `version`, tự động báo lỗi nếu có hai người cùng chỉnh sửa một tin tại một thời điểm.
- **Lọc giỏ hàng:** Chuyên viên chuyển nhanh giữa **Giỏ cá nhân**, **Giỏ của một team** hoặc **Tất cả team** mà mình tham gia; danh sách hiển thị cả người đăng tin để minh bạch nguồn.

---

### 2.5 FEAT-RBAC-2D: Ma Trận Phân Quyền Bảng 2 Chiều
- **Mục đích:** Giúp Quản trị viên tối cao tùy biến linh hoạt quyền hạn của 5 nhóm vai trò người dùng trong hệ thống mà không cần sửa code.
- **Vị trí:** Tab `Phân quyền & Gói` trong menu bên trái của dashboard (không có URL riêng).
- **Đặc điểm giao diện:**
  - Bảng 2 chiều trực quan gồm **31 dòng** (31 quyền hạn) và 5 cột (5 vai trò: Super Admin, Team Lead, Member, Independent, Pending Member).
  - Checkbox bật/tắt tức thì. Khi bật, cho phép chọn phạm vi dữ liệu: `Toàn hệ thống (all)`, `Trong Team (team)`, `Cá nhân (own)`.
  - Có các nút tiện ích: **Bật hết (✓)** hoặc **Tắt hết (✕)** theo từng cột vai trò.
  - Tích hợp bộ lọc theo nhóm tính năng và ô tìm kiếm quyền hạn theo từ khóa.
  - Quyền `appointments.manage` quản lý lịch hẹn xem nhà và nhắc follow-up.

---

### 2.6 FEAT-QUICK-POST: Đăng Tin Nhanh Từ Văn Bản Thô
- **Mục đích:** Rút ngắn thời gian đăng tin từ vài phút xuống vài giây cho chuyên viên nhận tin qua Zalo/Facebook/SMS.
- **Vị trí:** Trang **Danh sách Bất động sản** → nút **Đăng tin nhanh**.
- **Quy trình:**
  1. Dán nguyên văn tin nhắn thô (có thể bấm nút dùng mẫu thử).
  2. Hệ thống bóc tách: dự án/phân khu, block, lô, đường, diện tích đất và diện tích sàn, giá (tỷ/triệu), pháp lý, hướng, số tầng, số phòng ngủ/phòng tắm, số điện thoại.
  3. Chuyên viên rà soát, sửa các trường cần thiết, chọn ảnh và lưu.
- **Cam kết dữ liệu:** Không tự bịa giá, diện tích hay pháp lý; trường không xác định để trống hoặc "Thỏa thuận". Tiêu đề SEO, meta description và JSON-LD được sinh từ dữ liệu đã xác nhận.
- **Hình ảnh:** Tối đa 8 ảnh, tự resize tối đa 1600px, ảnh đầu tiên là ảnh chính.

---

### 2.7 FEAT-ACCESS-GRANT: Cấp Quyền Xem Dữ Liệu Cho Thành Viên
- **Mục đích:** Cho phép Trưởng nhóm chia sẻ giỏ hàng, khách hàng hoặc lead đầu tư cho từng nhân viên mà không chuyển quyền sở hữu.
- **Vị trí:** Mục **Quản lý Team** → bảng cấp quyền nhanh; hoặc trang chi tiết người dùng.
- **Cách hoạt động:**
  - Chọn thành viên trong team và tick các tài nguyên cần chia sẻ; hệ thống ghi ID thành viên vào `assigned_member_ids` của từng bản ghi.
  - Lead đầu tư lưu danh sách này trong cột mảng `assigned_member_ids` có chỉ mục GIN để truy vấn nhanh.
- **Giới hạn quyền:** Người được cấp chỉ **xem**; không sửa/xóa/phân phối. Chỉ người tạo hoặc quản trị viên cấp công ty trở lên mới được sửa tài nguyên của người khác.

---

### 2.8 FEAT-WALLET: Ví Token & Gói Bản Quyền
- **Mục đích:** Thu phí gói dịch vụ và cấp quyền dùng Desktop Tool/AI theo thời hạn bằng token.
- **Vị trí:** **Hồ sơ cá nhân → Ví token**; quản trị tại **Phân quyền & Gói** và trang người dùng (User 360).
- **Chức năng:**
  - Xem số dư khả dụng, số dư khóa, lịch sử giao dịch và bảng giá gói.
  - Tạo yêu cầu nạp token (VietQR); theo dõi trạng thái chờ duyệt/đã duyệt/từ chối/hủy.
  - Nâng cấp gói **Pro (20 token)** hoặc **Enterprise (100 token)** cho chu kỳ 30 ngày; hệ thống trừ token, cấp entitlement và phát License Key trong cùng một transaction.
  - Quản trị viên nạp token thủ công hoặc duyệt/từ chối yêu cầu nạp của người dùng.
- **Giới hạn:** Nạp tối thiểu 10 token, tối đa 10.000 token/lần, tối đa 5 yêu cầu chờ duyệt/người.

---

### 2.9 FEAT-APPOINTMENT: Lịch Hẹn Xem Nhà Được Lưu Bền Vững
- **Mục đích:** Không để mất thông tin khách đặt lịch xem nhà từ website/landing page.
- **Đầu vào công khai:** Họ tên, số điện thoại, thời gian hẹn (bắt buộc); mã/tên BĐS và ghi chú (tùy chọn).
- **Lưu trữ:** Bản ghi được ghi vào bảng `viewing_appointments` (không chỉ lưu tạm trên trình duyệt), trạng thái `pending → confirmed → completed` hoặc `cancelled`.
- **Nhắc việc:** Hệ thống tự tạo mốc follow-up sau giờ hẹn **2 giờ** để chuyên viên chăm sóc tiếp.
- **Phân quyền:** Quản lý qua quyền `appointments.manage` (Super Admin: all, Team Lead: team, Member/Independent: own).
