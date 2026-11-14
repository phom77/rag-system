# Quy trình Phát triển Phần mềm và Code Review (SDLC & Engineering Workflow)

> **Lưu ý dữ liệu thử nghiệm:** Tài liệu kỹ thuật giả định của khối Kỹ thuật – **Công ty Cổ phần Công nghệ Sao Mai (Sao Mai Tech JSC)** dùng để kiểm thử khả năng giữ ngữ cảnh heading và tách khối mã của hệ thống RAG.

## 1. Quy trình Quản lý Công việc và Sprint (Agile / Scrum)

Các đội ngũ kỹ thuật vận hành theo chu kỳ **Sprint 02 tuần** (bắt đầu vào sáng Thứ Hai tuần 1 và kết thúc vào chiều Thứ Sáu tuần 2). Mọi yêu cầu tính năng, sửa lỗi hoặc nợ kỹ thuật (Tech Debt) đều phải được ghi nhận thành Ticket trên hệ thống quản lý dự án (Jira/Linear) trước khi viết mã.

### 1.1. Các nghi thức (Ceremonies) bắt buộc

- **Backlog Refinement (Thứ Tư hàng tuần, 60 phút):** Product Manager, Tech Lead và đội ngũ rà soát các User Story cho Sprint tới, làm rõ Acceptance Criteria (tiêu chí nghiệm thu) và ước lượng độ phức tạp (Story Points).
- **Sprint Planning (Sáng Thứ Hai đầu Sprint, 90 phút):** Chốt phạm vi Sprint Backlog dựa trên năng lực thực tế (Velocity) và các ngày nghỉ phép đã đăng ký của thành viên.
- **Daily Standup (Mỗi ngày lúc 09:45, tối đa 15 phút):** Mỗi thành viên cập nhật ngắn gọn 3 điểm: đã hoàn thành gì hôm qua, dự kiến làm gì hôm nay, và có vướng mắc (Blocker) nào cần hỗ trợ không.
- **Sprint Review / Demo (Chiều Thứ Sáu cuối Sprint, 45 phút):** Trình diễn sản phẩm chạy thực tế trên môi trường Staging cho các bên liên quan nghiệm thu.
- **Sprint Retrospective (Ngay sau Demo, 45 phút):** Nhìn lại quy trình làm việc theo mô hình *Start – Stop – Continue* và chọn tối đa 02 hành động cải tiến cụ thể có người chịu trách nhiệm cho Sprint kế tiếp.

## 2. Chiến lược Nhánh Git và Quy ước Commit

### 2.1. Mô hình phân nhánh (Trunk-Based with Short-Lived Feature Branches)

Nhánh `main` luôn ở trạng thái có thể triển khai (deployable) bất kỳ lúc nào. Nghiêm cấm đẩy code trực tiếp (direct push) hoặc force-push lên `main`.

| Tiền tố nhánh | Mục đích sử dụng | Ví dụ |
| --- | --- | --- |
| `feat/` | Phát triển tính năng mới theo Ticket | `feat/PROJ-142-markdown-chunker` |
| `fix/` | Sửa lỗi chức năng trên môi trường dev/staging | `fix/PROJ-158-nfc-normalization` |
| `hotfix/` | Sửa lỗi khẩn cấp đang ảnh hưởng Production | `hotfix/PROJ-190-auth-timeout` |
| `chore/` | Cập nhật phụ thuộc, cấu hình CI, refactor không đổi hành vi | `chore/PROJ-161-upgrade-pytest` |
| `docs/` | Cập nhật tài liệu kỹ thuật, README, ADR | `docs/PROJ-165-api-contract` |

### 2.2. Quy ước Commit Message (Conventional Commits)

Mỗi commit cần gọn, tập trung vào một thay đổi logic và tuân theo định dạng `<type>(<scope>): <subject>`:

```text
# Định dạng chuẩn (tiêu đề tối đa 72 ký tự, dùng động từ nguyên thể tiếng Anh)
feat(ingestion): add unicode NFC normalization for vietnamese text

Normalize decoded markdown bytes with NFC and convert CRLF to LF
before hashing revision IDs so equivalent encodings share one revision.

Refs: PROJ-142
```

## 3. Tiêu chuẩn Pull Request (PR) và Quy trình Code Review

### 3.1. Kích thước và nội dung Pull Request

- Một PR lý tưởng không vượt quá **400 dòng thay đổi** (không tính file lock hoặc fixture sinh tự động). Các thay đổi lớn cần được tách thành chuỗi PR nhỏ, độc lập và không làm gãy nhánh `main` (có thể dùng Feature Flag để ẩn tính năng chưa hoàn chỉnh).
- Tác giả PR phải tự review code của mình trước khi gán người duyệt (Self-review), đảm bảo đã xóa mã gỡ lỗi (`print`, `console.log`), đã viết test cho luồng chính lẫn trường hợp biên, và điền đầy đủ mẫu PR Description (Tóm tắt thay đổi, Link Ticket, Cách kiểm thử, Ảnh chụp màn hình nếu có thay đổi UI).

### 3.2. Cam kết thời gian phản hồi (Review SLA) và Quy tắc Phê duyệt

