# Trading Bot · phòng thực hành giao dịch mô phỏng

**Windows · Android · Web:** [Mở Paper Lab, ghép nối và điều khiển bot mô phỏng](docs/PAPER_LAB_APPS.md).

Chế độ spot một tài sản dùng để **kiểm thử chiến lược, giao dịch bằng vốn ảo và xem kết quả**. Không cần API key. Không có chức năng gửi lệnh tiền thật hoặc nạp/rút. Spot không vay hay bán khống. Đây là công cụ nghiên cứu, không phải lời khuyên đầu tư.

**Futures:** chạy `python -m tradebot futures demo` để thử long/short bằng vốn ảo, hoặc xem [hướng dẫn kiểm định futures ngoài mẫu](docs/FUTURES.md) và [kết nối sàn demo](docs/DEMO_EXCHANGE.md). Có thể [theo dõi dữ liệu đang chạy bằng vốn ảo](docs/FUTURES_WATCH.md); mặc định đứng ngoài. [Điều khiển nhiều sổ mô phỏng từ một máy](docs/PAPER_SUPERVISOR.md). Không có bảo đảm lợi nhuận.

## Chạy thử trong một phút

Yêu cầu Python 3.11 trở lên. Tại thư mục repo:

```sh
python -m tradebot demo
python -m tradebot dashboard
```

Mở **http://127.0.0.1:8765/** trên cùng máy để xem đường vốn, chi phí, drawdown và lịch sử khớp lệnh; nhấn Ctrl+C để tắt. Hai lệnh trên dùng 240 cây nến **giả lập**, không cần mạng, không ghi giao dịch vào tài khoản. Dashboard chỉ đọc kết quả backtest, không phải màn điều khiển tài khoản. Có thể cài tiện ích `tradebot` bằng `python -m pip install .` trong môi trường ảo, nhưng không bắt buộc; bản chạy không phụ thuộc gói ngoài thư viện chuẩn.

## Ba luồng độc lập

**1. Backtest dữ liệu của mình.** CSV chứa nến đã đóng, trình tự thời gian tăng dần, cách đều, giờ UTC; không tự vá khoảng trống, không dùng nến chưa hoàn thành. Header chính xác:

```csv
timestamp,open,high,low,close,volume
2026-01-01T00:00:00Z,100,103,99,101,280
2026-01-01T01:00:00Z,101,105,100,104,310
```

```sh
python -m tradebot backtest --csv prices.csv --strategy sma --fast 5 --slow 20
python -m tradebot backtest --csv prices.csv --strategy buy-and-hold --json > benchmark.json
python -m tradebot dashboard --csv prices.csv --strategy rsi --period 14
```

So sánh chiến lược và chuẩn mua-giữ trên **cùng giai đoạn, cùng phí/trượt giá và phân bổ**. Dữ liệu không liên tục theo giờ giao dịch/chia tách cổ phiếu không được tự điều chỉnh; CSV không chứa thời điểm đóng nên người cung cấp chịu trách nhiệm chỉ đưa nến đã hoàn thành. Trả về nến theo thứ tự, không dùng tương lai để ra quyết định.

**2. Ghi sổ giao dịch thử và tiếp tục sau khi tắt.**

```sh
python -m tradebot paper --db run/demo.sqlite
python -m tradebot status --db run/demo.sqlite
python -m tradebot halt --db run/demo.sqlite
python -m tradebot resume --db run/demo.sqlite
python -m tradebot paper --csv prices.csv --symbol EXAMPLE --db run/custom.sqlite
```

`paper` không có `--csv` sẽ mô phỏng bộ nến demo. Cùng một sổ, cùng dữ liệu không được khớp thêm lần nữa. Với CSV chỉ có một nến, truyền thêm `--interval-seconds 3600` nếu chu kỳ là một giờ; chu kỳ này được lưu cùng sổ. Dùng file DB khác nếu đổi tài sản/chiến lược/cấu hình; lệnh dừng ngăn mở vị thế mới, vẫn cho phép tín hiệu thoát vị thế, **không phải lệnh bán**. Tùy chọn `--max-drawdown 0.10` khóa mở vị thế mới khi drawdown đạt 10% theo giá đóng và thử thoát vị thế ở giá mở nến kế; sổ đã chạm ngưỡng không được mở khóa rủi ro bằng `resume`. Đây không phải bảo đảm giới hạn lỗ. Không đưa DB hay dữ liệu tài khoản vào Git.

