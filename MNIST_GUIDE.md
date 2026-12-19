# Chạy suy luận MNIST thật trên Cloud và Edge

Đã kèm `models/mnist_cnn.onnx` và 10.000 ảnh/nhãn MNIST test trong `data/mnist/`. Không cần tải hoặc huấn luyện model mới.

## Chạy trên bản dự án đã cập nhật

Mở terminal trong thư mục dự án:

```powershell
.venv\Scripts\python.exe run.py --repeats 3
```

Lệnh chạy 100 ảnh đo + 5 ảnh làm nóng cho mỗi lượt, 3 lượt cho mỗi kiến trúc. Hai kiến trúc sử dụng cùng checkpoint và cùng chỉ số ảnh. Các lần lặp dùng lại cùng ảnh để so sánh biến động thời gian; 3 lần lặp không phải 300 ảnh khác nhau.

Chạy nhanh:

```powershell
.venv\Scripts\python.exe run.py --quick --repeats 1
```

Chạy riêng:

```powershell
.venv\Scripts\python.exe run.py --config configs/edge_mnist.json --kind ai
.venv\Scripts\python.exe run.py --config configs/cloud_mnist.json --kind ai
```

Nếu giải nén ZIP sang máy hoặc thư mục khác, tạo môi trường trước:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-onnx.txt
.venv\Scripts\python.exe run.py --repeats 3
```

## Mô hình và dữ liệu

- Checkpoint nguồn: CNN baseline của dự án FGSM/PGD trong `C:\Users\nguye\Lab`.
- Kiến trúc: Conv 1→32, ReLU, Pool; Conv 32→64, ReLU, Pool; Linear 3136→128→10.
- Ảnh xám 28×28, mỗi yêu cầu đúng **784 byte uint8**, không padding, không JPEG.
- Server chuẩn hóa pixel /255, tạo tensor `[1,1,28,28]`, chạy ONNX Runtime CPU và trả nhãn argmax.
- Nhãn thật chỉ dùng tại Client để đánh giá; không gửi nhãn cho Server.
- Có đúng một worker suy luận và một thread tính toán ONNX theo cấu hình mặc định, để kiểm soát tài nguyên hai kiến trúc.
- Dữ liệu và model được nạp trước khi đo. `processing_ms` bao gồm chuyển dữ liệu sang tensor, suy luận và xử lý kết quả; không bao gồm tải model.
- Phần mạng vẫn là mô phỏng TCP localhost. Model và ảnh là thật; không phải triển khai Cloud ngoài Internet.

`configs/edge.json` và `cloud.json` vẫn là cấu hình mô phỏng xử lý để làm đối chứng. `edge_mnist.json` và `cloud_mnist.json` dùng AI thật. Tên lệnh xác định rõ chế độ, không trộn hai loại kết quả.

## Đọc kết quả

Trong mỗi thư mục chạy:

- `requests.csv`: `sample_index`, `true_label`, `prediction`, `correct`, `ai_mode`, thời gian và deadline.
- `server.csv`: dự đoán và thời gian xử lý tại Server.
- `artifacts.json`: SHA-256 model/dữ liệu và phiên bản thư viện để đối chiếu giữa Cloud/Edge.
- `summary.json`: accuracy trên các ảnh suy luận thành công, số mẫu, latency và thời gian xử lý.
- `summary/runs.csv`, `summary/summary.csv`: accuracy và thời gian từng lượt/tổng hợp.

Accuracy trên 100 ảnh của một lượt có thể khác **99,02%** trên toàn bộ 10.000 ảnh. Không dùng accuracy của tập con để thay thế accuracy toàn tập. Request lỗi vẫn tính không đạt deadline nhưng không được đưa vào mẫu số accuracy của các suy luận thành công.

Ảnh đo bắt đầu sau các ảnh warmup. Với nhiều Client, ảnh được chia xen kẽ theo client_id để không trùng trong cùng lượt. Số ảnh cần dùng không được vượt 10.000.

Trong chế độ AI thật, sweep kích thước payload chỉ áp dụng cho bulk; không thay kích thước ảnh CNN. Sweep thời gian xử lý giả lập cũng bị bỏ qua. Có thể khảo sát tải, số Client và điều kiện liên kết bằng:

```powershell
.venv\Scripts\python.exe run.py --mode mnist --kind ai --sweep --repeats 3
```

## Tái xuất model khi đổi checkpoint

Không cần bước này khi sử dụng model đã kèm. `prepare_mnist.py` cần thêm PyTorch và ONNX trong môi trường xuất. Lệnh đã dùng trên máy này:

```powershell
.venv\Scripts\python.exe -m pip install onnx
.venv\Scripts\python.exe prepare_mnist.py --lab C:/Users/nguye/Lab --torch-site-packages C:/Users/nguye/Lab/.venv/Lib/site-packages
```

Script nạp state_dict với `weights_only=True`, xuất ONNX, kiểm tra graph, đối chiếu 128 ảnh với PyTorch và đánh giá 10.000 ảnh. `models/manifest.json` lưu kết quả, hash nguồn, phiên bản và quy tắc tiền xử lý. Chỉ tương thích checkpoint cùng kiến trúc CNN hiện tại.
