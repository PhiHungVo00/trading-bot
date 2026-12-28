# Strategy Lab — phòng thử chiến lược trên trình duyệt

Màn này chỉ phát lại dữ liệu giá đóng đã có, độc lập với bot watch chạy tiến
về phía trước. **Không đặt lệnh, không chọn ứng viên giao dịch, không gửi tiền
hoặc khóa API.** Có thể chạy khi mất mạng.

## Bắt đầu

Đứng ở thư mục repo trên Windows, Linux hoặc macOS với Python 3.11+:

```sh
python -m tradebot.strategy_lab --port 8767
```

Mở **http://127.0.0.1:8767/lab/** trên chính máy đang chạy lệnh.
Windows có thể bấm đúp `scripts\Open-Strategy-Lab.cmd`, sau đó mở đường dẫn
hiện trong cửa sổ. Nếu port đang dùng, đổi bằng `--port 8768`.
Ctrl+C đóng server. Màn web responsive; đã kiểm qua Chromium với viewport
điện thoại và desktop. Loopback cố ý không truy cập từ một điện thoại khác.
Không mở port ra LAN hay Internet. Muốn dùng qua điện thoại kết nối ghép
đôi, cần tích hợp xác thực của controller riêng; chưa phải kết nối mặc định.

### Ba bước trên màn

1. **Dữ liệu**: chọn Spot hoặc Futures và tập mẫu. Mẫu có ghi rõ dữ liệu tự
   tạo, không phải giá thị trường. Khi chủ máy đã nạp dữ liệu riêng, chọn
   thêm tập đó, thấy nguồn do file khai báo (chưa xác thực), cặp, khung và
   thời gian phủ.
2. **Chiến lược**: đánh dấu các quy tắc cần so sánh, sửa SMA/RSI. Dùng đúng
   registry của repo: Spot gồm mua và giữ, SMA, RSI; Futures gồm trend,
   luôn Long, luôn Short, giữ tiền mặt. Tối đa bốn quy tắc khác nhau; một
   tên xuất hiện một lần. Mỗi quy tắc dùng cùng số nến làm nóng (tự lấy mức
   lớn nhất của các quy tắc đã chọn hoặc đặt cao hơn).
3. **Vốn và chi phí**: nhập vốn ảo, tỷ lệ phân bổ, phí/trượt giá (bps).
   Futures có thêm leverage 1–10x, duy trì ký quỹ và ngưỡng drawdown. Bấm
   **Chạy mô phỏng**. Hệ thống tính mô phỏng từ đầu, không đổi cấu hình của
   bot đang chạy. Xem đường vốn, số lệnh thắng/đóng, phí, funding, thanh lý
   và kết quả ròng ở cùng đơn vị vốn. Tải JSON nếu cần lưu dấu vết.

So sánh Spot và Futures là hai lần chạy riêng vì ngữ nghĩa tín hiệu khác
nhau. Kết quả luôn theo thứ tự quy tắc đã chọn, không xếp hạng. Không có nút
tự chọn chiến lược, tăng leverage, chuyển mô phỏng thành giao dịch thật.
Mỗi ứng viên có một tài khoản ảo độc lập, **không** phải danh mục dùng chung.
Spot thực thi tại giá mở nến sau tín hiệu; Futures dùng chế độ quan sát 0
giây và mốc mở sau hẳn lúc nhận. Tính phí và funding theo engine, giữ vị thế
mở định giá cuối kỳ (không tự đóng để đẹp số). Tỷ lệ thắng nếu chưa đóng
lệnh là null (hiển thị “—”). Đường vốn hiển thị tối đa 250 điểm lấy mẫu
giữ hai đầu; các chỉ số rủi ro tính bằng chuỗi đầy đủ. Ghi chú ít hơn 30
lệnh đóng chỉ là cảnh báo mẫu thưa, không phải phép kiểm định thống kê.

## Nạp dữ liệu cục bộ có sẵn