**3. Dùng OHLCV công khai nếu mạng và khu vực cho phép.**

```sh
python -m tradebot fetch --symbol BTCUSDT --interval 1h --limit 100 --out run/btc-1h.csv
python -m tradebot watch --symbol BTCUSDT --interval 1h --limit 100 --every 60 --cycles 2 --db run/btc-watch.sqlite
```

`watch` chỉ gọi API **dữ liệu** và cập nhật sổ **ảo cục bộ**. Lần đầu chỉ nạp nến cũ để khởi động chỉ báo: vốn giữ nguyên và không ghi lệnh cho quá khứ. Sau đó sổ dùng nến mới nối tiếp để mô phỏng; nếu đứt quãng, bot dừng thay vì khớp qua khoảng trống. Đây là mô phỏng theo giá mở nến, không phải khớp lệnh thời gian thực. Những lần tiếp theo có thể không có nến mới; đây là hành vi bình thường. Bỏ `--cycles` để theo dõi đến khi Ctrl+C. Lỗi mạng/dữ liệu sẽ dừng với mã lỗi; chạy lại với cùng DB tương thích sau khi mạng phục hồi (xem lưu ý sổ cũ dưới đây). Khoảng lấy tối đa 1.000 nến/lần, không tự phân trang, không khả dụng cho mọi tài sản hay khu vực. Nếu mạng/chính sách dịch vụ không cho tải thì dùng CSV hợp lệ, không cần nhập key hay tìm cách lách chặn. Không cài cron, dịch vụ nền hoặc tự triển khai khi khởi chạy một lệnh khác.


**Sổ Spot watch cũ (forward schema v1):** không có thời điểm nhận tín hiệu,
nên bản hỗ trợ receipt (schema v2) không tiếp tục ghi vào đó. Lệnh `watch`
từ chối sổ v1 ngay tại máy, trước khi lấy dữ liệu; lỗi ghi rõ cần giữ sổ cũ
và chọn sổ mới, không tự chuyển đổi, xóa hoặc làm lại kết quả. Dừng tiến trình
watch cũ; giữ nguyên file và sao lưu nhất quán khi SQLite không còn tiến trình
ghi. Có thể xem sổ cũ bằng `python -m tradebot status --db run/btc-watch.sqlite --json`
(`forward_evidence_status=legacy_unverified`) hoặc tạm dừng bằng
`python -m tradebot halt --db run/btc-watch.sqlite`. Chỉ định đúng đường dẫn:
mặc định của status/halt là sổ paper, không phải watch. `resume` chỉ đổi cờ
tạm dừng, không làm sổ v1 đủ điều kiện ghi tiếp. Status đọc snapshot nhưng
cần file cục bộ mở được theo quyền đọc/ghi thông thường; với bản lưu trữ
chỉ đọc, dùng bản sao riêng ở thư mục phù hợp, không sửa bản gốc.

Chỉ khi nguồn và quyền sử dụng dữ liệu ở khu vực của mình đã được xác minh,
và muốn chủ động bắt đầu một phiên riêng, chọn một đường dẫn mới chưa dùng
(ví dụ `--db run/btc-watch-v2.sqlite`). Dữ liệu và tiền ảo của sổ trước
không được chuyển sang phiên mới; không coi đây là tiếp nối bằng chứng.
Bản chương trình cũ chỉ đọc schema v1, không đọc được sổ v2; giữ bản có
hỗ trợ v2 và không hạ schema bằng tay. Sổ replay lịch sử (`paper`) vẫn dùng
schema v1 và không bị thay đổi.

## Mô hình tính toán

