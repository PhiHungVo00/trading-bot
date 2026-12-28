# Sổ tay vận hành Trading Bot

[Word](So-tay-Trading-Bot.docx) · [PDF có hình](So-tay-Trading-Bot.pdf)

## Bắt đầu với tiền mô phỏng

Phiên bản tài liệu 1.2 · 28/12/2026. Dành cho người muốn thử bot trên máy cá nhân, theo dõi vốn ảo và hiểu vì sao bot giao dịch hoặc đứng ngoài.

Lần đầu dùng, hãy chạy ví dụ không cần mạng, mở bảng tổng quan rồi xem một lần khớp lệnh. Bạn không cần nạp tiền hay cung cấp khóa API. Khi đã hiểu cách đọc số liệu, mới chuyển sang dữ liệu thị trường công khai.

### Chọn cách thử

| Tôi muốn… | Bắt đầu ở đâu? |
|---|---|
| Chạy ngay trên Windows | Mục 2: mã nguồn; mục 12: bản Windows chạy không cần cài Python. |
| Biết số dư và bot có giao dịch chưa | Mục 3. Phân biệt vốn, định giá, ý định chờ và lệnh đã khớp. |
| Tự đổi chiến lược, khung nến và rủi ro | Mục 4. Giữ một cấu hình riêng cho mỗi thí nghiệm. |
| Hiểu nguyên lý, giới hạn và kết quả | Mục 5–6. Xem trình tự đọc nến, chi phí và thử ngoài mẫu. |
| Điều khiển từ Android hoặc web | Mục 12–14. Ghép nối với Windows và theo dõi trạng thái. |
| Xem giao dịch mẫu và đọc độ nhạy | Mục 15: ví dụ ngoại tuyến; mục 18: khảo sát đòn bẩy lịch sử. |

### Ba chế độ không giống nhau

Mô phỏng cục bộ (paper): lệnh và số dư chỉ tồn tại trên máy. Dữ liệu có thể là nến tổng hợp hoặc lịch sử công khai. Demo của sàn (testnet): là một tài khoản ảo riêng tại sàn; cần điều kiện truy cập và thông tin Demo của chính bạn. Tiền thật: không nằm trong hướng dẫn và không được bật.

