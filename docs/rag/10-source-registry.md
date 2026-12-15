# BẢNG ĐỐI CHIẾU NGUỒN BẰNG CHỨNG (SOURCE REGISTRY)
**Mã tài liệu:** `RAG-SRC-10`  
**Phiên bản:** `v2.0.0`  
**Commit tham chiếu:** `9acc7e5` (20/11/2026)  
**Ngày cập nhật:** 20/11/2026

---

## BẢNG TRA CỨU BẰNG CHỨNG XÁC MINH THEO TỪNG CHỨC NĂNG

| Mã tính năng / Khẳng định | Tệp mã nguồn Backend | Tệp giao diện Frontend | Mô hình Database (Prisma) | Bằng chứng kiểm thử / Live |
| :--- | :--- | :--- | :--- | :--- |
| **Đăng ký & Mã giới thiệu** | `server/modules/auth/authRoutes.ts`, `server/modules/auth/password.ts`, `server/modules/team/teamService.ts` | `src/features/auth/LoginPage.tsx`, `src/components/admin/AdminProfilePanel.tsx` | `User.referralCode`, `Team`, `TeamMember` | Mật khẩu tối thiểu 10 ký tự; mã dạng `REF-XXXXXX`; mã hệ thống `REF-UOWNER`. |
| **Đa đội nhóm & Danh bạ** | `server/modules/team/teamRoutes.ts` (`/api/team/directory`, `/api/team/ensure-own`, `/api/team/leave`) | `src/features/team/pages/TeamManagementPage.tsx` | `TeamMember` khóa chính ghép `(team_id, user_id)`, index `user_id`; migration `20261119120000_multi_team_membership` | Thành viên thuộc nhiều team; trưởng nhóm không rời được team mình sở hữu. |
| **Phê duyệt Thành viên Team** | `server/modules/team/teamRoutes.ts` | `src/features/team/pages/TeamManagementPage.tsx` | `TeamMember.status = 'approved'`, `TeamMember.approvedBy` | Duyệt theo từng team; giao diện hiển thị danh sách Pending và nút Approve. |
| **Cấp quyền xem dữ liệu** | `server/modules/users/usersRoutes.ts` (`POST /api/member-permissions/bulk`), `server/modules/auth/authAccess.ts` | `src/features/team/components/MemberAccessGrantPanel.tsx` | `CmsRecord.assigned_member_ids`, `Lead.assignedMemberIds` (TEXT[], GIN index); migration `20261119130000_investor_lead_access` | Người được cấp chỉ đọc; chỉ owner/admin sửa được tài nguyên. |
| **Ma trận Phân quyền 2D** | `server/modules/rbac/rbacTypes.ts` (31 quyền), `server/modules/rbac/rbacRepository.ts` | `src/components/admin/RbacManagementPanel.tsx` | `RolePermission` (155 bản ghi trong snapshot 20/11/2026) | Gồm quyền `appointments.manage`; tick checkbox lưu tức thì. |
| **Quản trị BĐS & Nguồn tin** | `server/modules/properties/propertiesRoutes.ts`, `server/dbHelper.ts` | `src/features/properties/pages/PropertiesPage.tsx` | `CmsRecord (collection='properties')` | Snapshot 20/11/2026: 37 tin BĐS; trường `listing_source` nhận `broker` hoặc `owner`; bộ lọc giỏ cá nhân/team/tất cả team. |
| **Đăng tin nhanh (Quick Post)** | `server/modules/properties/quickPropertyParser.ts`, `POST /api/properties/quick-parse` | `src/features/properties/components/QuickPostModal.tsx`, `PropertiesPage.tsx` | `CmsRecord` (BĐS) | Bóc tách dự án/lô/đường/diện tích/giá/pháp lý từ văn bản thô; không điền số liệu mặc định; tối đa 8 ảnh. |
| **Danh mục công khai** | `server/modules/public-site/publicSiteRoutes.ts`, `server/modules/public-site/ssrPublicIndex.ts` | `src/ListingsPage.tsx`, `src/features/listings/listingFilters.ts` | `CmsRecord` | Mặc định dạng danh sách, 20 tin/trang, tin nổi bật + mới cập nhật xếp trước; SSR cùng thứ tự. |
| **Vùng thị trường & Dự án** | `server/modules/content/contentRoutes.ts` (`market_zones`, `project_display_order`) | `src/seo/propertyCatalog.ts`, `src/components/admin/AdminProjectsPanel.tsx` | `settings.data.market_zones` | 5 vùng mặc định; thứ tự dự án tùy chỉnh; gán vùng tự động khi tạo tin. |
| **Ví token & Gói bản quyền** | `server/modules/wallet/walletService.ts`, `walletRoutes.ts`, `paymentConfig.ts`, `server/modules/license/planCatalog.ts` | `src/features/users/components/UserDetailDrawer.tsx`, `src/components/admin/AdminProfilePanel.tsx` | `UserWallet`, `WalletTransaction`, `TokenTopUpRequest`, `LicenseKey`, `LicenseDevice` | 1 token = 10.000đ; Pro 20 token/3 thiết bị, Enterprise 100 token/10 thiết bị; nạp 10–10.000 token/lần, tối đa 5 yêu cầu chờ. |
| **Lịch hẹn xem nhà** | `server/modules/appointments/appointmentRoutes.ts`, `appointmentService.ts` | Module CRM; quyền `appointments.manage` | `ViewingAppointment` | `POST /api/public/appointments`; trạng thái pending/confirmed/completed/cancelled; follow-up +2 giờ. |
| **Desktop Tool Cài Đặt** | `server/modules/license/licenseRoutes.ts`, `desktop/src/main/index.ts` | `public/downloads/HouseAndLife-Agent-Setup.exe` | `LicenseKey`, `LicenseDevice` | Production `HouseAndLife-Agent-Setup.exe`; local `HouseAndLife-Agent-Local-Setup.exe` cài song song; updater + Telegram notifier. |
| **Cổng Tìm Kiếm Công Khai** | `server/modules/public-site/publicSiteRoutes.ts` | `src/main.tsx`, `src/ListingsPage.tsx` | `CmsRecord` | `GET https://bdsdanang.site/api/public/properties` -> 200 OK. |
| **Executive Dashboard** | `server/modules/executive-dashboard/executiveService.ts` | `src/features/dashboard/components/ExecutiveKpiGrid.tsx` | `Lead`, `CmsRecord`, `AgentFinding` | Dọn sạch dữ liệu ảo, hiển thị số liệu thực từ database. |
| **Radar Lead Intelligence** | `server/agent/agentRoutes.ts`, `server/modules/lead-acquisition` | `src/pages/AgentPlatformPage.tsx` | `AgentFinding`, `ScannedContent` | 1.141 bản ghi Finding ghi nhận tại lần audit 17/10/2026; bảng `agent_*` không đối chiếu trong snapshot dump 20/11/2026. |

> **Lưu ý về số liệu:** Các con số trong cột bằng chứng là **snapshot tại thời điểm ghi ngày 20/11/2026** trên bản dump production khôi phục cục bộ (11 users, 2 teams, 37 tin BĐS, 22 khách hàng, 11 leads, 155 dòng `RolePermission`). Đây là bằng chứng kiểm thử, **không dùng để trả lời số liệu trực tiếp cho người dùng** — Chatbot phải hướng dẫn mở trang tương ứng để xem dữ liệu hiện tại.