| Phần | Quy ước |
|---|---|
| Chiến lược | `buy-and-hold`: mua một lần; `sma`: giao cắt hai đường trung bình (mặc định 5/20); `rsi`: **Cutler RSI**, mua khi phục hồi khỏi quá bán, bán khi rời quá mua (14, 30/70). Tham số là ví dụ giảng giải, không phải khuyến nghị. |
| Quyết định | Chỉ nhìn đến giá đóng của nến hiện tại; bắt đầu khớp ở **giá mở của nến kế tiếp**, đã điều chỉnh trượt giá bất lợi. Tín hiệu nến cuối không được tự khớp vào cùng nến. |
| Giới hạn | Một vị thế long spot, không vay, không cộng dồn; mặc định vốn ảo 10.000 đơn vị tiền định giá, tỷ lệ mỗi lần vào 25% tiền mặt. Giả định có thể khớp tại giá mở; không dùng tổng volume cuối nến để quyết định lệnh ở đầu nến. |
| Chi phí | Mặc định 10 điểm cơ bản phí và 5 điểm trượt giá mỗi lần khớp (100 điểm cơ bản = 1%). Điều chỉnh qua `--fee-bps`, `--slippage-bps`, `--allocation`, `--initial-cash`. |
| Chỉ số | Vốn cuối kỳ = tiền mặt + số lượng × giá đóng cuối; không ép bán vị thế còn mở. `total_return`, `max_drawdown` trong JSON backtest là **tỷ lệ** (0,10 = 10%); các trường `*_pct` trong sổ paper là **phần trăm**. |
| Không mô hình hóa | Khớp một phần, độ sâu sổ lệnh, spread biến thiên, kích thước bước giá/số lượng từng sàn, thuế, chuyển đổi tiền, mất cân đối nguồn dữ liệu. Sổ mô phỏng không dùng độ chính xác quyết toán của một sàn thật. |

Không suy ra hiệu quả ngoài mẫu từ demo hoặc một lần backtest. Khi tự nghiên cứu, cố định quy tắc trước khi thử tập dữ liệu chưa dùng để chỉnh tham số; xem phí, vốn còn mở và mức sụt giảm cùng với lợi nhuận.

## Cấu trúc và kiểm thử

```text
tradebot/data.py       CSV + nến công khai + bộ demo đóng gói
tradebot/models.py     kiểm tra và chuẩn hóa nến OHLCV
tradebot/strategy.py   sinh tín hiệu từ dữ liệu quá khứ
tradebot/backtest.py   mô hình khớp, đường vốn và phí
tradebot/paper.py      sổ SQLite, khôi phục, chống khớp trùng và tạm dừng
tradebot/dashboard.py  web cục bộ chỉ đọc, không dùng CDN
tradebot/cli.py        các lệnh backtest, paper, watch, fetch, dashboard
tradebot/futures_paper.py + futures_feed.py  sổ futures cục bộ và dữ liệu công khai
scripts/run_futures_paper.py  theo dõi futures; ghi nhật ký cục bộ
tests/                kiểm thử đơn vị, tích hợp, CLI và các điều kiện an toàn
```

```sh
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install '.[dev]'
python -m pytest -q
python -m build
```

CI định nghĩa ma trận Python 3.11/3.12/3.13, chạy toàn bộ test offline và kiểm tra wheel khi cài ngoài thư mục source. Dữ liệu công khai là tùy chọn, không phải điều kiện để CI xanh. Xem từng lệnh với `python -m tradebot <lệnh> --help`.

**Tài liệu gốc:** [Spot public market data](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints) · [Market-data-only endpoint](https://developers.binance.com/docs/binance-spot-api-docs/faqs/market_data_only) · [SQLite transaction control](https://docs.python.org/3/library/sqlite3.html#transaction-control).

**Docker:** xem [hướng dẫn build, chạy với volume, và chế độ không mạng](docs/OPERATIONS.md). Dashboard nên mở trực tiếp trên máy chạy bot; không cần công khai cổng.

### Tùy chỉnh chiến lược và vốn ảo

Dùng [manifest thí nghiệm](docs/EXPERIMENT_RUNNER.md) để chọn cặp, khung nến,
chiến lược, warmup, vốn, phí, trượt giá và các giới hạn rủi ro trong một file JSON.
Thử ngay, không cần tài khoản: `python -m tradebot experiment replay examples/paper-experiment-futures.json --synthetic`.

Dùng quy trình nghiên cứu [kiểm định ứng viên offline](docs/CANDIDATE_GATE.md)
để chọn trên tập huấn luyện và xác thực, dùng holdout một lần, và ghi quyết
định duyệt của người dùng vào sổ nghiên cứu riêng.
