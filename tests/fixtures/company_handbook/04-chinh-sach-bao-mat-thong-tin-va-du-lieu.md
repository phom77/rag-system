# Chính sách Bảo mật Thông tin và An toàn Dữ liệu (Information Security Policy)

> **Lưu ý dữ liệu thử nghiệm:** Chính sách bảo mật giả định của **Công ty Cổ phần Công nghệ Sao Mai (Sao Mai Tech JSC)** dùng cho mục đích kiểm thử phân đoạn tài liệu dài. Không sử dụng các cấu hình hay địa chỉ mẫu trong tài liệu này cho hệ thống thật.

## 1. Mục tiêu và Nguyên tắc Cốt lõi

Chính sách này quy định các yêu cầu bắt buộc nhằm bảo vệ tính **Bí mật (Confidentiality)**, **Toàn vẹn (Integrity)** và **Sẵn sàng (Availability)** của tài sản thông tin thuộc Công ty, đối tác và khách hàng. Mọi nhân sự, bất kể cấp bậc, đều có trách nhiệm tuân thủ nguyên tắc **Phòng vệ theo chiều sâu (Defense in Depth)** và **Quyền hạn tối thiểu (Least Privilege)**.

## 2. Phân loại Dữ liệu và Quy tắc Xử lý

Tất cả tài liệu, tệp tin, cơ sở dữ liệu và thông tin trao đổi nội bộ được chia thành **04 cấp độ bảo mật**:

| Cấp độ | Định nghĩa & Ví dụ | Quy tắc lưu trữ và chia sẻ |
| --- | --- | --- |
| **1. Public (Công khai)** | Thông cáo báo chí, bài viết blog kỹ thuật đã duyệt, tài liệu tiếp thị công khai | Được phép chia sẻ tự do ra bên ngoài qua kênh chính thức |
| **2. Internal (Nội bộ)** | Sổ tay nhân viên, quy trình vận hành chuẩn, lịch họp nội bộ, tài liệu đào tạo chung | Chỉ lưu trên kho lưu trữ được công ty cấp phép (Google Workspace/Wiki nội bộ); không đăng công khai |
| **3. Confidential (Mật)** | Hợp đồng khách hàng, báo cáo tài chính chưa công bố, mã nguồn sản phẩm, kiến trúc hạ tầng | Bắt buộc mã hóa khi lưu trữ và truyền tải; chỉ chia sẻ theo đúng phạm vi dự án (Need-to-Know) |
| **4. Restricted (Tối mật)** | Dữ liệu cá nhân nhạy cảm (PII) của khách hàng/nhân sự, khóa bí mật (Secrets/Private Keys), thông tin thẻ thanh toán | Cấm tuyệt đối sao chép về máy cá nhân không quản lý; truy cập phải qua môi trường bảo mật có ghi nhật ký kiểm toán (Audit Log) |

### 2.1. Quy định riêng đối với dữ liệu PII và dữ liệu khách hàng

- Không sử dụng dữ liệu thật (Production Database Dump) chứa thông tin cá nhân khách hàng cho môi trường phát triển cục bộ (Local) hoặc Staging. Môi trường thử nghiệm bắt buộc phải dùng **dữ liệu tổng hợp (Synthetic Data)** hoặc dữ liệu đã được ẩn danh hóa (Anonymized/Masked) theo quy trình được Security Lead phê duyệt.
- Mọi tệp dữ liệu chứa PII tải về phục vụ đối soát hợp lệ (ví dụ: bảng lương của bộ phận Finance/HR) phải được lưu trong thư mục mã hóa, đặt mật khẩu bảo vệ khi gửi qua kênh được phép và xóa vĩnh viễn ngay sau khi hoàn tất xử lý.

## 3. Quản lý Định danh, Mật khẩu và Phân quyền Truy cập

### 3.1. Tiêu chuẩn xác thực

- **Single Sign-On (SSO) & MFA:** Tất cả tài khoản công việc (Email, Git, Cloud Console, Jira, VPN) bắt buộc kích hoạt xác thực đa yếu tố (**MFA**) bằng ứng dụng Authenticator hoặc khóa bảo mật phần cứng (Security Key). Không sử dụng SMS OTP cho tài khoản quản trị hệ thống.
- **Mật khẩu mạnh:** Độ dài tối thiểu **14 ký tự**, không dùng lại mật khẩu giữa các dịch vụ và không dùng thông tin dễ đoán. Toàn bộ nhân sự sử dụng **Password Manager** do công ty cấp phép để tạo và lưu trữ mật khẩu.

### 3.2. Nguyên tắc cấp và thu hồi quyền (Access Lifecycle)

1. Quyền truy cập được cấp theo vai trò công việc (**RBAC**), không cấp quyền `Admin` hoặc `Owner` mặc định nếu công việc chỉ cần quyền đọc (`Viewer`) hoặc chỉnh sửa thông thường (`Editor`).
2. Các quyền tạm thời (Elevated Access / Break-glass Access) để xử lý sự cố Production tự động hết hạn sau tối đa **04 giờ** và mọi thao tác đều được ghi log.
3. Định kỳ **hàng quý (Quarterly Access Review)**, IT và Trưởng bộ phận rà soát toàn bộ danh sách quyền truy cập để thu hồi kịp thời các quyền không còn phù hợp do chuyển bộ phận hoặc kết thúc dự án.

