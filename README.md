# Bài thực hành A05

Chạy các lệnh PowerShell từ thư mục chứa README này. Trong workspace, đó là thư mục `submissions`.

## Bài 1 — Đối chiếu doanh thu

```powershell
python -B src/audit.py
```

Chương trình đọc `data/input/orders.csv` và ghi ba file trong `data/output/`.

- `clean.csv` chứa 20 đơn hợp lệ.
- `excluded.csv` ghi 30 dòng bị loại, kèm số dòng gốc và lý do.
- `summary.json` ghi tổng doanh thu **9.582.500 VND**. Khách hàng có doanh thu cao nhất là **C02**, với **2.290.000 VND**.

[Báo cáo Bài 1](report_bai1.txt) giải thích chênh lệch so với báo cáo nháp, dữ liệu cần thêm để đánh giá lợi nhuận và phân bổ ngân sách, cùng cách đối chiếu kết quả.

Em kiểm tra số dòng, tính duy nhất của `order_id`, thứ tự ưu tiên của lý do loại bỏ, quy đổi tiền tệ, tổng doanh thu và doanh thu theo từng khách hàng. SQLite tính lại từ `orders.csv` để đối chiếu từng bản ghi với `clean.csv` và `excluded.csv`.

## Bài 2 — Tính thanh toán v1

`checkout()` kiểm tra từng đơn trước khi gọi `calculate_payment()`. Hàm tính tiền dùng phép chia nguyên để làm tròn khoản giảm xuống. Kết quả giữ thứ tự của mảng đầu vào. Phần tử thiếu `id` hoặc không phải đối tượng JSON có `id: null`.

Nếu không đọc được file, tài liệu sai cú pháp JSON hoặc đầu vào không phải mảng, chương trình báo lỗi qua `stderr` và thoát với mã `1`.

### Cách chạy v1

**Đọc từ file JSON**

```powershell
python -B src/checkout_v1.py data/input/sample_v1.json
```

**Đọc từ stdin**

```powershell
Get-Content -Raw data/input/sample_v1.json | python -B src/checkout_v1.py
```

### Kiểm thử và kết quả v1

```powershell
python -B -m unittest discover -s tests -p test_v1.py -v
```

**7/7 kiểm thử thành công.** Bộ test kiểm tra ngưỡng giảm, làm tròn, trần giảm, miễn phí giao hàng, tổng thanh toán và dữ liệu sai. Test CLI chạy cả từ file và stdin, có đơn với số tiền dài 5.000 chữ số để kiểm tra chương trình vẫn xử lý đơn tiếp theo.

Kết quả chạy mẫu được lưu tại `data/output/sample_v1_result.json`. Tổng thanh toán của `S1`, `S2` và `S3` lần lượt là **30.000**, **30.001** và **529.999 VND**.

## Bài 3 — Tính thanh toán v2

Trong v2, `checkout()` kiểm tra thêm `eligible` theo `subtotal` trước khi truyền cả hai giá trị vào `calculate_payment()`. Hàm dùng `eligible` để xét và tính khoản giảm. `subtotal` vẫn dùng để xét miễn phí giao hàng và tính tổng thanh toán.

Ví dụ, với `subtotal = 1.050.000`, `eligible = 600.000` và `shipping = 30.000`, v2 giảm **48.000 VND**, miễn phí giao hàng và trả về tổng **1.002.000 VND**.

### Cách chạy v2

**Đọc từ file JSON**

```powershell
python -B src/checkout_v2.py data/input/sample_v2.json
```

**Đọc từ stdin**

```powershell
Get-Content -Raw data/input/sample_v2.json | python -B src/checkout_v2.py
```

### Kiểm thử và kết quả v2

```powershell
python -B -m unittest discover -s tests -p test_v2.py -v
```

**7/7 kiểm thử thành công.** Bộ test v2 kiểm tra kiểu và khoảng giá trị của `eligible`, ngưỡng giảm, trần giảm và việc dùng `subtotal` để tính phí giao hàng và tổng thanh toán. Test CLI kiểm tra đơn có số nguyên dài 5.000 chữ số trả `INVALID_INPUT` và đơn phía sau vẫn được xử lý khi đọc từ file hoặc stdin. Kiểm thử tương thích xác nhận kết quả v1 và v2 giống nhau trên **65 tổ hợp `subtotal` và `shipping`** khi `eligible = subtotal`.

