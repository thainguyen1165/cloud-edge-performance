# Đánh giá hiệu năng mạng Cloud và Edge bằng Python Socket

Dự án thực nghiệm cho đề tài **Nghiên cứu, đánh giá định lượng và so sánh hiệu năng mạng giữa kiến trúc Cloud Computing và Edge Computing trong ứng dụng trí tuệ nhân tạo thời gian thực**.

## Một file chạy chính: `run.py`

Ba file chạy cũ đã được gộp. Các module trong `src/` giữ nguyên.

```powershell
# Mặc định: so sánh Cloud/Edge bằng MNIST thật
.venv\Scripts\python.exe run.py --repeats 3

# Chạy một cấu hình
.venv\Scripts\python.exe run.py --config configs/edge_mnist.json --kind ai

# Khảo sát toàn bộ kịch bản, dùng MNIST thật cho phép đo AI
.venv\Scripts\python.exe run.py --sweep --repeats 3

# Đối chứng bằng thời gian xử lý AI mô phỏng
.venv\Scripts\python.exe run.py --mode simulated --kind all --repeats 3
```

`--quick` giảm số yêu cầu để kiểm tra nhanh. `--config` chạy đúng một lượt; `--repeats` áp dụng cho bộ so sánh. `--kind` chọn `ai`, `probe`, `bulk` hoặc `all` (all chỉ dùng cho bộ so sánh). Khi không chỉ định kind, mặc định là `ai`, hoặc `all` nếu dùng `--sweep`.

## 1. Chạy nhanh

Yêu cầu Python 3.10 trở lên. Mặc định không cần cài thêm thư viện, không cần GPU, Docker hoặc quyền quản trị. Mở terminal trong thư mục dự án:

```powershell
python run.py --mode simulated --kind all --quick --repeats 3
```

Lệnh chạy 18 lượt: 2 kiến trúc × 3 phép đo × 3 lần lặp. Chế độ `--quick` dùng ít yêu cầu để kiểm tra hoạt động; không dùng làm kết quả cuối cùng của đồ án.

Chạy từng phép đo:

```powershell
python run.py --config configs/edge.json --kind probe
python run.py --config configs/cloud.json --kind bulk
python run.py --config configs/cloud.json --kind ai
```

Chạy toàn bộ kịch bản có lặp, gồm thay đổi tải, kích thước dữ liệu, độ trễ, băng thông, thời gian xử lý và vị trí nghẽn:

```powershell
python run.py --mode simulated --kind all --sweep --repeats 5
```

Thứ tự các lượt được xáo trộn bằng seed 42. Số lần lặp và số yêu cầu cần được lựa chọn lại sau chạy thăm dò; mặc định là cấu hình minh họa, không phải tiêu chuẩn đủ cho mọi nghiên cứu.

Phân tích lại một bộ kết quả:

```powershell
python analyze_results.py results/demo_verified
```

Thư mục đầu ra của từng lần chạy phải mới, chương trình không ghi đè dữ liệu cũ. Nếu có request lỗi, lệnh trả mã thoát 2 sau khi lưu số liệu.

## 2. Mô hình triển khai

```text
Edge:  Client <-> [access] <-> Edge Server
Cloud: Client <-> [access] <-> [wan] <-> Cloud Server
```

Mỗi dấu ngoặc là một relay TCP có bộ mô phỏng liên kết hai chiều. Chương trình tự cấp cổng trống, chỉ bind `127.0.0.1`. Mỗi dịch vụ chạy bằng thread trong một tiến trình trên cùng máy, không phải các máy Cloud/Edge thực tế. Các phép đo timestamp phía nhận dùng chung miền đồng hồ monotonic của host; không chuyển công thức này sang nhiều máy khi chưa xử lý đồng bộ đồng hồ.

Hai kiến trúc dùng cùng mã Client/Server, dữ liệu và tác vụ AI. Cấu hình mặc định:

| Tham số | Edge | Cloud |
|---|---|---|
| Access, một chiều | 2 ms; 20 Mbps | 2 ms; 20 Mbps |
| WAN, một chiều | Không có | 15 ms; 8 Mbps |
| Xử lý AI mô phỏng | 10 ms | 10 ms |
| Payload AI/bulk | 32 KiB | 32 KiB |
| Ngưỡng đáp ứng | 100 ms | 100 ms |

Đây là **giả định thí nghiệm**, không phải số liệu điển hình hoặc khẳng định rằng mọi Edge đều nhanh hơn mọi Cloud.

## 3. Cấu trúc và thứ tự đọc code

1. `src/protocol.py`: header JSON có tiền tố độ dài, payload nhị phân, đọc đủ dữ liệu qua nhiều `recv()`.
2. `src/server.py`, `src/client.py`: TCP persistent, echo, truyền dữ liệu theo cửa sổ, kiểm tra SHA-256, ghi lỗi.
3. `src/link.py`, `src/relay.py`: hàng đợi, serialization, propagation và chuyển tiếp hai chiều.
4. `src/ai_task.py`: tác vụ AI mô phỏng hoặc ONNX tùy chọn.
5. `run.py`: dựng topology, làm nóng, đo, đóng socket và lưu kết quả.
6. `run.py`: tạo các kịch bản, chạy lặp và xáo trộn thứ tự.
7. `src/metrics.py`, `analyze_results.py`: thống kê, so sánh, CSV và biểu đồ SVG.

