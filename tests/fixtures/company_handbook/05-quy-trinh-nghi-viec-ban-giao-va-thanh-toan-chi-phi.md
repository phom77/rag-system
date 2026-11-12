# Quy trình Thanh toán Chi phí, Mua sắm và Bàn giao Nghỉ việc

> **Lưu ý dữ liệu thử nghiệm:** Tài liệu giả định về quy trình hành chính – tài chính của **Công ty Cổ phần Công nghệ Sao Mai (Sao Mai Tech JSC)** dùng để kiểm thử khả năng chunking và truy vấn nhiều chủ đề trong một văn bản dài.

## Phần A: Quy trình Tạm ứng và Hoàn ứng Chi phí (Expense Reimbursement)

### 1. Nguyên tắc thanh toán chi phí hợp lệ

Công ty thanh toán các khoản chi phí phát sinh thực tế phục vụ trực tiếp cho hoạt động sản xuất kinh doanh (công tác phí, tiếp khách theo phê duyệt, mua vật tư văn phòng, chi phí tổ chức sự kiện nhóm). Mọi khoản chi vượt mức **2.000.000 VNĐ** bắt buộc phải có **Đề xuất phê duyệt trước (Pre-approval)** trên hệ thống Finance Portal trước khi chi tiêu.

### 2. Hạn mức công tác phí tiêu chuẩn (tham khảo)

| Hạng mục chi phí | Định mức tối đa (trong nước) | Chứng từ bắt buộc |
| --- | --- | --- |
| Vé máy bay / Tàu hỏa | Hạng phổ thông (Economy) | Hóa đơn GTGT điện tử + Cuống vé / Thẻ lên tàu (Boarding Pass) |
| Lưu trú khách sạn | 1.500.000 VNĐ / đêm (TP lớn); 1.000.000 VNĐ / đêm (tỉnh khác) | Hóa đơn GTGT xuất đúng thông tin MST Công ty Sao Mai |
| Phụ cấp ăn uống & di chuyển nội địa (Per Diem) | 400.000 VNĐ / ngày công tác | Bảng kê lịch trình công tác đã được Line Manager xác nhận |
| Tiếp khách đối tác | Theo ngân sách duyệt trước trên đề xuất | Hóa đơn GTGT hợp lệ + Danh sách khách tham dự & mục đích buổi gặp |

### 3. Thời hạn và các bước nộp hồ sơ hoàn ứng

1. **Nộp hồ sơ:** Nhân sự tạo phiếu *Expense Claim* trên Finance Portal kèm ảnh chụp rõ nét hóa đơn/chứng từ trong vòng **07 ngày làm việc** kể từ ngày kết thúc chuyến công tác hoặc ngày phát sinh chi phí (chậm nhất là ngày 25 của tháng hiện tại để kịp kỳ thanh toán).
2. **Kiểm tra chứng từ:** Kế toán thanh toán kiểm tra tính hợp lệ của hóa đơn điện tử (mã số thuế, tên công ty, nội dung hàng hóa dịch vụ, chữ ký số). Nếu thiếu chứng từ hoặc sai thông tin hóa đơn, hồ sơ sẽ bị trả lại để bổ sung trong 03 ngày.
3. **Phê duyệt và chi trả:** Sau khi Line Manager và Kế toán trưởng phê duyệt, khoản hoàn ứng được chuyển khoản trực tiếp vào tài khoản lương của nhân sự vào **ngày 15 và ngày 30 hàng tháng**.
4. **Tạm ứng quá hạn:** Nhân sự chưa hoàn ứng cho đợt tạm ứng trước quá 15 ngày kể từ ngày kết thúc công việc sẽ không được duyệt tạm ứng mới cho đến khi tất toán xong khoản cũ.

## Phần B: Quy trình Đề xuất Mua sắm Thiết bị và Phần mềm (Procurement)

### 4. Phân cấp phê duyệt mua sắm

Nhằm kiểm soát chi phí bản quyền (SaaS/License) và tài sản phần cứng (Laptop, Màn hình, Thiết bị kiểm thử), mọi yêu cầu mua mới hoặc gia hạn phải đi qua quy trình mua sắm tập trung:

- **Dưới 5.000.000 VNĐ:** Line Manager + IT/Admin kiểm tra xem công ty đã có sẵn giấy phép/thiết bị tương đương chưa, sau đó duyệt mua.
- **Từ 5.000.000 đến dưới 30.000.000 VNĐ:** Cần thêm phê duyệt của **Department Head** và **Finance Manager**, kèm tối thiểu **02 báo giá so sánh** (nếu mua từ nhà cung cấp mới).
- **Từ 30.000.000 VNĐ trở lên:** Bắt buộc lấy **03 báo giá độc lập**, thẩm định bảo mật (nếu là phần mềm xử lý dữ liệu công ty) và trình **Ban Giám đốc (CEO/CFO)** phê duyệt trước khi ký hợp đồng.

