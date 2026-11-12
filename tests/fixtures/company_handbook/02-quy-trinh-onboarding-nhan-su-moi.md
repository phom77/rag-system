# Quy trình Tiếp nhận và Hội nhập Nhân sự Mới (Employee Onboarding Process)

> **Lưu ý dữ liệu thử nghiệm:** Quy trình giả định của **Công ty Cổ phần Công nghệ Sao Mai (Sao Mai Tech JSC)** dùng để kiểm thử chia chunk và truy xuất tài liệu. Mọi hệ thống và tài khoản nêu trong tài liệu đều mang tính minh họa.

## 1. Tổng quan và Mục tiêu Onboarding

Quy trình Onboarding kéo dài **60 ngày** (tương đương giai đoạn thử việc tiêu chuẩn), được thiết kế nhằm giúp nhân sự mới (New Hire) nhanh chóng nắm bắt văn hóa công ty, làm chủ công cụ làm việc, hiểu rõ kiến trúc sản phẩm và đạt được các mục tiêu công việc đầu tiên một cách có hệ thống.

### 1.1. Các bên tham gia và trách nhiệm

| Vai trò | Trách nhiệm chính trong quá trình Onboarding |
| --- | --- |
| **HRBP (Nhân sự)** | Gửi thư mời nhận việc, chuẩn bị hợp đồng, tổ chức buổi định hướng văn hóa (Culture Orientation), theo dõi mốc đánh giá ngày 30 và ngày 55 |
| **IT Helpdesk** | Chuẩn bị laptop, cài đặt phần mềm chuẩn, cấp phát email công ty, SSO, VPN và quyền truy cập ban đầu theo phiếu yêu cầu |
| **Line Manager** | Thiết lập lộ trình 30-60 ngày, phân công Buddy, giao các nhiệm vụ làm quen (Starter Tasks) và họp 1-1 hàng tuần |
| **Onboarding Buddy** | Đồng hành hỗ trợ giải đáp thắc mắc hàng ngày, hướng dẫn quy trình nhóm, review PR đầu tiên và hỗ trợ hòa nhập xã hội |

## 2. Giai đoạn 1: Pre-boarding (Trước ngày nhận việc 05 – 07 ngày)

Ngay sau khi ứng viên ký xác nhận Offer Letter, bộ phận Nhân sự khởi tạo quy trình Pre-boarding trên hệ thống **HR Onboarding Tracker**:

1. **T – 7 ngày (Hành chính & Hồ sơ):** HR gửi email hướng dẫn nộp hồ sơ điện tử (CCCD gắn chip, bằng cấp, thông tin tài khoản ngân hàng, mã số thuế cá nhân, giấy khám sức khỏe) và gửi lịch trình ngày đầu tiên.
2. **T – 5 ngày (Yêu cầu cấp phát IT):** HR tạo phiếu *IT Provisioning Ticket* ghi rõ bộ phận, vị trí công việc và cấu hình thiết bị tiêu chuẩn (ví dụ: MacBook/Linux Laptop cho Engineering, Windows Laptop cho Finance/Operations).
3. **T – 3 ngày (Chuẩn bị tài khoản):** IT tạo tài khoản email (`ten.ho@saomaitech.example`), kích hoạt xác thực hai lớp (MFA), thêm vào các nhóm Slack/Teams mặc định (`#general`, `#announcements`, `#random`, và kênh riêng của phòng ban).
4. **T – 1 ngày (Kiểm tra sẵn sàng):** Line Manager xác nhận đã phân công Buddy, chuẩn bị danh sách tài liệu cần đọc trong tuần đầu và kiểm tra chỗ ngồi làm việc tại văn phòng.

## 3. Giai đoạn 2: Ngày đầu tiên (Day 1 Checklist)

Lịch trình ngày đầu tiên được sắp xếp gọn nhẹ để nhân sự mới không bị quá tải thông tin:

- **09:00 – 09:30:** Đón tiếp tại quầy lễ tân, chụp ảnh làm thẻ nhân viên (Access Badge) và dẫn tham quan khu vực văn phòng (phòng họp, pantry, khu vực y tế, lối thoát hiểm).
- **09:30 – 10:30:** Làm việc với HR để ký Hợp đồng thử việc, nghe phổ biến nhanh về Nội quy lao động, chế độ bảo hiểm, ngày trả lương (ngày 05 hàng tháng) và cách sử dụng HR Portal.
- **10:30 – 12:00:** Nhận máy tính và bộ quà tặng chào mừng (Welcome Kit) từ IT Helpdesk; thực hiện đổi mật khẩu lần đầu, cài đặt trình quản lý mật khẩu (Password Manager), kích hoạt MFA và kiểm tra kết nối VPN.
- **12:00 – 13:30:** Bữa trưa chào mừng (Welcome Lunch) cùng Line Manager, Buddy và các thành viên trong nhóm.
- **14:00 – 15:30:** Phiên trao đổi 1-1 với Line Manager để nắm rõ cơ cấu tổ chức, mục tiêu của nhóm trong quý hiện tại và kế hoạch công việc tuần đầu tiên.
- **15:30 – 17:30:** Buddy hướng dẫn truy cập Wiki nội bộ, kho mã nguồn (Git repositories) và môi trường làm việc cục bộ.

## 4. Giai đoạn 3: Tuần đầu tiên (Week 1 – Setup & Foundations)

### 4.1. Hoàn thiện môi trường và quyền truy cập