Code có chú thích tiếng Việt không dấu để dễ đọc trên terminal.

## 4. Ba phép đo khác nhau

### `probe`: RTT ứng dụng

Client gửi payload 32 byte; Server echo lại, không thực hiện suy luận AI. Client đo bằng `perf_counter_ns()` từ trước `sendall()` đến khi nhận đủ phản hồi. Một request đang chờ trên mỗi client. Kết quả gồm overhead Socket, đóng khung, Python và hệ điều hành; **không phải ICMP ping hay RTT TCP thuần**. TCP handshake nằm ngoài phép đo.

### `bulk`: thông lượng dữ liệu hữu ích tại phía nhận

Client gửi nhiều frame đang chờ đồng thời, Server trả ACK nhỏ có checksum. `window` giới hạn số frame chưa được phản hồi, giúp tránh đo kiểu gửi một gói rồi chờ một RTT.

```text
Goodput (Mbps) = tổng byte payload nhận tại Server × 8 / thời gian truyền / 1.000.000
Thời gian truyền = nhận xong payload cuối tại Server - bắt đầu gửi request đầu tiên
```

Phép đo tính cả thời gian điền đường truyền, loại warmup; đây là goodput của **một đợt truyền hữu hạn**, không phải thông lượng steady-state. Tăng số request/thời lượng và cửa sổ để giảm ảnh hưởng khởi động. Chỉ số bị ảnh hưởng bởi cửa sổ ứng dụng và đường ACK.

`framed_mbps` trong thống kê liên kết tính cả header giao thức tự định nghĩa, **không gồm header TCP/IP/Ethernet**. Không gọi chỉ số này là thông lượng vật lý trên card mạng. Báo cáo Throughput phải nêu rõ lớp đo và quy ước; dự án tập trung payload Goodput.

### `ai`: thời gian phản hồi và đáp ứng deadline

Đo từ trước khi gửi dữ liệu đến nhận đủ kết quả. Có truyền, xếp hàng, xử lý và đường về. `rate_rps` là tốc độ mục tiêu **trên mỗi client**; tổng tải mục tiêu bằng clients × rate_rps. Cửa sổ hữu hạn có thể khiến bộ tạo tải gửi chậm khi quá tải.

- `latency_ms`: từ lúc thực sự bắt đầu gửi.
- `generator_wait_ms`: độ trễ trước gửi so với lịch mục tiêu.
- `scheduled_latency_ms`: từ thời điểm dự kiến phát sinh yêu cầu; bằng thời gian chờ bộ tạo tải cộng latency.
- `deadline_met`: dùng `scheduled_latency_ms`, tránh che giấu việc client không phát tải kịp.
- Deadline success = số yêu cầu hợp lệ hoàn thành trong ngưỡng / **tất cả yêu cầu dự kiến**. Lỗi, timeout và chưa gửi được đều tính không đạt.
- `timeout_s` là timeout thao tác Socket/không nhận được dữ liệu, không phải deadline thời gian thực hay thời hạn tuyệt đối riêng cho mỗi request.

## 5. Mô phỏng liên kết và giới hạn

Từng hướng truyền có hàng đợi chung giữa các client và một bộ phát dùng chung. Thời gian serialization mục tiêu = số byte frame × 8 / băng thông. Sau serialization, frame được giao khi đã hết độ trễ một chiều. Propagation được xử lý riêng để nhiều frame có thể đang lan truyền cùng lúc. Hai chiều có dung lượng riêng (full-duplex).

Đây là **store-and-forward ở cấp thông điệp ứng dụng**, không phải mô phỏng từng packet IP. Thông điệp lớn được nhận đầy đủ ở mỗi relay trước khi đưa vào hàng đợi. `queue_frames` giới hạn hàng đợi bằng số thông điệp, không phải byte; khi đầy sẽ backpressure qua TCP. Buffer TCP của hệ điều hành và hàng đợi frame đang lan truyền không được tính vào giới hạn này. Không có cơ chế cố ý làm rơi packet, retransmission mô phỏng, jitter ngẫu nhiên hoặc cross-traffic độc lập. Nhiều Client chia sẻ băng thông tạo tải cạnh tranh.

`sleep()` và việc lập lịch thread có sai số, đặc biệt ở thời gian rất nhỏ/băng thông rất cao. Log lưu cả serialization mục tiêu và thực tế để kiểm tra. Không xem các số đo là kết quả hạ tầng Internet thực.

## 6. Bottleneck Link