### 5. Quy định riêng khi đăng ký phần mềm SaaS

- Nghiêm cấm nhân sự tự ý dùng thẻ tín dụng cá nhân đăng ký gói phần mềm tự động gia hạn hàng tháng rồi yêu cầu hoàn ứng dài hạn, trừ khi có xác nhận ngoại lệ của Finance Manager.
- Mọi tài khoản quản trị phần mềm mua bằng ngân sách công ty phải đăng ký bằng email nhóm thuộc tên miền công ty (ví dụ `it-admin@saomaitech.example`) và tích hợp SSO nếu gói dịch vụ hỗ trợ.

## Phần C: Quy trình Nghỉ việc và Bàn giao (Offboarding Process)

### 6. Thời hạn thông báo trước (Notice Period)

Theo quy định của Bộ luật Lao động và hợp đồng đã ký:

- **Nhân sự đang thử việc:** Thông báo trước tối thiểu **03 ngày làm việc** bằng văn bản hoặc email chính thức gửi Line Manager và HRBP.
- **Hợp đồng xác định thời hạn:** Thông báo trước tối thiểu **30 ngày**.
- **Hợp đồng không xác định thời hạn:** Thông báo trước tối thiểu **45 ngày**.
- Với các vị trí quản lý cấp trung/cấp cao hoặc đang nắm giữ đầu mối dự án trọng điểm, Công ty khuyến khích trao đổi sớm với quản lý để có kế hoạch chuyển giao êm đẹp.

### 7. Lộ trình bàn giao công việc (Handover Steps)

Ngay khi đơn xin nghỉ việc được tiếp nhận, Line Manager và nhân sự nghỉ việc thống nhất **Kế hoạch Bàn giao (Handover Checklist)**:

1. **Liệt kê đầu việc (Trước ngày nghỉ 14 ngày):** Lập danh sách đầy đủ các công việc đang thực hiện, công việc định kỳ, tài liệu thiết kế, mật khẩu/tài khoản dịch vụ nhóm (chuyển vào Password Manager chung), và thông tin liên hệ đầu mối đối tác/khách hàng.
2. **Chuyển giao kiến thức (Knowledge Transfer):** Tổ chức tối thiểu 01 – 02 buổi hướng dẫn trực tiếp cho người tiếp nhận và cập nhật đầy đủ tài liệu trên Wiki nội bộ để không có tri thức bị phụ thuộc vào một cá nhân.
3. **Nghiệm thu bàn giao (Trước ngày nghỉ 02 ngày):** Người nhận bàn giao và Line Manager ký xác nhận hoàn tất trên **Biên bản Bàn giao Công việc**.

### 8. Thu hồi tài sản, Khóa tài khoản và Quyết toán

Vào ngày làm việc cuối cùng (**Last Working Day**), nhân sự hoàn tất quy trình thanh lý (Clearance) theo thứ tự sau:

```text
16:00 - 16:30 | Nộp lại Laptop, sạc, màn hình (nếu có), thẻ từ ra vào cho IT/Admin -> Ký Biên bản Thu hồi Tài sản
16:30 - 17:00 | Tham gia Phỏng vấn Nghỉ việc (Exit Interview) bảo mật với HRBP để đóng góp cải thiện môi trường
17:00 - 17:30 | IT thực hiện vô hiệu hóa SSO, Email, VPN, Git, Slack và thu hồi toàn bộ token truy cập hệ thống
```

- **Quyết toán tài chính:** Trong vòng **07 – 14 ngày làm việc** kể từ ngày nghỉ việc hợp lệ (sau khi đã hoàn tất biên bản bàn giao và thanh toán hết các khoản tạm ứng tồn đọng), Bộ phận Tài chính thực hiện chi trả đợt lương cuối cùng kèm tiền phép năm còn dư chưa sử dụng (nếu có theo quy định hiện hành).
- **Hồ sơ Bảo hiểm Xã hội:** Bộ phận HR hoàn tất thủ tục chốt sổ BHXH và gửi trả toàn bộ giấy tờ liên quan cho người lao động trong vòng **14 – 20 ngày làm việc** qua chuyển phát nhanh bảo đảm hoặc trao trực tiếp tại văn phòng.
