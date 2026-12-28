# Vận hành bot mô phỏng bằng Docker

Chạy các lệnh dưới đây từ thư mục gốc của repo bằng Docker có BuildKit. Image chứa bản cài từ wheel và chạy CLI với UID/GID 10001. Demo, backtest và paper dùng dữ liệu cục bộ. Watch chỉ đọc dữ liệu thị trường công khai để ghi sổ vốn ảo. Các luồng này không cần tài khoản sàn hay khóa API.

## Build và chạy demo

~~~sh
docker build -t paper-spot-tradebot:local .
docker run --rm --network none --read-only paper-spot-tradebot:local demo
~~~

Lần build đầu có thể cần tải image Python và phụ thuộc build. Demo dùng nến giả lập đã đóng gói trong wheel. Có thể thêm `--json` vào cuối lệnh để lấy kết quả dạng JSON.

## Backtest tệp CSV

Dùng tệp `prices.csv` có nến đã đóng và đúng định dạng trong [README](../README.md). Docker gắn riêng tệp này ở chế độ chỉ đọc. Người dùng trong container cần có quyền đọc tệp.

~~~sh
docker run --rm --network none --read-only \
  --mount "type=bind,source=$PWD/prices.csv,target=/input/prices.csv,readonly" \
  paper-spot-tradebot:local backtest --csv /input/prices.csv \
  --strategy sma --fast 5 --slow 20 --json
~~~

## Giữ sổ paper giữa các lần chạy

Docker tự tạo volume có tên `tradebot-state` khi chạy lần đầu. Các container dùng chung volume để giữ SQLite khi thoát. Đọc, tạm dừng hoặc tiếp tục sổ bằng `status`, `halt` hoặc `resume` với cùng đường dẫn DB. Dùng tệp SQLite riêng khi đổi dữ liệu, tài sản hoặc cấu hình.

~~~sh
docker run --rm --network none --read-only \
  --mount type=volume,source=tradebot-state,target=/state \
  paper-spot-tradebot:local paper --db /state/demo.sqlite

docker run --rm --network none --read-only \
  --mount type=volume,source=tradebot-state,target=/state \
  paper-spot-tradebot:local status --db /state/demo.sqlite
~~~

## Paper watch với dữ liệu công khai

Watch cần kết nối mạng đi ra để lấy OHLCV. Ví dụ này chạy hai lần lấy dữ liệu, cách nhau 60 giây. Lần đầu tạo sổ mới chỉ nạp lịch sử để khởi động chỉ báo. Nếu dùng lại sổ, giữ nguyên cấu hình và bảo đảm chuỗi nến nối tiếp. Khi API công khai không truy cập được, dùng `paper` với CSV cục bộ theo README.

~~~sh
docker run --rm --init --read-only \
  --mount type=volume,source=tradebot-state,target=/state \
  paper-spot-tradebot:local watch --symbol BTCUSDT --interval 1h \
  --limit 100 --every 60 --cycles 2 --db /state/btc-watch.sqlite
~~~

## Xem dashboard trên máy chạy bot

Chạy dashboard trực tiếp trên máy có Python 3.11 trở lên để trình duyệt truy cập được địa chỉ loopback của ứng dụng.

~~~sh
python -m tradebot dashboard
~~~

Mở http://127.0.0.1:8765/ trên cùng máy và nhấn Ctrl+C để dừng. Dashboard chỉ đọc kết quả backtest. Giữ địa chỉ loopback và không công bố cổng hay chuyển tiếp dashboard qua proxy.