Chỉ người quản lý máy truyền đường dẫn lúc chạy lệnh. CSV spot cần header
`timestamp,open,high,low,close,volume` và thời gian UTC liên tục đúng khung.
Mỗi tập 2–5.000 nến; CSV tối đa 4 MiB. Futures dùng JSON theo schema của
`tradebot futures fetch` (trade, mark, funding). Không tự tải mạng.

```sh
python -m tradebot.strategy_lab --spot-csv run/btc.csv --spot-symbol BTCUSDT --spot-interval 1h --futures-dataset run/btc-perp.json
```

Có thể chỉ truyền một loại dữ liệu. File được nạp một lần lúc khởi động,
không cấp quyền đọc file qua trình duyệt. Khởi động lại để nạp phiên bản
khác. Mọi báo cáo có digest của tập nến đã nạp và hash cấu hình mỗi chiến
lược; digest không chứng thực sàn.

## Hợp đồng tích hợp dành cho controller

Ba API cục bộ:
- `GET /lab/` (màn web)
- `GET /lab/catalog` (metadata tập dữ liệu, strategy registry, mặc định)
- `POST /lab/backtest` (JSON tối đa 16 KiB, đúng Host và Origin loopback,
  một yêu cầu tính toán tại một thời điểm)

Ví dụ JSON gửi từ trình duyệt cùng origin:

```json
{"dataset":"synthetic-futures","strategies":[
  {"name":"trend","version":1,"parameters":{"fast":8,"slow":24}},
  {"name":"cash","version":1}
],"simulation":{"initial_cash":10000,"leverage":2,"allocation":0.10},"warmup_bars":24}
```

Dataset là các ID đã định trước: `synthetic-spot`, `synthetic-futures`,
`local-spot`, `local-futures` (hai loại local chỉ tồn tại khi đã nạp).
Không nhận URL, path, credential hoặc mã thực thi từ HTTP. JSON sai hoặc
field ngoài schema bị từ chối. Không CORS; CSP khóa script/style; không
có endpoint đặt lệnh. `build_catalog`, `catalog_payload`, `run_lab` là
hàm thuần theo input cục bộ để controller **đã xác thực** dùng trong tương
lai; không mở raw loopback endpoint ra mạng. UI này dùng registry đã có
trên main; không quảng cáo các PR nghiên cứu chưa gộp là tùy chọn có sẵn.

### Giao diện gọn trên điện thoại

Mặc định futures 1x, vốn 10.000, phân bổ 10%, dừng quan sát theo drawdown
10%; mẫu mặc định chỉ để học dùng phần mềm. Bấm **Chạy thử ngay** để dùng
thiết lập đang hiển thị (tóm tắt vốn, đòn bẩy, phân bổ, drawdown).
Tham số riêng từng chiến lược / làm nóng và phí / ký quỹ nằm trong nhóm
có thể mở, tất cả vẫn sửa được. Phân bổ, ký quỹ duy trì và ngưỡng giảm vốn
nhập dạng phần trăm; UI đổi về phân số khi gửi cùng schema API (10% = 0,1).
Kết quả mở thành màn riêng trên mobile: đường vốn trước, các chỉ số chính
rõ ràng, chi tiết chi phí dồn trong mục mở rộng. Thanh dưới **Thiết lập /
Kết quả** là điều hướng nội bộ của Lab, không giả làm lối sang controller
khi chưa ghép đôi. Không mất giá trị đã chọn khi quay lại Thiết lập.

Màn hỗ trợ VI/EN bằng nút ngôn ngữ đầu trang; thay đổi ngôn ngữ giữ nguyên
dữ liệu, checkbox, tham số, vốn, phí và kết quả vừa chạy. Dùng khóa lựa
chọn chung `paperlab.ui.language`. Nhãn, điều hướng, trạng thái dữ liệu,
trợ năng, kết quả và giải thích chiều rủi ro đều đổi ngôn ngữ; đơn vị và
schema JSON không đổi. Kiểm Chromium 320/390/1280 với axe-core cục bộ:
0 vi phạm trong các màn setup và kết quả đã chạy. Kiểm cụ thể bằng
`tests/browser_strategy_lab.py --browser <chromium> --axe <axe.min.js> --out <qa-dir>`.
