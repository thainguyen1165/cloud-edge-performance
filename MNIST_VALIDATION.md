# Kiểm chứng bổ sung AI thật — 18/11/2026

## Chuyển đổi và độ chính xác

- Dùng `C:\Users\nguye\Lab\checkpoints\baseline_cnn.pt`, không huấn luyện lại.
- Xuất ONNX opset 17, graph đã qua `onnx.checker`.
- Dự đoán ONNX và PyTorch trùng nhau trên **128/128 ảnh** kiểm tra.
- Sai số logits tuyệt đối lớn nhất: **0,000005722**; kiểm tra allclose rtol/atol 0,0001 đạt.
- Đánh giá ONNX trên toàn bộ **10.000 ảnh MNIST test: đúng 9.902, accuracy 99,02%**.
- Hash, phiên bản và quy tắc tiền xử lý: `models/manifest.json`.

## Giao tiếp mạng và suy luận

Lệnh: `.venv\Scripts\python.exe run.py --repeats 3 --output results/mnist_verified`.

**6 lượt, 600 yêu cầu đo, không lỗi**; có 30 yêu cầu warmup riêng. Cùng 100 ảnh đo (index 5..104) được dùng lại trên hai kiến trúc và giữa các lần lặp.

| Kiến trúc | Thời gian phản hồi trung bình giữa 3 lượt | Accuracy trên 100 ảnh đã chọn | Tỷ lệ đạt deadline 100 ms |
|---|---:|---:|---:|
| Cloud | 38,755 ms | 100% | 100% |
| Edge | 7,079 ms | 100% | 100% |

Accuracy 100% ở tập con không thay thế 99,02% trên toàn bộ tập test. Đây là suy luận AI thật qua mô hình mạng giả lập trên cùng máy; không phải số đo dịch vụ Cloud thực tế.

## Kiểm thử tự động

10 kiểm thử đã đạt: 8 kiểm thử giao thức/mạng trước đây và 2 kiểm thử MNIST mới. Kiểm thử mới xác nhận chia ảnh giữa client, tách warmup/measure, payload đúng 784 byte, từ chối padding và dự đoán nhận qua TCP trùng với suy luận trực tiếp trên cùng ảnh.

Đã giữ chế độ mô phỏng làm đối chứng. Hướng dẫn mới trong `MNIST_GUIDE.md` thay thế nhận xét “ONNX chưa được kiểm thử” của `VALIDATION.md` cũ. Các bộ kết quả cũ vẫn là phép đo simulated và không được trộn với `mnist_verified`.
