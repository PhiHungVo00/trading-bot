# Chạy bot theo cấu hình riêng (chỉ mô phỏng)

**Bắt đầu trong một phút** từ thư mục repo, với Python 3.11 trở lên:

```sh
python -m tradebot.experiment_config list
python -m tradebot experiment validate examples/paper-experiment-futures.json --json
python -m tradebot experiment replay examples/paper-experiment-futures.json --synthetic
python -m tradebot experiment replay examples/paper-experiment-spot.json --synthetic --json
```

Hai file ví dụ dùng 240 nến **giả lập** và không cần mạng. Không nộp tiền, không cần tài khoản, không sinh đơn mua/bán trên sàn. Tham số trong ví dụ dùng để kiểm tra phần mềm, không phải cấu hình khuyến nghị kiếm lời. Các lệnh cũ và định dạng riêng để quản lý chiến lược vẫn chạy độc lập.

## Tùy chỉnh gì ở đâu?

Sao chép file ví dụ trước khi chỉnh. Chạy `validate ... --json` để thấy toàn bộ giá trị đã áp dụng (kể cả mặc định). `--json` của `replay` trả cả lịch sử mô phỏng và đường vốn.

| Mục | Ý nghĩa và giới hạn |
|---|---|
| `market.symbol`, `interval`, `venue` | Cặp, khung nến cố định và nguồn. Ví dụ tổng hợp đóng gói luôn là `synthetic/DEMOUSDT/1h`. CSV spot do người dùng khai `user-csv`. Với JSON futures phải khớp dữ liệu: nguồn `binance-usdm`, `custom` hoặc `synthetic`. |
| `experiment.strategy` | Tên, phiên bản, tham số từ [registry](EXPERIMENT_CONFIG.md); spot: `buy-and-hold/sma/rsi`, futures: `trend/always-long/always-short/cash`. Không nạp plugin hay đoạn Python lạ. |
| `experiment.warmup_bars` | Số nến đóng tối thiểu trước tín hiệu đầu tiên. Không thể thấp hơn mức chỉ báo yêu cầu. Cấu hình không lén rút ngắn warmup khi thiếu dữ liệu. |
| `simulation.initial_cash` | Vốn ảo dương, đơn vị tiền định giá của tập dữ liệu, không tự quy đổi VND. |
| `simulation.allocation` | Tỷ lệ vốn cho một lần mở vị thế, trong (0,1]. |
| `simulation.fee_bps/slippage_bps` | Phí/trượt giá mỗi bên, từ 0 đến dưới 10.000 điểm cơ bản; 5 bps = 0,05%. |
| Spot: `min_notional` | Giá trị tối thiểu cho một giao dịch giả lập; không âm. Không bán khống/đòn bẩy. |
| Futures: `leverage/maintenance_margin/max_drawdown` | Đòn bẩy 1–10; ký quỹ duy trì + phí thoát ước tính phải dưới tỷ lệ ký quỹ ban đầu. `max_drawdown` trong (0,1], dừng theo quan sát, không bảo đảm lỗ không vượt ngưỡng. |
| Futures: `observation_lag_seconds` (cấp gốc) | Tùy chọn chỉ dành cho replay. Bỏ trường: khớp giả định tại giá mở kế tiếp. Có trường, kể cả `0`: mô phỏng thời điểm **nhận** nến, chỉ cho khớp ở lần mở **sau hẳn** lúc nhận. Giá trị từ 0 tới dưới một khung nến, độ chi tiết đến micro-giây. |

Trong spot, tín hiệu 0 giữ vị thế; trong futures, mục tiêu 0 đưa vị thế về trung tính. Không trộn hai ngữ nghĩa. Thứ tự nến, giá đánh dấu, phí funding (futures) và chi phí giả định ảnh hưởng kết quả.

## Phát lại tập dữ liệu riêng

- **Spot**: đổi `venue` thành `user-csv`, ghi đúng cặp và khung thời gian. Chạy `python -m tradebot experiment replay my-spot.json --data bars.csv --json`. CSV phải đúng header `timestamp,open,high,low,close,volume`, thời gian UTC liên tục đúng khung. CLI kiểm nhịp nến nhưng **không xác thực tên cặp, nguồn hoặc việc nến đã đóng** từ CSV; các thông tin đó do người cung cấp dữ liệu chịu trách nhiệm.
- **Futures**: dùng file JSON từ `tradebot futures fetch` hoặc file tương thích; ghi đúng `market` của nó trong manifest. Chạy `python -m tradebot experiment replay my-futures.json --data btc-1h.json --json`. Không tự thay dữ liệu khác nếu lệch nguồn, cặp hay khung. `--synthetic` là lựa chọn rõ ràng, không phải phương án dự phòng khi lỗi.

## Chạy giấy tiến về phía trước

Tạo `my-watch.json` từ ví dụ futures, đổi `market` thành `{"venue":"binance-usdm","symbol":"BTCUSDT","interval":"5m"}`. Để trống hẳn trường độ trễ: đồng hồ lúc **thực nhận** được dùng.

```sh
python -m tradebot experiment watch my-watch.json --db run/my-futures.sqlite --cycles 1 --json
python -m tradebot futures status --db run/my-futures.sqlite --json
python -m tradebot dashboard --futures-db run/my-futures.sqlite --port 8766
```

Bước watch cần truy cập được API dữ liệu công khai, **không** dùng API tài khoản/đặt lệnh. Lần đầu chỉ làm nóng, không khớp hồi tố. Chạy lại cùng lệnh để tiếp tục; `--cycles 10 --every 30` thử tối đa 10 lần, khoảng cách ít nhất 30 giây, không có nghĩa có 10 giao dịch. `--cycles 0` lặp cho tới khi dừng. `--limit` là số nến đọc mỗi lần (2–5.000, không thấp hơn warmup). Khi feed lỗi, xem trạng thái rồi kiểm mạng/dữ liệu, không coi tài khoản ảo đứng yên là lỗi chiến lược. Đổi tham số thực nghiệm thì dùng file DB mới; ledger cũ không trộn cấu hình. Cơ chế dừng/tiếp tục: [Futures watch](FUTURES_WATCH.md). Lệnh watch theo manifest hiện chỉ hỗ trợ futures; replay hỗ trợ cả spot và futures.

## Đối chiếu kết quả

- `strategy_sha256`: chiến lược, phiên bản, tham số và warmup.
- `run_config_sha256`: mã trước + thị trường, rủi ro, vốn, chi phí, độ trễ và phiên bản schema của runner.
- `dataset_sha256`: nến thật sự nạp (bao gồm giá đánh dấu và funding nếu futures); `replay_sha256`: mã cấu hình + loại nguồn + mã dữ liệu. Đây **không** phải chữ ký của sàn hay mã commit. Để tái lập, lưu thêm commit/version phần mềm và cùng phiên bản dữ liệu.
- `result`: giao dịch, đường vốn, chi phí, drawdown. Xem số giao dịch đã đóng trước khi đọc tỷ lệ thắng; nếu không có giao dịch thì tỷ lệ thắng futures là `null`, không phải 100%.

Không có kiểm định ngoài mẫu trong lệnh replay đơn lẻ. Thử nhiều tham số trên cùng giai đoạn có thể dẫn tới quá khớp; xem [quy trình nghiên cứu](RESEARCH.md) và [kiểm tra độ bền](ROBUSTNESS.md). Chế độ front-end và bot thật không bị thay đổi bởi file cấu hình này.