## 4. An toàn Thiết bị Đầu cuối và Mạng Làm việc

### 4.1. Cấu hình bảo mật bắt buộc trên Laptop công ty

- Bật mã hóa toàn bộ ổ đĩa (**FileVault** trên macOS, **BitLocker** trên Windows, **LUKS** trên Linux).
- Thiết lập tự động khóa màn hình (Auto-lock) sau tối đa **05 phút** không tương tác. Luôn nhấn phím tắt khóa màn hình (`Ctrl+Cmd+Q` / `Win+L`) mỗi khi rời khỏi chỗ ngồi dù chỉ vài phút.
- Cài đặt và duy trì bản cập nhật hệ điều hành, trình duyệt và phần mềm chống mã độc (EDR) theo chính sách tự động của IT. Nghiêm cấm tự ý tắt tường lửa hoặc gỡ bỏ công cụ giám sát bảo mật của công ty.

### 4.2. Làm việc từ xa và sử dụng mạng công cộng

- Khi kết nối Wi-Fi công cộng (quán cà phê, sân bay, khách sạn), bắt buộc bật **VPN công ty** trước khi truy cập bất kỳ tài nguyên nội bộ nào.
- Tuyệt đối **không sử dụng USB cá nhân** chưa rõ nguồn gốc cắm vào máy tính công ty và không dùng máy tính công ty để cài đặt phần mềm bẻ khóa (cracked software) hoặc tiện ích trình duyệt không được kiểm duyệt.

## 5. Quy định Sử dụng Công cụ AI / LLM và Bảo vệ Mã nguồn

### 5.1. Nguyên tắc sử dụng dịch vụ AI bên ngoài

Trong quá trình làm việc, nhân sự chỉ được phép sử dụng các công cụ AI/LLM nằm trong danh sách được công ty phê duyệt và có thỏa thuận không dùng dữ liệu đầu vào để huấn luyện mô hình (Zero Data Retention / Enterprise Plan).

- **CẤM TUYỆT ĐỐI** dán mã nguồn độc quyền (mức Confidential), thông tin khách hàng (PII), mật khẩu, API key, khóa bí mật hoặc nội dung hợp đồng vào các công cụ AI công cộng miễn phí hoặc tài khoản cá nhân.
- Mã nguồn hoặc tài liệu do AI hỗ trợ tạo ra phải được con người kiểm tra kỹ về logic, bản quyền và lỗ hổng bảo mật trước khi đưa vào kho mã nguồn hoặc gửi cho khách hàng.

### 5.2. Bảo vệ Bí mật Hệ thống (Secrets Management)

- Không bao giờ lưu cứng (hardcode) API Key, Database Password, Token, hoặc Private Key trong mã nguồn, tệp cấu hình `.env` được commit lên Git, hay trong tài liệu hướng dẫn.
- Sử dụng biến môi trường cục bộ cho phát triển và dịch vụ **Secrets Manager** tập trung cho môi trường Staging/Production. Nếu phát hiện lỡ commit secret lên Git, phải lập tức thu hồi/xoay vòng (Rotate) secret đó ngay lập tức trước khi xóa lịch sử commit.

## 6. Quy trình Ứng phó Sự cố Bảo mật (Incident Response)

### 6.1. Dấu hiệu cần báo cáo ngay

Nhân sự phải báo cáo ngay khi phát hiện hoặc nghi ngờ bất kỳ tình huống nào sau đây:

- Mất laptop, điện thoại có cài đặt ứng dụng công ty, hoặc mất thẻ từ ra vào văn phòng.
- Nhận được email lừa đảo (Phishing), cuộc gọi giả mạo yêu cầu cung cấp mã OTP/mật khẩu, hoặc lỡ nhấp vào liên kết đáng ngờ.
- Phát hiện tài khoản có lượt đăng nhập lạ từ vị trí/thiết bị không phải của mình.
- Nghi ngờ rò rỉ dữ liệu khách hàng, cấu hình nhầm bucket lưu trữ sang chế độ công khai (Public), hoặc lộ API Key.

### 6.2. Các bước xử lý và thời hạn báo cáo

1. **Trong vòng 15 phút (Ngăn chặn ban đầu):** Ngắt kết nối mạng của thiết bị nếu nghi nhiễm mã độc (không tắt nguồn đột ngột để giữ bằng chứng bộ nhớ nếu IT yêu cầu), đổi mật khẩu tài khoản nghi bị lộ, hoặc thu hồi token.
2. **Trong vòng 30 phút (Báo cáo chính thức):** Thông báo khẩn cho **Security Team** qua kênh `#security-incidents`, email `security@saomaitech.example`, hoặc số đường dây nóng nội bộ của IT Security.
3. **Phối hợp điều tra:** Không tự ý xóa nhật ký hệ thống (logs) hoặc tự ý thông báo ra bên ngoài/khách hàng khi chưa có đánh giá và ủy quyền chính thức từ Ban Giám đốc và Incident Commander.
4. **Khắc phục và rút kinh nghiệm:** Thực hiện vá lỗ hổng, xoay vòng toàn bộ khóa liên quan, đánh giá phạm vi ảnh hưởng theo quy định pháp luật và hoàn tất báo cáo bài học kinh nghiệm trong vòng 72 giờ.
