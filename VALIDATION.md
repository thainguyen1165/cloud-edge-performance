# Kiểm tra bản bàn giao

Ngày thực hiện: 18/11/2026 (Asia/Bangkok). Python 3.11.7 trên Windows. Kết quả dưới đây là phép đo thật của chương trình mô phỏng localhost, không phải số đo từ Cloud/Edge triển khai thực tế.

## Kiểm thử tự động

Lệnh: `python -m unittest discover -s tests -v`.

**8/8 kiểm thử đạt** trên mã nguồn cuối:

1. TCP phân mảnh, hai frame liên tiếp và tính toàn vẹn payload.
2. Từ chối header có kích thước vượt giới hạn.
3. Phát hiện EOF giữa frame.
4. Thống kê cơ bản và từ chối băng thông không hợp lệ.
5. Tăng độ trễ một chiều làm tăng RTT.
6. Hai client cùng chia sẻ dung lượng, tăng băng thông làm tăng goodput.
7. Tác vụ xử lý vượt deadline không được tính là đạt.
8. Timeout không được ghi nhận là request thành công.

## Bộ so sánh nhanh

Lệnh: `python run.py --mode simulated --kind all --quick --repeats 3 --output results/demo_verified`.

**18 lượt, 216 request đo, không lỗi**. Warmup được ghi riêng và loại khỏi thống kê đo.

| Chỉ số trung bình giữa 3 lượt | Cloud | Edge |
|---|---:|---:|
| RTT ứng dụng (ms) | 37,696 | 6,040 |
| Goodput payload nhận (Mbps) | 7,352 | 18,864 |
| Thời gian phản hồi AI mô phỏng (ms) | 93,597 | 29,252 |
| Tỷ lệ đạt deadline 100 ms (%) | 100 | 100 |

Số liệu thô, độ lệch chuẩn và CI nằm trong `results/demo_verified/`. Mỗi lượt nhanh chỉ có 12 request đo, vì vậy p95/p99 và khoảng tin cậy chỉ mang tính thăm dò. Không dùng các số trên như kết luận tổng quát hoặc số liệu cuối cùng của đồ án.

## Kiểm chứng liên kết nghẽn

Lệnh: `python verify_bottleneck.py --repeats 3 --output results/bottleneck_verified`.

**12 lượt, 576 request đo, không lỗi**. Mỗi kịch bản có 3 lần lặp, mỗi lượt 48 request đo.

| Kịch bản Cloud | Goodput trung bình (Mbps) | Ứng viên ở cả 3 lượt |
|---|---:|---|
| Access 20 Mbps, WAN 8 Mbps | 7,770 | WAN |
| Chỉ tăng access lên 80 Mbps | 7,787 | WAN |
| Chỉ tăng WAN lên 32 Mbps | 18,795 | Access |
| Access 3 Mbps, WAN 20 Mbps | 2,962 | Access |

Tăng access trong cấu hình gốc thay đổi goodput khoảng +0,22%; tăng WAN khoảng +141,90%. Đây là bằng chứng can thiệp phù hợp với WAN giới hạn tốc độ trong cấu hình gốc. Khi WAN được nâng, giới hạn chuyển về access. Ứng viên do log hàng đợi xác định được đối chiếu với cấu hình và phép can thiệp, không chỉ đọc giá trị băng thông nhỏ nhất.

## Phạm vi đã kiểm tra và giới hạn

- Mã chạy mô phỏng không có phụ thuộc ngoài thư viện chuẩn Python.
- Đã tạo CSV, JSON, báo cáo Markdown và các biểu đồ SVG; biểu đồ RTT đã được render và kiểm tra hiển thị.
- Các số liệu bàn giao được tạo sau khi dùng cơ chế định thời độ phân giải cao hơn để giảm sai số thời gian chờ ngắn trên Windows.
- Có kiểm thử hai client chia sẻ liên kết; chưa chạy toàn bộ ma trận `--sweep` trên máy người dùng.
- Chưa chạy ONNX vì chưa có mô hình và dữ liệu thực của người dùng. Adapter này là phần tùy chọn, không được xem là đã xác minh suy luận AI thực tế.
- Không đo loss/jitter ở tầng packet, không mô phỏng congestion control TCP; không có triển khai nhiều máy hoặc dịch vụ Cloud trả phí.
- Các giá trị sẽ thay đổi theo máy, tải nền và lần chạy. Giữ đầy đủ cấu hình, môi trường và số liệu lỗi khi viết báo cáo.