Kết quả chạy mẫu được lưu tại `data/output/sample_v2_result.json`. Cả ba đơn mẫu đều có `eligible = subtotal` và cho kết quả giống v1.

## Kiểm thử toàn bộ

```powershell
python -B -m unittest discover -s tests -v
```

**24/24 kiểm thử thành công.**

## Giả định/Giới hạn

### Giả định

- File CSV có cấu trúc và tên các cột theo mẫu được cung cấp, sử dụng mã hóa UTF-8, có thể chứa BOM.
- Bài 2 và Bài 3 giả định mỗi đơn có một `id` dạng chuỗi duy nhất trong mảng đầu vào. Nếu có `id` lặp, chương trình vẫn xử lý từng phần tử theo thứ tự đầu vào.

### Xử lý các trường hợp ngoài yêu cầu

- **Bài 1:** Nếu một giá trị số tiền không bị thiếu nhưng không thể chuyển đổi thành số nguyên tại bước kiểm tra tương ứng, chương trình sẽ dừng và thông báo số dòng chứa dữ liệu không hợp lệ. Em lựa chọn cách xử lý này vì đề bài không cung cấp mã lý do loại bỏ tương ứng, nhằm tránh tự đặt thêm quy tắc hoặc âm thầm bỏ qua dữ liệu.

### Giới hạn

- Tỷ giá và các chính sách giảm giá được khai báo dưới dạng hằng số theo yêu cầu đề bài, chưa hỗ trợ cập nhật động.
- Dữ liệu trong Bài 1 cho phép xác định doanh thu nhưng chưa đủ để tính lợi nhuận hoặc đề xuất phương án phân bổ ngân sách tối ưu. Những phân tích này cần thêm thông tin về chi phí, mục tiêu kinh doanh và hiệu quả kỳ vọng của các khoản đầu tư.

## AI Usage

Em tự xây dựng luồng xử lý chung và thiết kế các hàm. Em dùng Codex để viết phần triển khai theo thiết kế đó. Codex cũng hỗ trợ viết kiểm thử và soạn tài liệu.

Em rà soát các đề xuất của AI dựa trên yêu cầu gốc của đề bài, đồng thời cân nhắc tính chính xác, khả năng đọc hiểu và mức độ phức tạp của giải pháp.

Ở Bài 1, em yêu cầu Codex tách phép quy đổi USD sang VND thành hàm riêng `usdToVND()` bên ngoài `cleanOrders()`. Khi xử lý đơn hợp lệ, `cleanOrders()` gọi hàm này cho đơn USD và dùng trực tiếp số tiền của đơn VND.



Trước khi sửa, v1 và v2 dừng xử lý cả mảng JSON khi gặp một đơn có số nguyên quá dài. Em yêu cầu Codex bổ sung cách xử lý để đơn đó trả `INVALID_INPUT` và chương trình tiếp tục xử lý các đơn phía sau. Codex thêm kiểm thử với số dài 5.000 chữ số cho cả đầu vào từ file và stdin.

Đối với Bài 1, em đề xuất sử dụng SQLite để tính toán và đối chiếu kết quả độc lập với chương trình xử lý chính, thay vì chỉ dựa vào kết quả do chương trình tạo ra, sau đó em dùng Codex để thêm test sử dụng SQLite vào bộ test.

Khi sắp xếp lại bài nộp, em mô tả cấu trúc thư mục mong muốn, gồm `src/` cho mã nguồn, `data/input/` và `data/output/` cho dữ liệu, `tests/` cho kiểm thử. Em yêu cầu Codex tái cấu trúc bài nộp theo mô tả đó.

Sau khi điều chỉnh, em dùng Codex để chạy lại bộ kiểm thử tự động, đối chiếu kết quả trên các file mẫu và kiểm tra các hành vi cần được giữ nguyên.

