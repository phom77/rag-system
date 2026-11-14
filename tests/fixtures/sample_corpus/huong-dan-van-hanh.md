# Hướng dẫn vận hành kho tài liệu

Tài liệu này là dữ liệu tổng hợp dùng để kiểm thử. It mixes Vietnamese and English on purpose.

## Giới thiệu

Hệ thống nhận tài liệu Markdown từ một thư mục cục bộ, chuẩn hóa văn bản về dạng Unicode NFC, rồi chia thành các đoạn nhỏ. Mỗi đoạn giữ lại vị trí ký tự, số dòng và tiêu đề bao quanh để có thể trích dẫn ngược về nguồn.

The pipeline is intentionally local. No document text is sent to any remote service during this phase.

## Quy trình nạp tài liệu

### Bước 1: Quét thư mục

Công cụ duyệt đệ quy thư mục gốc, bỏ qua các tệp ẩn và liên kết tượng trưng. Chỉ các tệp có phần mở rộng `.md` hoặc `.markdown` được xử lý. Thứ tự xử lý được sắp xếp theo đường dẫn tương đối để kết quả luôn ổn định giữa các lần chạy.

### Bước 2: Kiểm tra và chuẩn hóa

Mỗi tệp phải là UTF-8 hợp lệ và không vượt quá giới hạn kích thước. Ký tự xuống dòng được thống nhất về LF, ký tự điều khiển bị loại bỏ. Tiếng Việt có thể được mã hóa theo hai cách: dựng sẵn (precomposed) hoặc tổ hợp (decomposed). Sau khi chuẩn hóa NFC, hai cách này cho ra cùng một chuỗi.

### Bước 3: Chia đoạn

The splitter prefers Markdown headings, then paragraphs, then lines, then words. Each passage stays within the configured maximum size, and consecutive passages share a small overlap so that a sentence cut at a boundary still appears in full in one of them.

```bash
# Đây là chú thích trong khối mã, không phải tiêu đề
rag ingest tests/fixtures/sample_corpus --db data/rag.sqlite3
```

## Câu hỏi thường gặp

**Chạy lại có tạo đoạn trùng không?** Không. Nếu nội dung không đổi, tệp được báo là `unchanged` và không có đoạn mới nào được ghi.

**What happens when a file is deleted?** On the next full scan the document is marked as removed and its passages are no longer current.