`links.csv` ghi từng frame, hướng truyền, thời gian chờ và thời gian phát. Summary tính tỷ lệ bận danh định trên cửa sổ phát và hàng đợi p95. Với phép đo bulk, liên kết có queue p95 cao nhất trong nhóm tỷ lệ bận >= 0,5 và queue p95 >= 1 ms được gắn **ứng viên**. Đây là heuristic có ngưỡng minh họa, không phải bộ suy luận tổng quát hoặc kết luận đã được chứng minh.

Chạy `--sweep` để tăng riêng từng liên kết lên 4 lần. Xem `summary/bottleneck_interventions.csv`: tăng liên kết nào làm goodput cải thiện rõ là bằng chứng can thiệp. Đọc cùng độ biến động/CI trong `summary.csv`; không kết luận từ chênh lệch nhỏ một lượt đo. Kịch bản Cloud `move_bottleneck_access` đổi access xuống 3 Mbps, WAN lên 20 Mbps để kiểm tra ứng viên có thay đổi hay không.

Hoặc chỉ chạy nhóm kiểm chứng nghẽn (4 kịch bản × 3 lần lặp):

```powershell
python verify_bottleneck.py --repeats 3
```

Trong AI mode, xem thêm `server_queue_ms` và `processing_ms` để phân biệt thời gian chờ xử lý với thời gian chờ liên kết. Không tự kết luận nghẽn mạng từ thời gian phản hồi AI cao.

## 7. AI mô phỏng và AI thật

Đã bổ sung CNN ONNX từ checkpoint baseline của dự án FGSM/PGD và bộ ảnh MNIST test thật. Xem **[MNIST_GUIDE.md](MNIST_GUIDE.md)** để chạy và giải thích kết quả.

```powershell
.venv\Scripts\python.exe run.py --repeats 3
```

Lệnh này dùng `configs/cloud_mnist.json` và `configs/edge_mnist.json`, gửi ảnh 784 byte, chạy suy luận thật và lưu nhãn dự đoán. Model ONNX đạt 99,02% trên 10.000 ảnh test; xem `models/manifest.json`. Cấu hình `cloud.json`, `edge.json` và lệnh `run.py --mode simulated` vẫn dùng thời gian xử lý mô phỏng làm đối chứng.

## 8. File kết quả và cách đọc

Trong `results/<suite>/raw/<run>/`:

| File | Nội dung |
|---|---|
| `config.json` | Toàn bộ cấu hình đã chạy |
| `environment.json` | Python, hệ điều hành, đồng hồ, thời gian UTC |
| `requests.csv` | Mỗi yêu cầu, warmup/measure, trạng thái, latency, deadline |
| `server.csv` | Thời điểm nhận payload, hàng đợi xử lý, thời gian AI |
| `links.csv` | Từng frame qua từng liên kết và từng chiều |
| `summary.json` | Thống kê một lượt, goodput và ứng viên nghẽn |

Trong `results/<suite>/summary/`:

- `runs.csv`: một dòng mỗi lượt, có số lỗi.
- `summary.csv`: trung bình và độ lệch chuẩn giữa các lượt; bootstrap CI 95% của trung bình khi có >= 3 lượt. Ba lượt chỉ cho ước lượng thăm dò.
- `cloud_edge_comparison.csv`: chênh lệch tuyệt đối và `(Edge-Cloud)/Cloud × 100%`. Với latency, số âm là giảm; với goodput, số dương là tăng. Chênh lệch deadline tuyệt đối là **điểm phần trăm**.
- `bottleneck_interventions.csv`: ảnh hưởng của tăng từng liên kết; có dữ liệu khi chạy sweep.

`figures/` chứa biểu đồ SVG mở được bằng trình duyệt. `REPORT.md` tóm tắt kết quả. Các phân vị tính trên request thành công; trung bình p95 giữa các lượt không phải p95 gộp tất cả request. Thất bại luôn phải được đọc cùng thống kê độ trễ.

## 9. Kiểm thử

```powershell
python -m unittest discover -s tests -v
```

Kiểm thử bao gồm TCP phân mảnh/gộp frame, header lỗi, đóng kết nối giữa chừng, thống kê, tăng delay làm tăng RTT, chia sẻ băng thông giữa client, cải thiện khi nâng băng thông, tác vụ AI vượt deadline và không tính timeout là thành công. Các kiểm thử cần cho phép TCP loopback trên máy.

## 10. Ánh xạ báo cáo

- Chương 3: topology/config, protocol, relay/link, client/server, các phép đo và run.py.
- Chương 4.2: `probe`, RTT và các phân vị.
- Chương 4.3: `bulk`, payload Goodput và kịch bản thay kích thước/tải/băng thông.
- Chương 4.4: log liên kết, ứng viên và sweep can thiệp.
- Chương 4.5: `ai`, thời gian toàn trình và tỷ lệ đạt deadline.
- Chương 4.6: thống kê giữa lượt, kiểm soát biến, sai số và giới hạn mô phỏng.

Tài liệu API chính thức: [Python Socket](https://docs.python.org/3/library/socket.html), [Python time](https://docs.python.org/3/library/time.html). Xem `VALIDATION.md` để biết các phần thực sự đã được chạy kiểm tra trong bản bàn giao.