Đọc tiếp: [Mã nguồn và lệnh khởi động](https://github.com/PhiHungVo00/trading-bot/blob/78599a8c28369e29bf52163e79cf60dc23eeebe0/README.md); [Điều kiện sử dụng sàn Demo](https://github.com/PhiHungVo00/trading-bot/blob/78599a8c28369e29bf52163e79cf60dc23eeebe0/docs/DEMO_EXCHANGE.md)

## Chạy thử miễn phí trên Windows

### 1. Mở đúng thư mục

Cài Python 3.11–3.13. Tải mã nguồn từ trang GitHub của dự án bằng Code → Download ZIP, giải nén và mở PowerShell ngay tại thư mục có README.md và thư mục tradebot. Nếu dùng Git, có thể thay bước tải ZIP bằng:

```console
git clone https://github.com/PhiHungVo00/trading-bot.git
cd trading-bot
py -3 --version
```

Các lệnh dưới dùng py -3 trên Windows. Trên máy có Python phù hợp và lệnh python trỏ đúng phiên bản, thay py -3 bằng python. Chạy từ mã nguồn không cần cài bộ kiểm thử, tài khoản sàn hay dịch vụ trả phí.

### 2. Kiểm tra bằng ví dụ không cần mạng

```console
py -3 -m tradebot demo
py -3 -m tradebot futures demo
```

Bạn sẽ thấy PAPER SIMULATION, data_source = synthetic_demo và các chỉ số ví dụ. Không dùng lãi, tỷ lệ thắng hay đường vốn từ bộ nến dựng sẵn để đánh giá chiến lược có sinh lời thật hay không.

### 3. Mở giao diện và biết cách tắt

```console
py -3 -m tradebot dashboard
```

Mở http://127.0.0.1:8765/ bằng trình duyệt trên cùng máy. Đây là trang xem kết quả spot của ví dụ; nhấn Ctrl+C trong terminal để đóng web server. Không bật chuyển tiếp cổng, không mở firewall hoặc đưa địa chỉ localhost lên Internet.

### 4. Lưu và đọc lại sổ spot

```console
py -3 -m tradebot paper --db run/demo.sqlite
py -3 -m tradebot status --db run/demo.sqlite
```

Chạy lại cùng dữ liệu và cùng sổ không được tạo thêm lần khớp cũ. Bản sao của sổ là dữ liệu riêng: không đưa tệp SQLite, nhật ký cá nhân hoặc khóa vào Git.

Đọc tiếp: [Các lệnh spot trong README](https://github.com/PhiHungVo00/trading-bot/blob/78599a8c28369e29bf52163e79cf60dc23eeebe0/README.md); [Docker và lưu dữ liệu cục bộ](https://github.com/PhiHungVo00/trading-bot/blob/78599a8c28369e29bf52163e79cf60dc23eeebe0/docs/OPERATIONS.md)

## Đọc bảng theo dõi futures

Sau khi tạo sổ futures ở mục 4, giữ nguyên đường dẫn đó. Từ một terminal khác, chạy lệnh dưới rồi mở http://127.0.0.1:8766/. Dashboard đọc sổ đã có, không tự tải giá và không tự khởi động bot.

```console
py -3 -m tradebot dashboard --futures-db run/btc-paper.sqlite --port 8766
```

*Ảnh chụp từ sổ BTCUSDT 5 phút: vốn ảo không đổi; một ý định chờ không đồng nghĩa đã khớp lệnh. (ảnh trong bản PDF/Word).*

Đọc ba chi tiết trước: nguồn và mốc cập nhật; vốn hiện có so với vốn đầu kỳ; số giao dịch đã đóng. Nếu dữ liệu cũ, coi mọi con số là ảnh chụp quá khứ. Không có giao dịch đã đóng thì tỷ lệ thắng chưa xác định, không phải 0% hay 100%.

Vốn bao gồm vị thế còn mở được định giá theo mark. Lãi/lỗ ròng bằng vốn hiện tại trừ vốn đầu kỳ. Funding dương là tiền ảo nhận, âm là tiền ảo phải trả. Giá trị vị thế không phải số tiền bạn có thể rút.

Đọc tiếp: [Quy ước và giới hạn của dashboard](https://github.com/PhiHungVo00/trading-bot/blob/78599a8c28369e29bf52163e79cf60dc23eeebe0/docs/FUTURES_DASHBOARD.md)

## Cấu hình một thí nghiệm của riêng bạn

Ví dụ dưới dùng BTCUSDT, nến 5 phút, chiến lược giao cắt trung bình 8/24, đòn bẩy 1× và phân bổ 10%. Đây là bộ số để học cách vận hành, không phải khuyến nghị. Cần dữ liệu thị trường công khai được phép truy cập tại nơi chạy. Dán mỗi lệnh thành một dòng trong PowerShell.

```console
py -3 -m tradebot futures watch --symbol BTCUSDT --interval 5m --limit 100 --every 30 --cycles 2 --strategy trend --fast 8 --slow 24 --leverage 1 --allocation 0.10 --db run/btc-paper.sqlite
```

Lần đầu bot nạp các nến đóng để khởi động chỉ báo. Hai lần đọc cách nhau 30 giây có thể không có nến mới: sổ chưa có giao dịch là bình thường. Lần sau chạy lại cùng đường dẫn và tham số. Đổi mã, khung nến, vốn hoặc chiến lược: dùng đường dẫn sổ mới.

| Tùy chọn | Cách hiểu |
|---|---|
| --initial-cash / --allocation | Vốn khởi đầu là tiền ảo định giá; 0.10 là 10% phân bổ, không phải 10% mức lỗ tối đa. |
| --fast / --slow | Số nến dùng cho đường trung bình nhanh và chậm. Nhanh phải nhỏ hơn chậm. |
| --fee-bps / --slippage-bps | Phí và trượt giá một phía. 5 bps = 0,05%. Hai lượt mở và đóng phát sinh riêng. |
| --max-drawdown | Ngưỡng dừng của mô hình, ví dụ 0.10. Không bảo đảm lỗ bị chặn đúng mức này. |
| --interval / --every | Chu kỳ nến khác chu kỳ hỏi nguồn. Hỏi nhiều lần không tạo nến mới. |

### Xem, dừng và tiếp tục futures

```console
py -3 -m tradebot futures status --db run/btc-paper.sqlite
py -3 -m tradebot futures halt --db run/btc-paper.sqlite
py -3 -m tradebot futures resume --db run/btc-paper.sqlite
```

halt ngăn mở vị thế mới và lên lịch thoát ở giá mở hợp lệ sau khi có dữ liệu; không phải đã đóng ngay. Ctrl+C chỉ dừng tiến trình. resume không gỡ khóa do vượt ngưỡng rủi ro.

Đọc tiếp: [Hướng dẫn futures watch](https://github.com/PhiHungVo00/trading-bot/blob/78599a8c28369e29bf52163e79cf60dc23eeebe0/docs/FUTURES_WATCH.md); [Cấu hình, phiên bản và warmup](https://github.com/PhiHungVo00/trading-bot/blob/78599a8c28369e29bf52163e79cf60dc23eeebe0/docs/EXPERIMENT_CONFIG.md)

## Bot quyết định và ghi sổ như thế nào?

| Bước | Quy tắc của mô phỏng |
|---|---|
| 1. Nhận dữ liệu | Nến OHLCV phải đóng, đúng thứ tự và liên tục. Futures còn dùng giá mark và sự kiện funding. Không tự lấp nến bị thiếu. |
| 2. Tính tín hiệu | Chiến lược chỉ đọc thông tin có thể biết tại mốc quyết định. Trong spot, 0 là giữ nguyên; trong futures, mục tiêu 0 là đứng ngoài. |
| 3. Chờ giá đủ điều kiện | Tín hiệu được biết sau khi nến đóng. Watcher không quay ngược thời gian để khớp một giá mở đã qua. |
| 4. Mô phỏng khớp | Khi đủ dữ liệu và điều kiện, mô hình áp trượt giá, phí; futures tính funding và kiểm tra ký quỹ/thanh lý theo giả định. |
| 5. Cập nhật sổ | SQLite lưu vốn ảo, vị thế và lịch sử. Dashboard chỉ đọc; khôi phục cùng sổ không được khớp trùng. |

### Đừng nhầm chất lượng chiến lược với độ đẹp của biểu đồ

Ví dụ: vốn tăng từ 10.000 lên 10.500 rồi giảm còn 9.450. Lợi nhuận so với ban đầu là −5,5%, nhưng mức sụt giảm từ đỉnh là 10%. Một giao dịch lớn thua có thể xóa lãi của nhiều giao dịch nhỏ thắng.

Sổ lệnh công khai và công cụ tính giá trung bình có thể ước lượng khớp một phần từ độ sâu đã ghi. Đây là một phép thử riêng, không biến mọi giao dịch giả định trong backtest thành khớp thật. Mô hình không biết toàn bộ thứ tự từng tick, độ trễ hay hàng đợi của bạn tại sàn.

Mỗi lần so sánh, lưu bộ dữ liệu, giai đoạn, chiến lược, phí, trượt giá, tỷ lệ vốn, đòn bẩy, khung nến và cấu hình. Giữ nguyên các mục này trên tập kiểm định mới; đừng đổi quy tắc sau khi đã thấy kết quả rồi gọi đó là kiểm định độc lập.

Đọc tiếp: [Mô hình futures](https://github.com/PhiHungVo00/trading-bot/blob/78599a8c28369e29bf52163e79cf60dc23eeebe0/docs/FUTURES.md); [Độ sâu và khớp mô phỏng](https://github.com/PhiHungVo00/trading-bot/blob/78599a8c28369e29bf52163e79cf60dc23eeebe0/docs/ORDERBOOK.md); [Nguồn và tính liên tục dữ liệu](https://github.com/PhiHungVo00/trading-bot/blob/78599a8c28369e29bf52163e79cf60dc23eeebe0/docs/MARKET_CATALOG.md)

## Những gì kết quả kiểm thử thực sự nói

Các con số dưới dùng dữ liệu lịch sử và vốn mô phỏng. Kết quả ngoài mẫu và kết quả thứ cấp có ý nghĩa khác nhau; không có nhóm nào dưới đây là giao dịch tài khoản thật.

| Kiểm định | Kết quả | Diễn giải |
|---|---|---|
| BTC/ETH, 2024–2025 | Chọn giữ tiền mặt ở 10/10 cửa sổ. Không có lệnh. | Không có cơ sở tính win rate của quy tắc đã chọn. |
| BTC/ETH, 07–11/2026 | Quy tắc chính: 0% lãi/lỗ; drawdown 0%; 0 giao dịch. | Quy tắc đã khóa chọn đứng ngoài cả hai mã; không chứng minh kiếm lãi. |
| So sánh thứ cấp, 07–11/2026 | Momentum-60: BTC +1,40% (11 lần đóng); ETH +3,38% (5). | Không chọn lại làm “người thắng”; số lệnh ít. |
| BTC 4 giờ, 05–26/12/2026 | Trend 8/24: ròng −1,36%; drawdown 2,62%; thắng 3/8; không thanh lý. | 8 lần đóng chưa đủ ngưỡng 10 để báo phân vị bootstrap. |

### Bài test qua không đồng nghĩa giao dịch có lãi

Bộ kiểm thử kiểm tra những việc như không khớp lại một nến, tính đúng phí, không dùng giá tương lai và đọc lại đúng sổ. Một chiến lược có thể qua tất cả bài kiểm mà vẫn lỗ. Kể cả khi tỷ lệ thắng trên dữ liệu dựng sẵn là 100%, không thể suy ra bot luôn thắng, nhân vốn 10.000 lần hay có lãi liên tục.

Nếu cần đánh giá tiếp, tách chi phí từng chiều; giữ cả giai đoạn lỗ; ghi rõ có bao nhiêu lệnh đã đóng; báo lần dữ liệu mất hoặc bị từ chối, thay vì loại bỏ những ngày bất lợi.

Đọc tiếp: [Kết quả 2024–25](https://github.com/PhiHungVo00/trading-bot/blob/78599a8c28369e29bf52163e79cf60dc23eeebe0/docs/research/2024-2025/README.md); [Tập giữ lại 2026](https://github.com/PhiHungVo00/trading-bot/blob/78599a8c28369e29bf52163e79cf60dc23eeebe0/docs/research/2026/README.md); [Kiểm tra độ bền và giới hạn mẫu](https://github.com/PhiHungVo00/trading-bot/blob/78599a8c28369e29bf52163e79cf60dc23eeebe0/docs/ROBUSTNESS.md)

## Xử lý sự cố và phạm vi nền tảng

| Tình huống | Nên làm |
|---|---|
| Mở web nhưng không thấy bot chạy | Kiểm đúng cổng và đúng file sổ. Dashboard chỉ đọc và không tự lấy giá; màn “dữ liệu gần đây” không phải bằng chứng watcher đang chạy. |
| Lệnh báo thiếu file hoặc Python | Chạy từ thư mục có tradebot; dùng py -3 --version. Với futures dashboard, phải tạo sổ hợp lệ trước. |
| Mất mạng, nến bị hở hoặc sàn từ chối | Giữ sổ cũ, đọc log, thử ví dụ ngoại tuyến. Không vá dữ liệu, bỏ kiểm tra hoặc tìm cách lách giới hạn nguồn. |
| 0 giao dịch hoặc đang chờ | Kiểm mốc nến đã đóng và trạng thái warmup. Chờ cơ hội trên dữ liệu mới; không tăng đòn bẩy để buộc xuất hiện lệnh. |
| Muốn dùng khóa sàn Demo | Paper cục bộ không cần khóa. Công cụ Demo riêng không dùng tiền thật; chưa xác minh khớp lệnh Demo của tài khoản người dùng. Không gửi khóa qua chat/Git. |

### Nền tảng nào đã dùng được?

Bản nguồn có CLI Python và web ở loopback của máy chạy bot. Web đã được kiểm bằng Chromium ở chiều rộng 320, 390 và 1280 px. Thử kích thước trình duyệt không tương đương cài ứng dụng lên điện thoại thật. Địa chỉ 127.0.0.1 trên Android trỏ tới điện thoại, không phải PC.

Bản Windows, web và Android đang ở PR #33; chưa phát hành trên cửa hàng. Chi phí truy cập Internet/điện và thời gian bật Windows tùy môi trường của bạn. Dự án không cung cấp hosting 24/7. iOS chưa thuộc bản này.

### Nhật ký hướng dẫn

1.0  /  28.12.2026. Bổ sung bước chạy miễn phí, cấu hình, đọc dashboard, dữ liệu thử, cách dừng/khôi phục và giới hạn kiểm định.

1.1  /  28.12.2026. Thêm hướng dẫn ví chung, cấu hình, điều phối và dashboard.

1.2  /  28.12.2026. Bổ sung cách cài và điều khiển trên các nền tảng; xem mục 12 trở đi để biết giới hạn thực tế.

Đọc tiếp: [An toàn và vận hành](https://github.com/PhiHungVo00/trading-bot/blob/78599a8c28369e29bf52163e79cf60dc23eeebe0/docs/SECURITY.md); [Kiểm tra ngoại tuyến và CI](https://github.com/PhiHungVo00/trading-bot/blob/78599a8c28369e29bf52163e79cf60dc23eeebe0/docs/QUALITY.md)

## Thử danh mục nhiều mã dùng chung một ví

Đã gộp vào main tại mốc tài liệu.

Một ví chung trả lời câu hỏi: nếu BTC và ETH biến động cùng lúc, toàn danh mục còn bao nhiêu vốn? Công cụ này phát lại các khung giá đã đồng bộ từ một tệp kịch bản. Nó không ghép số dư đã có trong các sổ độc lập và không tự gửi lệnh hay chạy nền.

### Tự chạy ví dụ ngoại tuyến

```console
py -3 -m tradebot.portfolio examples/portfolio_risk.json
```

Kịch bản đi kèm dùng giá và tỷ trọng dựng sẵn. Một ví 10.000 USDT ảo kết thúc ở 9.776,7896: chênh lệch mark −213, funding −0,7254, phí −4,7425 và trượt giá −4,7425. Đây là phép thử số học của ví, không phải mức sinh lời dự kiến.

### Đọc rủi ro theo tổng vị thế, không chỉ vị thế ròng

Khung thứ hai có 0,047 BTC và −1,19 ETH. Giá trị theo tổng độ lớn của hai vị thế (gross) là 4.730 USDT, còn giá trị ròng (net) là −30 USDT. Net gần 0 không có nghĩa không rủi ro: hai tài sản không biến động đối xứng.

Muốn thử thông số riêng, sao chép tệp ví dụ và thay giới hạn từng mã (symbol_cap), tổng vị thế (gross_cap), phần vốn dự phòng (cash_reserve), ngân sách stress (stress_budget) hoặc ngưỡng sụt giảm (max_drawdown). Dùng chuỗi số thập phân cho giá/tỷ lệ. Mọi mã cần cùng mốc thời gian và đủ dữ liệu. Mục tiêu mới ở khung hiện tại chỉ xét khớp ở khung tiếp theo.

Tổng đòn bẩy trong mô hình ví chung giới hạn 1×. Nó không phải mô phỏng đầy đủ mọi quy tắc ký quỹ chéo hay thanh lý của sàn.

Đọc tiếp: [Hướng dẫn danh mục và ví dụ](https://github.com/PhiHungVo00/trading-bot/blob/37a3d4bfe647eef43b3d254cd77361bdd6745582/docs/PORTFOLIO_RISK.md)

Đọc tiếp: [Theo dõi PR #21](https://github.com/PhiHungVo00/trading-bot/pull/21)

## Chạy lại chiến lược bằng tệp cấu hình

Đã gộp vào main tại mốc tài liệu.

Thay vì gõ lại mọi tham số, sao chép tệp ví dụ, đặt tên cho thí nghiệm rồi kiểm cấu hình trước khi chạy. Hai mẫu spot và futures độc lập, không dùng khóa hay tiền thật.

```console
py -3 -m tradebot.experiment_config list
py -3 -m tradebot experiment validate examples/paper-experiment-futures.json --json
py -3 -m tradebot experiment replay examples/paper-experiment-futures.json --synthetic
```

### Các mục nên kiểm trước khi chạy

market chọn nguồn, cặp và khung nến; experiment.strategy chọn tên, phiên bản và tham số; experiment.warmup_bars quyết định số nến dùng để làm nóng; simulation mô tả vốn, tỷ lệ phân bổ và chi phí. Đừng đổi venue của mẫu synthetic rồi vẫn dùng --synthetic như dữ liệu sàn.

Ví dụ futures tích hợp dùng 240 nến DEMOUSDT dựng sẵn. Đầu ra có data_source = packaged_synthetic và exchange_orders = False. Để dùng dữ liệu riêng, thay --synthetic bằng --data <tệp>, khai đúng nguồn. CSV spot không tự xác thực tên cặp hoặc việc mọi nến đã đóng.

### Đối chiếu hai lần chạy

So sánh run_config_sha256 và dataset_sha256 cùng phiên bản mã. Cùng quy tắc nhưng chi phí khác vẫn là hai thí nghiệm khác. Tỷ lệ thắng không có nghĩa khi chưa đóng giao dịch.

Chạy tiếp theo thời gian thực chỉ hỗ trợ futures: khai nguồn binance-usdm cùng cặp/khung trong tệp cấu hình riêng; dùng experiment watch với một sổ SQLite mới. Việc đọc dữ liệu cần kết nối công khai được phép; nó không gửi lệnh theo thời gian thực đến sàn.

Đọc tiếp: [Schema, lệnh replay và watch](https://github.com/PhiHungVo00/trading-bot/blob/2e0d7111292f07897d14c1c85d5051998a715ad6/docs/EXPERIMENT_RUNNER.md)

Đọc tiếp: [Theo dõi PR #22](https://github.com/PhiHungVo00/trading-bot/pull/22)

## Theo dõi nhiều phiên độc lập trên một máy

Đã gộp vào main tại mốc tài liệu.

Khác với ví chung ở mục 8, bộ điều phối tạo một sổ và một khoản vốn độc lập cho mỗi mã. Hai mã cùng khởi tạo 10.000 không có nghĩa hai chiến lược chia nhau một ví 10.000.

### Cửa sổ PowerShell thứ nhất: tạo và chạy worker

```console
py -3 -m tradebot.paper_supervisor --root run/paper init
py -3 -m tradebot.paper_supervisor --root run/paper run
```

### Cửa sổ thứ hai: xem và điều khiển quan sát

```console
py -3 -m tradebot.paper_supervisor --root run/paper status
py -3 -m tradebot.paper_supervisor --root run/paper start
py -3 -m tradebot.paper_supervisor --root run/paper stop
```

init tạo phiên tạm dừng. run mở tiến trình trước màn hình; start mới cho nó quan sát. stop tạm dừng quan sát, KHÔNG bán/đóng vị thế. Ctrl+C chỉ tắt tiến trình. Nếu muốn phiên vẫn tạm dừng lần khởi động sau, gửi stop trước khi tắt.

### Đặt cấu hình trước lần start đầu tiên

Tạo tệp JSON cục bộ theo ví dụ trong hướng dẫn; có thể đặt 1–8 mã USDT, khung nến, chiến lược, vốn mỗi mã, lookback, phí, trượt giá, tần suất đọc và giới hạn log. Trước lần quan sát đầu tiên, dùng configure --config với cùng thư mục. Muốn thay luật sau khi đã chạy thì dùng thư mục mới.

worker thể hiện tiến trình có phản hồi hay không; dữ liệu mới hay cũ phải kiểm ở sổ từng mã. Không xóa sổ hoặc bỏ kiểm lịch sử khi gặp gap, revision hoặc blocked.

Đọc tiếp: [Các trạng thái và cách khôi phục](https://github.com/PhiHungVo00/trading-bot/blob/44bec8ba6c66b8ffd2b19e1914a8ee5e09632736/docs/PAPER_SUPERVISOR.md)

Đọc tiếp: [Theo dõi PR #23](https://github.com/PhiHungVo00/trading-bot/pull/23)

## Giao diện mới: tìm thông tin trên điện thoại

Đã chạy thử trên nhánh, chưa gộp vào main tại mốc tài liệu. Nhánh để đối chiếu: dots/dashboard-v2.

Ở phần đầu, đọc lần lượt nguồn dữ liệu, khung thời gian và ba mục Tổng vốn mô phỏng, Lãi/lỗ ròng, Vị thế mô phỏng. Dữ liệu cũ được cảnh báo ngay phía trên vốn. Không xem màu đường giá là tín hiệu mua hoặc bán.

*Dashboard v2 trên sổ BTCUSDT 5 phút: thay đổi giá đánh dấu không làm thay đổi vốn khi sổ chưa có vị thế. (ảnh trong bản PDF/Word).*

Ở Biểu đồ, chuyển Giá/Vốn để phân biệt thị trường đang di chuyển với số tiền ảo của bot. Mở Giao dịch để xem khớp mô phỏng; mục Rủi ro cho biết mức giảm và các điều kiện hạn chế. Bản nhỏ giữ cùng ý nghĩa; cuộn xuống khi thông tin không vừa một màn.

Đọc tiếp: [Ảnh trước/sau 320, 390 và 1280 px](https://github.com/PhiHungVo00/trading-bot/tree/2004edc03a4ffd2e88c124293b2a3c434030b931/docs/qa/dashboard-v2)

Trong tùy chỉnh, chọn giao diện sáng hoặc tối, bố cục gọn và ngôn ngữ VI/EN. Lựa chọn chỉ lưu trên trình duyệt đang sử dụng.

Đọc tiếp: [Theo dõi PR #24](https://github.com/PhiHungVo00/trading-bot/pull/24)

## Cài Paper Lab và ghép nối thiết bị

Đã có bản để thử trên nhánh; chưa ghi là đã gộp (PR #33). Đã đóng gói cục bộ bản Windows x64 và APK debug Android 8+, xác thực chữ ký APK và kiểm luồng ghép nối, tùy chỉnh, bật/tạm dừng, xem sổ, đăng xuất và mở ví dụ trong Chromium ở 320/390/1280 px. Chưa kiểm trên điện thoại vật lý. Kiểm trạng thái runner và tải đúng gói từ lần chạy hoàn tất.

### Windows x64: ứng dụng, web hoặc PWA

Trong mục Actions của dự án, chọn workflow paper-apps và đúng lần chạy xanh, tải artifact Paper-Lab-Windows-x64, giải nén hết gói, rồi chạy Start-Paper-Lab.cmd. Nếu đã có bản phát hành kèm gói và SHA-256, ưu tiên lấy gói và mã kiểm từ cùng bản. Không cần Python riêng cho bản portable. Không dùng artifact lạ hoặc tắt bảo vệ máy để mở.

Giữ cửa sổ đang mở. Vào http://127.0.0.1:8770 và nhập mã ghép nối một lần hiện trên cửa sổ Windows. Nếu cài dạng PWA trên Edge hay Chrome, cùng trạm điều khiển sẽ mở riêng như một ứng dụng. Không gửi mã hoặc khóa qua chat.

### Android 8+ kiểm thử qua USB, không công khai cổng

Tải APK debug từ cùng run, kiểm SHA-256 trước khi cài trên thiết bị thử của bạn. Không phải ứng dụng phát hành trên Google Play. Mở bot trên Windows; dùng Android SDK Platform Tools, bật USB debugging, nối cáp và chỉ chấp nhận đúng máy tính của mình. Gõ ở máy Windows:

```console
adb reverse tcp:8770 tcp:8770
```

Mở app trên Android → Mở trạm điều khiển → nhập mã mới đang hiện trên Windows. Đóng app chỉ đóng màn hình, không tắt bot. Sau khi dùng xong, xóa cầu nối bên dưới và tắt USB debugging nếu không cần.

```console
adb reverse --remove tcp:8770
```

Bản điện thoại và web xem/điều khiển phiên chạy trên PC, không tự duy trì một bot hoạt động 24/7 khi Windows tắt. Không mở port router hay dùng HTTP LAN để cấp quyền điều khiển. Cách dùng mạng riêng HTTPS đã có nêu trong tài liệu nền tảng.

Đọc tiếp: [Windows CI đã thử cài wheel, HTTP cục bộ và SQLite; không phải test GUI trên máy thật](https://github.com/PhiHungVo00/trading-bot/actions/runs/52262817135/job/161620617202)

Đọc tiếp: [Ưu tiên lấy gói và trạng thái từ cùng workflow](https://github.com/PhiHungVo00/trading-bot/actions/workflows/paper-apps.yml)

Đọc tiếp: [Chi tiết Windows, Android, web và kết nối](https://github.com/PhiHungVo00/trading-bot/blob/dd663ecf9c334e0950795c74d48bcd96c0f72c16/docs/PAPER_LAB_APPS.md)

## Cấu hình qua giao diện: bắt đầu, tạm dừng và khôi phục

Phần điều khiển dùng tiền ảo. Chỉ người có phiên ghép nối mới được thấy dữ liệu riêng và thay đổi trạng thái. Cổng mặc định 8770 cho trạm điều khiển khác với 8766 của dashboard chỉ đọc.

### Lần đầu dùng

1. Ghép nối trình duyệt hoặc Android với máy chủ. Kiểm đúng tên và nguồn cài đặt. Nếu dùng hai thiết bị, cần ghép riêng; mã đã dùng không đăng nhập được lần thứ hai.

2. Trước khi bắt đầu, chọn Cài đặt mô phỏng. Chọn các mã, khung nến, chiến lược, vốn, phân bổ và giới hạn rủi ro; thành phần giao diện chỉ cho đặt các trường đã được xác thực. Những tham số kỹ thuật khác dùng cấu hình cục bộ theo mục 10.

3. Bắt đầu quan sát. Xem đồng thời yêu cầu chạy, trạng thái worker và thời điểm dữ liệu gần nhất của từng thị trường. Khi có sổ, mở Xem chi tiết để đọc đường giá/vốn. Chưa có nến mới hoặc đang giữ tiền mặt có thể khiến màn hình không có giao dịch.

4. Tạm dừng để ngừng nhận quan sát mới. Ngắt ghép nối chỉ đăng xuất trình duyệt. Không nút nào trong trạm điều khiển đặt lệnh tiền thật hoặc tự đóng vị thế khi không có giá.

### Dùng bản nguồn thay cho bản portable

```console
py -3 -m tradebot.paper_control --root ./paper-data --worker --open
```

Cấu hình bị khóa sau lần bắt đầu đầu tiên để tránh đổi luật của sổ đã chạy. Dừng phiên cũ, chọn thư mục mới cho thí nghiệm mới; không sửa/xóa lịch sử để đổi số liệu.

Đọc tiếp: [Nguồn và bằng chứng nền tảng](https://github.com/PhiHungVo00/trading-bot/pull/33)

## Nhận biết màn ghép nối và trạng thái phiên

Màn bên trái chưa ghép nối: không có tên thị trường hoặc số dư cá nhân. Mã ghép nối được lấy từ máy chủ, không phải mã API của sàn. Sau khi ghép nối, màn phải hiển thị các thị trường của phiên tiền ảo đã chọn.

*Hai ảnh từ Chromium rộng 390 px: ô mã để trống; phiên sau ghép nối đang tạm dừng và chưa có worker chạy. Không phải ảnh chụp máy Android vật lý. (ảnh trong bản PDF/Word).*

Nếu phiên yêu cầu bật mà worker tắt, chạy worker trên máy chủ hoặc khởi động bằng tùy chọn --worker. Bấm Làm mới và đợi mốc quan sát đầu tiên; không hiểu Chờ dữ liệu là tài khoản đã bị mất hoặc đã có giao dịch.

Đọc tiếp: [Ảnh QA đầy đủ theo ba chiều rộng](https://github.com/PhiHungVo00/trading-bot/tree/dd663ecf9c334e0950795c74d48bcd96c0f72c16/docs/screenshots/paper-control)

## Dùng bản mẫu có giao dịch khi không có mạng

Đã có bản để thử trên nhánh; chưa ghi là đã gộp (PR #27). Đọc hình và số liệu ví dụ theo nhãn synthetic.

Nếu không muốn chờ nến công khai mới để thấy giao dịch, tạo một thư mục mẫu mới. Công cụ tạo cả bộ nến giả, sổ futures, báo cáo và tệp hướng dẫn START_HERE.md. Không nạp hay cấp bất kỳ khóa nào.

```console
py -3 -m tradebot.guided_sample --out run/guided-sample
py -3 -m tradebot dashboard --futures-db run/guided-sample/futures-paper.sqlite --port 8766
```

Mở http://127.0.0.1:8766. Chuyển giữa Giá/Vốn, xem vị thế và lịch sử. Đây là nến lịch sử dựng sẵn nên cảnh báo stale là đúng; không kết nối sổ DEMOUSDT này với feed thị trường thật.

### Cách tự kiểm đã chạy đúng ví dụ

Mẫu chuẩn phát 240 nến giờ; 17 lượt khớp, 8 vị thế đóng. Vốn ban đầu 10.000, vốn cuối khoảng 10.049,64 USDT ảo, drawdown khoảng 1,41%. Funding ròng +0,8138, phí 8,529456; còn vị thế short cuối kỳ. Giá được dựng để kiểm hành vi phần mềm, không phải lãi kỳ vọng hay kết quả giao dịch tại sàn.

Chạy lại sang thư mục mới. Giữ nguyên thư mục cũ giữa các lần so sánh. Chi tiết được tạo ở dataset.synthetic.json, report.json và futures-paper.sqlite. Không sửa các tệp này để tạo lịch sử lãi giả.

Đọc tiếp: [Nguồn của bản mẫu](https://github.com/PhiHungVo00/trading-bot/pull/27)

## Phân biệt điều kiện thị trường với tín hiệu giao dịch

Đã có bản để thử trên nhánh; chưa ghi là đã gộp (PR #32). Chẩn đoán ngoại tuyến chỉ mô tả ảnh chụp đã cung cấp, không tải báo giá riêng tư, không phát tín hiệu mua bán. Ví dụ đóng gói dùng dữ liệu tổng hợp.

```console
py -3 -m tradebot.market_diagnostics examples/market_conditions_synthetic.json
```

### Đọc chi phí thay vì chỉ nhìn giá gần nhất

Trong ví dụ, spread là 10 bps. Với 0,03 coin, giả định chỉ dùng được 50% lượng hiển thị và phí taker 5 bps mỗi phía: hai chiều trên cùng ảnh chụp tiêu tốn khoảng 0,70 USDT giả, tương đương 23,33 bps của giá trị theo mid. Đây không phải trượt giá cho riêng mỗi chiều.

Funding dương 1 bp trên notional 300 cho dòng tiền giả định 0,03 USDT từ long sang short cho một kỳ; giá USDT/USD mẫu 0,998 thấp hơn mệnh giá 20 bps. Tỷ lệ funding đã biết không được dùng như bằng chứng funding kỳ sau.

Last là giá giao dịch gần nhất; mark dùng định giá; index là tham chiếu. Open interest đếm quy mô hợp đồng chưa tất toán, tự nó không chỉ hướng giá. Với sàn phi tập trung, phí pool, tác động do đường cong thanh khoản và phí mạng phải được tính riêng. Đầu vào thiếu/cũ không tự biến thành kết quả hợp lệ.

Đọc tiếp: [Công cụ, phép tính và danh mục nguồn](https://github.com/PhiHungVo00/trading-bot/pull/32)

Đọc tiếp: [CME Group: Open interest](https://www.cmegroup.com/education/lessons/open-interest)

Đọc tiếp: [Uniswap: nguyên lý định giá qua thanh khoản](https://app.uniswap.org/whitepaper.pdf)

## Đọc quy cách thị trường và thử thêm chiến lược

### Quy cách lệnh và độ sâu đã quan sát

Đã có bản để thử trên nhánh; chưa ghi là đã gộp (PR #28). Bộ ước lượng khớp lệnh taker đối chiếu bước giá, bước số lượng và giá trị tối thiểu theo thông tin công cụ. Ví dụ, số lượng không hợp bước sẽ bị từ chối mặc định. Nếu chọn làm tròn xuống, bộ kiểm phải xét lại giá trị tối thiểu. Không giả định phần khối lượng thiếu chắc chắn khớp ngoài sổ lệnh đã ghi.

Đọc tiếp: [Giới hạn trong bộ ước lượng độ sâu](https://github.com/PhiHungVo00/trading-bot/pull/28)

### Ba chiến lược spot đóng gói riêng

Đã có bản để thử trên nhánh; chưa ghi là đã gộp (PR #30). Phát lại một mã, không vay hay bán khống. Channel-breakout so giá đóng với kênh giá trước đó. Volatility-momentum điều tiết tỷ trọng theo động lượng và biến động đã quan sát. Periodic-rebalance đưa tỷ trọng về mục tiêu định kỳ. Ba phương pháp này thuộc bộ thử riêng, không mặc định đưa vào đăng ký bảy quy tắc của mục 9.

```console
py -3 -m tradebot.spot_cli --demo --strategy channel-breakout
```

Đọc tiếp: [Cú pháp và giới hạn của bộ spot](https://github.com/PhiHungVo00/trading-bot/pull/30)

### Hai chân giao dịch và chênh lệch cơ sở

Đã có bản để thử trên nhánh; chưa ghi là đã gộp (PR #29). Mô-đun nghiên cứu riêng so giao dịch cặp spot tỷ lệ cố định và giao dịch mua spot, bán hợp đồng vĩnh cửu. Hai phía phải có báo giá, độ sâu và cùng mốc; mô hình tính spread, trượt giá, phí cùng funding hoặc chi phí vay khi cần. Giả định hai chân cùng khớp toàn bộ tại khung kế tiếp. Không mô phỏng rủi ro phải đợi chân thứ hai; chưa nối các quy tắc này vào bot chạy tiến.

Đọc tiếp: [Ví dụ phát lại nhiều thị trường](https://github.com/PhiHungVo00/trading-bot/pull/29)

## Kiểm tra đòn bẩy mà không chọn kết quả đẹp

Đã có bản để thử trên nhánh; chưa ghi là đã gộp (PR #31). Dự án giữ nguyên trước tổ hợp 9 cặp tham số SMA, 5 mức đòn bẩy từ 1× đến 10× và 2 mức chi phí; tổng cộng 90 lần mô phỏng trên mỗi tập đã lưu. Các giá trị này dùng để thử độ nhạy chứ không phải đề xuất mức đòn bẩy.

```console
py -3 -m tradebot.strategy_stability --dataset run/btc-100d.json > report.json
```

### Hai tập lịch sử, hai kết quả khác nhau

| Đòn bẩy | 100 ngày, nến 1 giờ | Tháng 12, nến 4 giờ |
|---|---|---|
| 1× | +1,14%; DD 4,11% | −1,40%; DD 2,24% |
| 2× | +2,17%; DD 8,07% | −2,78%; DD 4,44% |
| 3× | −8,39%; DD 10,04% | −4,17%; DD 6,60% |
| 5× | −7,72%; DD 10,43% | −10,78%; DD 10,87% |
| 10× | −4,76%; DD 10,16% | −10,00%; 1 thanh lý |

BTCUSDT, tập 100 ngày khung giờ: 17/90 ca dương, 73/90 ca âm; khi nhân đôi chi phí, cả 45/45 ca stress đều âm. Trường hợp đối chiếu trend 8/24, 1×, chi phí cơ sở đạt +1,14%, mức giảm 4,11%, với 35/115 giao dịch đóng có lãi. Ba ca đối chiếu 3×, 5× và 10× dừng do vượt ngưỡng sụt giảm.

BTCUSDT, tập tháng 12 khung 4 giờ: 90/90 ca âm, 18/90 ca có thanh lý; tất cả ca thanh lý nằm ở mức 10×. Tập này chồng thời gian với tập 100 ngày, không phải kiểm định độc lập. Đòn bẩy cao làm thay đổi khối lượng và đường vốn, không tạo lợi thế dự báo.

### Tại sao kết quả khác mục 6?

Đợt khảo sát này chốt 30 nến làm nóng cho mọi cấu hình, quy ước trễ quan sát, ngưỡng drawdown và thanh toán vị thế cuối kỳ chung. Không gộp số −1,40% của ca 1× ở đây với −1,36% của chẩn đoán ngắn ở mục 6 như thể chúng là cùng một phép thử.

Dùng kết quả để loại bỏ kết luận thiếu căn cứ, không chọn một ô có lãi rồi gọi là chiến lược thắng liên tục. Tăng leverage còn khuếch đại chi phí và nguy cơ thanh lý; không có mức dừng nào đảm bảo chặn lỗ đúng ngưỡng.

Đọc tiếp: [Giao thức, 180 ca và dữ liệu tái lập](https://github.com/PhiHungVo00/trading-bot/pull/31)

## Khi nào nên đứng ngoài trong nghiên cứu?

Đã có bản để thử trên nhánh; chưa ghi là đã gộp (PR #34). Bộ lọc ngoại tuyến trả về họ chiến lược đủ điều kiện nghiên cứu tại một thời điểm, không đưa khuyến nghị giao dịch. Nó chỉ dùng nến đã đóng và bằng chứng có trước hoặc đúng mốc đánh giá.

### Bốn câu hỏi để đọc kết quả

1. Dữ liệu có đủ không? Cấu hình mặc định cần 61 nến liền nhau. Nến trễ, thiếu hoặc volume bằng 0 trong cửa sổ có thể làm kết quả không đủ bằng chứng.

2. Thị trường thuộc dạng nào? Xu hướng lên/xuống có thể cho phép nghiên cứu theo xu hướng; đi ngang có thể cho phép nghiên cứu hồi quy về trung bình. Biến động mạnh và trạng thái lẫn lộn chặn cả hai.

3. Điều kiện khớp có phù hợp không? Kiểm chi phí giao dịch hai chiều, spread, độ sâu và độ mới của ảnh chụp cùng thị trường. Với hợp đồng vĩnh cửu cần bằng chứng chi phí funding bất lợi; chỉ có nến giá là chưa đủ.

4. Nếu kết quả là abstain: để nguyên, đọc danh sách lý do. Đây là một kết quả đúng của chương trình, không phải lỗi để bỏ qua bằng cách hạ ngưỡng.

```console
py -3 -m tradebot.market_regime_cli --input market.json --as-of 2026-01-03T13:00:00Z
```

Chuẩn bị market.json theo ví dụ của tài liệu. Thời điểm trong lệnh là mốc minh họa; không gắn dữ liệu mới vào một mốc cũ. Không có kết nối lệnh hoặc mạng.

Đọc tiếp: [Mẫu JSON, thông số, phạm vi và kiểm chứng](https://github.com/PhiHungVo00/trading-bot/blob/8e6589e82e33f56064c6a6bcd8ff86e02b9e0352/docs/MARKET_REGIME.md)

## Kiểm định chiến lược mới trước khi xét duyệt

PR #35 có chương trình thử ngoại tuyến độc lập. Nếu một biến thể trông tốt vì đã được chọn sau hàng loạt lần thử, lãi trên tập phát triển không tự chứng minh nó tốt hơn. Dùng phần thời gian chưa được xem để thử một lần, sau khi khóa phương án.

### Quy trình có thể lặp lại mà không dùng lại dữ liệu tương lai

1. Tách dữ liệu theo thời gian cho cùng mã, khung và sàn. Một người giữ riêng đoạn cuối. Ghi cố định phiên bản dự án, danh sách chiến lược, chiến lược đối chứng, phí, vốn và mã nhận dạng của tập cuối trước khi so kết quả.

2. Chọn trên tập huấn luyện rồi xác nhận trên đoạn kiểm tra kế tiếp. Lệnh select không mở tệp cuối. Chỉ ứng viên đạt các sàn kiểm thử có thể được chọn làm phương án duy nhất.

```console
py -3 -m tradebot.candidate_gate select manifest.json development.json
```

3. Ghi nhận quyền dùng một lần trong cùng sổ SQLite trước khi mở holdout. Sổ chặn dùng lại tập đã ghi hoặc khoảng thời gian trùng của cùng mã. Nếu lỗi sau khi đã ghi quyền, phần thời gian đó vẫn được coi là đã sử dụng; không làm mới sổ để thử lại.

4. Đọc kết quả sau phí cạnh chiến lược hiện hành và phương án giữ tiền. Xem số giao dịch, mức sụt giảm, lần dừng rủi ro và thanh lý. Dữ liệu tổng hợp hoặc tự tạo không thể tạo đề nghị thay cấu hình. Người xem duyệt đúng bằng chứng; chương trình không tự triển khai, tự đặt lệnh hoặc thay cấu hình.

Đọc tiếp: [Hướng dẫn chuẩn bị manifest và sổ kiểm chứng](https://github.com/PhiHungVo00/trading-bot/blob/a5e4db3cc24f3f6bd73f56bff4a5d5e9384e105c/docs/CANDIDATE_GATE.md)