1. **SLA phản hồi:** Người được gán review (Reviewer) có trách nhiệm phản hồi vòng đầu tiên trong vòng **04 giờ làm việc** đối với PR thường và **30 phút** đối với `hotfix/`.
2. **Điều kiện Merge bắt buộc:**
   - Toàn bộ Pipeline CI (Lint, Typecheck, Unit Test, Integration Test, Security Scan) đạt trạng thái **Passed**.
   - Có ít nhất **01 phê duyệt (Approval)** từ đồng nghiệp cùng nhóm đối với thay đổi thông thường, hoặc **02 phê duyệt** (trong đó có 01 Senior/Tech Lead) đối với thay đổi liên quan đến cơ sở dữ liệu (Database Migration), xác thực (Auth), phân quyền (ACL) hoặc thanh toán.
   - Toàn bộ bình luận phản hồi (Review Threads) đã được giải quyết (Resolved).
3. **Thái độ trong Review:** Phân biệt rõ nhận xét bắt buộc sửa (`[Blocking]`) với gợi ý cải thiện tùy chọn (`[Nit]` hoặc `[Suggestion]`). Không trì hoãn approve chỉ vì sở thích cá nhân về tên biến nếu code đã rõ ràng và tuân thủ linter.

### 3.3. Checklist kiểm tra của Reviewer

- Logic nghiệp vụ có khớp với Acceptance Criteria của Ticket và xử lý đúng các trường hợp lỗi/null/timeout hay không?
- Có nguy cơ rò rỉ dữ liệu nhạy cảm vào log, ngoại lệ (exception message), hoặc commit nhầm secret/API key hay không?
- Các truy vấn cơ sở dữ liệu có sử dụng tham số hóa (parameterized query) để phòng chống SQL Injection và có index phù hợp hay không?
- Thay đổi cấu trúc dữ liệu (Schema Migration) có đảm bảo tương thích ngược khi triển khai không gián đoạn (Zero-downtime Deployment) hay không?

## 4. Quy trình CI/CD, Kiểm thử và Triển khai

### 4.1. Các cổng kiểm tra tự động (Quality Gates)

```yaml
# Ví dụ cấu trúc các bước kiểm tra bắt buộc trên CI trước khi merge
ci_pipeline:
  on_pull_request:
    - ruff_lint_and_format_check
    - static_type_check
    - unit_and_integration_tests_with_coverage_ge_80
    - secret_scanning_and_dependency_audit
  on_merge_to_main:
    - build_immutable_container_image
    - deploy_to_staging_automatically
    - run_smoke_and_e2e_suite
```

### 4.2. Triển khai lên Staging và Production

- **Môi trường Staging:** Tự động triển khai sau mỗi lần merge vào `main`. QA và Product Owner thực hiện nghiệm thu xác nhận tính năng đạt chuẩn trước khi đóng Ticket.
- **Môi trường Production:**
  - Khung giờ triển khai chuẩn là **Thứ Ba và Thứ Năm hàng tuần, từ 10:00 đến 15:00** (tránh triển khai tính năng lớn vào chiều Thứ Sáu hoặc trước ngày nghỉ lễ dài).
  - Áp dụng triển khai từng phần (**Canary Deployment**: 10% lưu lượng trong 15 phút, theo dõi tỷ lệ lỗi HTTP 5xx và độ trễ P95 trước khi mở rộng lên 100%).
  - Bắt buộc có **Rollback Plan** rõ ràng cho mọi đợt phát hành: có thể quay về phiên bản image trước đó trong vòng dưới **05 phút** nếu chỉ số lỗi vượt ngưỡng cảnh báo.

## 5. Xử lý Sự cố Khẩn cấp (Hotfix & Incident Management)

### 5.1. Quy trình Hotfix

Khi phát hiện lỗi nghiêm trọng trên Production (mất dịch vụ, sai lệch dữ liệu tài chính, lỗ hổng bảo mật):

1. Khai báo sự cố trên kênh `#incidents` và chỉ định **Incident Commander (IC)** điều phối xử lý.
2. Tạo nhánh `hotfix/` từ tag đang chạy trên Production, viết test tái hiện lỗi và bản vá tối thiểu.
3. Thực hiện review nhanh (Express Review) bởi Tech Lead hoặc On-call Engineer, chạy đầy đủ CI và triển khai ngay sau khi được IC phê duyệt.
4. Cherry-pick hoặc merge ngược bản vá về nhánh `main` ngay sau khi Production ổn định để tránh lỗi tái xuất hiện ở lần phát hành sau.

### 5.2. Báo cáo Sau sự cố (Blameless Post-mortem)

Trong vòng **48 giờ** sau khi khắc phục hoàn toàn sự cố mức P1 hoặc P2, Incident Commander chủ trì lập tài liệu Post-mortem theo tinh thần **không đổ lỗi cá nhân (Blameless)**: tập trung phân tích dòng thời gian diễn biến (Timeline), nguyên nhân gốc rễ (Root Cause – 5 Whys), những điểm đã làm tốt, và danh sách hành động phòng ngừa (Action Items) có hạn chót cụ thể.
