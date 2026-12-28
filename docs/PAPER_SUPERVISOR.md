# Điều khiển nhiều phiên futures mô phỏng

Đây là công cụ quan sát cho **tiền ảo trên máy của bạn**, không phải tài khoản sàn.
Mỗi thị trường có sổ SQLite và khoản vốn **riêng**. Đặt 10.000 USDT và hai mã sẽ tạo
hai sổ 10.000 USDT; đây **không** phải danh mục có cùng một ví. Không có API key
hay thao tác gửi lệnh. Lợi nhuận mô phỏng không bảo đảm kết quả thực.

## Bắt đầu trên Windows / Linux / macOS

Cài repo bằng Python 3.11+ (`python -m pip install .`). Mở hai cửa sổ terminal
trên máy giữ dữ liệu; với Windows có thể dùng PowerShell trong cùng một thư mục.
Dùng đường dẫn tuyệt đối cho `--root` nếu hai terminal mở từ nơi khác nhau.

    python -m tradebot.paper_supervisor --root run/paper init
    python -m tradebot.paper_supervisor --root run/paper run

Ở cửa sổ 2:

    python -m tradebot.paper_supervisor --root run/paper status
    python -m tradebot.paper_supervisor --root run/paper start
    python -m tradebot.paper_supervisor --root run/paper stop

`init` tạo phiên đang tạm dừng; `run` mở worker foreground, không tự bật quan sát.
`start` cho phép đọc các nến futures công khai đã đóng và tính tiền ảo. `stop` tạm
dừng quan sát cho mọi mã, **không đóng vị thế, hủy tín hiệu cũ hoặc giả lập bán
ngay**. Một truy vấn mạng đã gửi có thể hoàn tất nhưng không được ghi sổ nếu phiên
đã tạm dừng trong lúc chờ. Xem từng sổ bằng dashboard hoặc lệnh:

    python -m tradebot futures status --db run/paper/BTCUSDT.sqlite --json
    python -m tradebot dashboard --futures-db run/paper/BTCUSDT.sqlite

Sổ thị trường chỉ xuất hiện sau lần đầu nguồn dữ liệu hợp lệ. `status` của supervisor
hoạt động ngay sau `init`. Worker này không cung cấp máy chủ HTTP hay điều khiển từ
xa. Không mở dịch vụ chưa xác thực ra Internet hoặc chia sẻ trực tiếp tệp SQLite.

## Tùy chỉnh

Tạo `session.json` bằng ví dụ sau. Đưa vào lúc khởi tạo:
`python -m tradebot.paper_supervisor --root run/experiment-2 init --config session.json`.

```json
{
  "markets": ["BTCUSDT", "ETHUSDT"], "interval": "5m", "strategy": "trend",
  "fast": 8, "slow": 24, "initial_cash": 10000, "leverage": 1, "allocation": 0.1,
  "fee_bps": 5, "slippage_bps": 5, "maintenance_margin": 0.005,
  "max_drawdown": 0.1, "lookback": 120, "poll_seconds": 30, "event_limit": 200
}
```

Trước **lần bấm start đầu tiên**, có thể đổi cấu hình dù worker đang chờ:
`python -m tradebot.paper_supervisor --root run/experiment-2 configure --config session.json`.
Thay toàn bộ bộ cài đặt; trường bị bỏ sẽ trở về mặc định. Sau lần chạy đầu, bot từ
chối đổi luật của sổ cũ ngay cả khi tạm dừng.

Các trường không bắt buộc. Mặc định chiến lược `cash` (chỉ quan sát). Cho phép
`cash`, `trend`, `always-long`, `always-short`; hai cái cuối là đối chứng.
Hỗ trợ 1–8 mã USDT, 2–500 nến/lookback, chu kỳ thăm dò ≥5 và ≤3600 giây mỗi mã,
10–2000 sự kiện gần nhất. Khoảng nến cố định theo feed futures; không hỗ trợ 1 giây.
`allocation`, `max_drawdown` là tỷ lệ, phí và trượt giá là điểm cơ bản mỗi chiều.
Đòn bẩy 1–10 chỉ được áp vào mô phỏng. Ngưỡng sụt giảm không bảo đảm giới hạn
tổn thất. Cấu hình cố định cho cả thí nghiệm; muốn thay tiền, mã, chiến lược hay
rủi ro, khởi tạo một thư mục mới, không đổi kỳ vọng của sổ cũ.

## Tình trạng, lỗi và khôi phục

- `enabled` là **yêu cầu** chạy. `worker` là lần quan sát worker gần nhất:
  `offline`, `idle`, `polling` hoặc `stale` nếu heartbeat quá 90 giây. Heartbeat
  không chứng minh giá đang mới hay lệnh đã khớp. `markets[].updated` là lần thử,
  không nhất thiết là lúc nhận giá hợp lệ. Xem sổ để lấy thời gian nến mới nhất.
- `warming`: khởi tạo chỉ báo, không giao dịch ngược về quá khứ. `unchanged`: chưa có
  nến mới. `error`/`backoff`/`stale`: không ghi sổ, tôn trọng thời gian chờ rồi thử
  lại. Dữ liệu thiếu, thay đổi quá khứ, nguồn từ chối, hoặc sổ không khớp: đánh dấu
  `blocked` riêng mã đó; stop/start hoặc restart không gỡ chặn hay tự bỏ qua lịch sử.
  Kiểm điều kiện nhà cung cấp hoặc lưu bản sao và điều tra dữ liệu. Nếu cần thí nghiệm
  khác, sử dụng nguồn được phép và sổ mới; không xóa/sửa sổ để lách kiểm tra.
- Nhật ký trạng thái có giới hạn; **lịch sử tài chính SQLite** giữ nguyên để đối
  chiếu. Các mã thăm dò tuần tự, không đảm bảo cùng timestamp hay phản ứng trong mili giây.
- Ctrl+C dừng worker; yêu cầu `enabled` vẫn lưu. Khởi động lại bằng `run`, xác
  minh phần dữ liệu chồng lấn với sổ, không tạo worker thứ hai chung thư mục.
  Nếu muốn lần sau vẫn tạm dừng, gửi `stop` trước. `run --cycles N` giới hạn số
  lượt kiểm lịch, không tương đương N giao dịch hoặc N lần lấy giá. Dùng ổ cục bộ,
  không dùng NFS/thư mục đồng bộ đám mây cho tệp khóa.