Trong 05 ngày đầu tiên, nhân sự mới cần hoàn tất các hạng mục kỹ thuật hoặc nghiệp vụ cơ bản sau:

- Đăng ký khóa học bắt buộc **Information Security & Data Privacy Awareness** trên hệ thống LMS nội bộ và đạt tối thiểu **85% điểm bài kiểm tra** trước cuối ngày Thứ Sáu.
- Với khối Kỹ thuật (Engineering): cài đặt môi trường phát triển local theo hướng dẫn của dự án, chạy thành công bộ test đơn vị (unit tests) và thực hiện **First Pull Request** (có thể là cập nhật tài liệu hướng dẫn cài đặt hoặc sửa một lỗi nhỏ được gắn nhãn `good-first-issue`).
- Với khối Vận hành / Kinh doanh: làm quen hệ thống CRM, quy trình xuất hóa đơn hoặc quy trình chăm sóc khách hàng và tham gia dự thính ít nhất **02 cuộc họp nghiệp vụ**.

### 4.2. Tài liệu bắt buộc phải đọc trong Tuần 1

1. Nội quy Lao động và Thời gian Làm việc (`01-noi-quy-lao-dong-va-thoi-gian-lam-viec.md`).
2. Chính sách Bảo mật Thông tin và An toàn Dữ liệu (`04-chinh-sach-bao-mat-thong-tin-va-du-lieu.md`).
3. Tài liệu tổng quan kiến trúc sản phẩm và danh sách các thuật ngữ chuyên ngành của công ty (Company Glossary).

## 5. Giai đoạn 4: Thử việc 60 ngày (Probation Roadmap)

### 5.1. Tuần 2 đến Tuần 4 (Ngày 8 – Ngày 30): Thực thi có hướng dẫn

- Nhân sự mới bắt đầu tiếp nhận các đầu việc thực tế ở mức độ nhỏ và trung bình dưới sự review sát sao của Buddy và Senior trong nhóm.
- Tham gia đầy đủ các nghi thức Agile/Scrum của nhóm (Daily Standup, Sprint Planning, Sprint Review).
- Tham dự các buổi **Weekly 1-1 Check-in** (30 phút/tuần) với Line Manager để nhận phản hồi sớm về phong cách giao tiếp, chất lượng đầu ra và các rào cản cần tháo gỡ.

### 5.2. Đánh giá giữa kỳ thử việc (Ngày 30 – Mid-Probation Review)

Tại mốc ngày thứ 30, HR gửi biểu mẫu tự đánh giá và đánh giá của quản lý:

- **Mục tiêu đạt được:** Nhân sự tự vận hành được quy trình cơ bản, hiểu rõ tiêu chuẩn chất lượng của nhóm và không vi phạm quy định bảo mật/chấm công.
- **Cảnh báo sớm (Early Warning):** Nếu có dấu hiệu chưa đáp ứng kỳ vọng về kỹ năng hoặc tác phong, Line Manager phải lập **Kế hoạch Cải thiện Ngắn hạn (30-Day Support Plan)** ghi rõ tiêu chí đo lường cụ thể cho 30 ngày còn lại. Tuyệt đối không để đến cuối kỳ thử việc mới thông báo vấn đề.

### 5.3. Tuần 5 đến Tuần 8 (Ngày 31 – Ngày 55): Làm việc độc lập

- Nhân sự mới chịu trách nhiệm trọn vẹn cho một tính năng nhỏ hoặc một quy trình vận hành độc lập từ khâu thiết kế/lập kế hoạch đến khâu kiểm thử và bàn giao.
- Chủ động đóng góp cải tiến tài liệu Onboarding nếu phát hiện hướng dẫn cũ đã lỗi thời hoặc gây hiểu nhầm cho người mới.

### 5.4. Đánh giá kết thúc thử việc (Ngày 55 – Final Probation Review)

Trước khi hết hạn thử việc ít nhất **05 ngày làm việc** (ngày 55 đối với hợp đồng thử việc 60 ngày):

1. Nhân sự mới hoàn thành bản tự đánh giá kết quả 60 ngày và bài thuyết trình ngắn (15 phút) chia sẻ về công việc đã làm hoặc cải tiến đề xuất.
2. Line Manager tổng hợp ý kiến từ Buddy và các thành viên làm việc chung (Peer Feedback) để điền **Phiếu Đánh giá Thử việc** với một trong ba kết luận:
   - **Đạt (Pass):** Đề xuất ký Hợp đồng lao động chính thức và cấp quyền truy cập đầy đủ tương ứng vai trò.
   - **Gia hạn / Điều chỉnh phạm vi (Chỉ áp dụng khi pháp luật lao động cho phép hoặc chuyển vị trí phù hợp nếu hai bên đồng thuận):** Ghi rõ điều kiện và thời hạn.
   - **Không đạt (Fail):** HR phối hợp trao đổi minh bạch lý do, chốt công và thực hiện thủ tục bàn giao theo quy định pháp luật.

## 6. Biểu mẫu Kiểm tra Nhanh (Quick Onboarding Checklist)

```yaml
onboarding_milestones:
  pre_boarding:
    - submit_digital_documents
    - provision_laptop_and_sso
    - assign_onboarding_buddy
  day_1:
    - access_badge_and_office_tour
    - mfa_password_manager_vpn_setup
    - manager_1on1_expectations
  week_1:
    - security_lms_quiz_score_ge_85
    - first_pr_or_shadowed_workflow
  day_30:
    - mid_probation_checkin_recorded
  day_55:
    - final_probation_review_signed
```
