# Vua Cờ Bạc · Sổ tay mô phỏng

[Word](So-tay-Trading-Bot.docx) · [PDF có hình](So-tay-Trading-Bot.pdf)

## Bắt đầu với tiền mô phỏng

Phiên bản tài liệu 2.1 · 29/12/2026. Dành cho người muốn thử bot trên máy cá nhân, theo dõi vốn ảo và hiểu vì sao bot giao dịch hoặc đứng ngoài.

Mục 42: dùng năm tab Sương Mai. Mục 48–51: tiền ảo trên sàn và kiểm dữ liệu. Mục 52–55: đọc kết quả quan sát, thử đòn bẩy và phân biệt hiệu suất thực với mẫu tổng hợp.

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

Mô phỏng cục bộ: phần mềm tính lệnh và số dư trên máy. Demo của sàn: sàn vận hành số dư ảo; một số nơi yêu cầu tài khoản, còn Toobit Instant Demo có phiên khách trên web (mục 48). Bot không mở lệnh thay bạn trong phiên khách. Sổ tay không hướng dẫn đặt lệnh tiền thật.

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

*Ảnh giao diện cũ của sổ BTCUSDT 5 phút: vốn ảo không đổi; một ý định chờ không đồng nghĩa đã khớp lệnh. (ảnh trong bản PDF/Word).*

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

Đã có gói Windows x64 và Android debug kiểm thử, không phải bản cửa hàng. Đợt V3 đã chạy E2E Windows và Android trên giả lập API 35; máy Android vật lý chưa kiểm. Chủ dự án chọn A Sương Mai; UI tích hợp chưa duyệt. Ảnh V3 là hồ sơ kiểm, không phải bản cuối. Trạm chủ phải còn chạy; không cung cấp hosting 24/7 hoặc bản iOS.

### Nhật ký hướng dẫn

1.0  /  28.12.2026. Bổ sung bước chạy miễn phí, cấu hình, đọc dashboard, dữ liệu thử, cách dừng/khôi phục và giới hạn kiểm định.

1.1–1.2 / 28.12.2026. Ví chung, cấu hình, worker, nền tảng và kiểm định.

1.3–1.4 / 28.12.2026. Strategy Lab, CI native, nghiên cứu lõi, nguồn tin.

1.5–1.6 / 28.12.2026. Tích hợp E2E, win rate, chi phí và nguồn spot độc lập.

1.7 / 28.12.2026. Chọn Sương Mai; gate Android tăng cường; nghiên cứu 90% đợt 2.

1.8–1.8.2 / 28.12.2026. Thêm hướng dẫn năm tab, bằng chứng 320 px, bản cài đối chiếu SHA-256 và gate PWA thật.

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

## Dashboard Paper Lab trước khi đổi nhận diện

Ảnh QA dưới đây từ bản Paper Lab trước đợt thiết kế lại, chưa phải giao diện Vua Cờ Bạc đã nghiệm thu. Các số liệu là của sổ tại lúc quay.

Đã chạy thử trên nhánh, chưa gộp vào main tại mốc tài liệu. Nhánh để đối chiếu: dots/dashboard-v2.

Ở phần đầu, đọc lần lượt nguồn dữ liệu, khung thời gian và ba mục Tổng vốn mô phỏng, Lãi/lỗ ròng, Vị thế mô phỏng. Dữ liệu cũ được cảnh báo ngay phía trên vốn. Không xem màu đường giá là tín hiệu mua hoặc bán.

*Dashboard v2 trên sổ BTCUSDT 5 phút: thay đổi giá đánh dấu không làm thay đổi vốn khi sổ chưa có vị thế. (ảnh trong bản PDF/Word).*

Ở Biểu đồ, chuyển Giá/Vốn để phân biệt thị trường đang di chuyển với số tiền ảo của bot. Mở Giao dịch để xem khớp mô phỏng; mục Rủi ro cho biết mức giảm và các điều kiện hạn chế. Bản nhỏ giữ cùng ý nghĩa; cuộn xuống khi thông tin không vừa một màn.

Đọc tiếp: [Ảnh trước/sau 320, 390 và 1280 px](https://github.com/PhiHungVo00/trading-bot/tree/2004edc03a4ffd2e88c124293b2a3c434030b931/docs/qa/dashboard-v2)

Trong tùy chỉnh, chọn giao diện sáng hoặc tối, bố cục gọn và ngôn ngữ VI/EN. Lựa chọn chỉ lưu trên trình duyệt đang sử dụng.

Đọc tiếp: [Theo dõi PR #24](https://github.com/PhiHungVo00/trading-bot/pull/24)

## Cài và ghép nối Sương Mai

Đây là bản thử của PR #67 (78078c17), không phải bản phát hành. Không cần mua server, nhập khóa sàn hay nạp tiền. Ưu tiên tải gói QA đã đối chiếu bên dưới; GitHub có thể yêu cầu đăng nhập.

Đọc tiếp: [Tải cả Windows, Android và danh mục SHA-256 (đã kiểm)](https://github.com/PhiHungVo00/trading-bot/actions/runs/52331880309/artifacts/18064472799)

### 1. Kiểm tệp trước khi cài

Giải nén ZIP ngoài. So SHA-256 của ZIP Windows và APK bên trong với SHA256SUMS trong gói; nếu khác thì dừng. Hai mã dưới đây là của tệp con, không phải ZIP ngoài.

```console
Windows (ZIP):
83b0b48b17dcc70e6ec243d9bc9a0c4910fa3eba981850ac274394152a5f8bb4
Android (APK):
640e5bf231c20fbaa92d87b4bed3e732956f8751f9d5a463f04e303c84d13a47
```

Mở PowerShell trong thư mục vừa giải nén:

```console
Get-FileHash -Algorithm SHA256 .\Vua-Co-Bac-Windows*.zip
Get-FileHash -Algorithm SHA256 .\Vua-Co-Bac-Android*.apk
```

### 2. Windows x64 hoặc web

Giải nén tiếp ZIP Windows. Chạy Vua Cờ Bạc.cmd (tên tương thích: Start-Paper-Lab.cmd); không cần cài Python. Giữ cửa sổ đó mở. Truy cập http://127.0.0.1:8770/, nhập mã một lần do máy vừa cấp. Chỉ chạy Vua Cờ Bạc - Tin tức.cmd nếu muốn bật nguồn RSS.

Trong Chrome/Edge, dùng nút cài ứng dụng nếu có. PWA mở riêng như ứng dụng, vẫn cần máy chủ đang chạy; không công khai cổng hoặc mã. Chrome 159 trên Windows runner đã thử cài, chạy, đăng xuất và gỡ PWA thành công.

### 3. Android 8+ qua USB

Trên điện thoại thử tin cậy, bật USB debugging và nối với PC đang chạy bot. Dùng Android SDK Platform-Tools; thay ten.apk bằng APK đã đối chiếu. Không ghi đè/gỡ ứng dụng đã cài để vượt cảnh báo chữ ký.

```console
adb install ten.apk
adb reverse tcp:8770 tcp:8770
```

Mở app, chọn máy chủ mặc định, ghép bằng mã riêng. Đây là APK debug, không phải bản Play Store. Sau khi thử, có thể tắt USB debugging. Chưa kiểm trên máy Android vật lý của bạn.

Đọc tiếp: [Kết quả build và Android giả lập](https://github.com/PhiHungVo00/trading-bot/actions/runs/52328677821)

Đọc tiếp: [Kiểm cài PWA thật trên Windows runner](https://github.com/PhiHungVo00/trading-bot/actions/runs/52331880309/artifacts/18063334348)

## Trạm điều khiển: Bot, Thị trường, Cài đặt

Phần điều khiển dùng tiền ảo. Chỉ người có phiên ghép nối mới được thấy dữ liệu riêng và thay đổi trạng thái. Cổng mặc định 8770 cho trạm điều khiển khác với 8766 của dashboard chỉ đọc.

### Lần đầu dùng

1. Ghép nối trình duyệt hoặc Android với máy chủ. Kiểm đúng tên và nguồn cài đặt. Nếu dùng hai thiết bị, cần ghép riêng; mã đã dùng không đăng nhập được lần thứ hai.

2. Trước khi bắt đầu, mở tab Cài đặt rồi chọn Cài đặt mô phỏng. Chọn các mã, khung nến, chiến lược, vốn, phân bổ và giới hạn rủi ro; thành phần giao diện chỉ cho đặt các trường đã được xác thực. Những tham số kỹ thuật khác dùng cấu hình cục bộ theo mục 10.

3. Bắt đầu quan sát. Xem đồng thời yêu cầu chạy, trạng thái worker và thời điểm dữ liệu gần nhất của từng thị trường. Khi có sổ, vào Thị trường → Mở sổ để đọc đường giá/vốn. Chưa có nến mới hoặc đang giữ tiền mặt có thể khiến màn hình không có giao dịch.

4. Tạm dừng để ngừng nhận quan sát mới. Ngắt ghép nối chỉ đăng xuất trình duyệt. Không nút nào trong trạm điều khiển đặt lệnh tiền thật hoặc tự đóng vị thế khi không có giá.

### Dùng bản nguồn thay cho bản portable

```console
py -3 -m tradebot.paper_control --root ./paper-data --worker --open
```

Cấu hình bị khóa sau lần bắt đầu đầu tiên để tránh đổi luật của sổ đã chạy. Dừng phiên cũ, chọn thư mục mới cho thí nghiệm mới; không sửa/xóa lịch sử để đổi số liệu.

Đọc tiếp: [Nguồn và bằng chứng nền tảng](https://github.com/PhiHungVo00/trading-bot/pull/33)

## Ghép nối và đọc trạng thái trên giao diện mới

Hai ảnh từ giao diện web thực tế mang tên Vua Cờ Bạc. Ở màn trước ghép nối, ví dụ công khai được đánh dấu dữ liệu tổng hợp; số vốn của ví dụ này không phải số dư của bạn. Ở màn sau ghép nối, mở tab Bot để xem sổ của phiên và nút hành động chính.

*Vùng đầu màn. Trái: ghép nối, mã để trống. Phải: một phiên mô phỏng trên sổ DEMOUSDT kiểm thử. Ảnh chụp từ Chromium rộng 390 px; không phải ảnh máy Android vật lý. Bằng chứng V3, không phải thiết kế cuối đã duyệt. (ảnh trong bản PDF/Word).*

Bấm Bắt đầu hoặc Tạm dừng trên tab Bot. Trạng thái yêu cầu và trạng thái tiến trình là hai thông tin khác nhau. Nếu đang chờ hoặc hiển thị dữ liệu cũ, đọc dấu thời gian thay vì giả định bot đang nhận giá. Không có thao tác đặt lệnh thật.

Đọc tiếp: [Trạm điều khiển, mã nguồn và kiểm chứng](https://github.com/PhiHungVo00/trading-bot/pull/33)

Đọc tiếp: [Video quay trước khi thay nhận diện](https://github.com/PhiHungVo00/trading-bot/tree/52791f7e2c62deb20f473b108b8562a1edb6d3ff/docs/qa/walkthrough)

## Dùng bản mẫu có giao dịch khi không có mạng

Đã vào main (PR #27). Đọc hình và số liệu ví dụ theo nhãn synthetic.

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

Đã vào main (PR #32). Chẩn đoán ngoại tuyến chỉ mô tả ảnh chụp đã cung cấp, không tải báo giá riêng tư, không phát tín hiệu mua bán. Ví dụ đóng gói dùng dữ liệu tổng hợp.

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

Đã vào main (PR #28). Bộ ước lượng khớp lệnh taker đối chiếu bước giá, bước số lượng và giá trị tối thiểu theo thông tin công cụ. Ví dụ, số lượng không hợp bước sẽ bị từ chối mặc định. Nếu chọn làm tròn xuống, bộ kiểm phải xét lại giá trị tối thiểu. Không giả định phần khối lượng thiếu chắc chắn khớp ngoài sổ lệnh đã ghi.

Đọc tiếp: [Giới hạn trong bộ ước lượng độ sâu](https://github.com/PhiHungVo00/trading-bot/pull/28)

### Ba chiến lược spot đóng gói riêng

Đã vào main (PR #30). Phát lại một mã, không vay hay bán khống. Channel-breakout so giá đóng với kênh giá trước đó. Volatility-momentum điều tiết tỷ trọng theo động lượng và biến động đã quan sát. Periodic-rebalance đưa tỷ trọng về mục tiêu định kỳ. Ba phương pháp này thuộc bộ thử riêng, không mặc định đưa vào đăng ký bảy quy tắc của mục 9.

```console
py -3 -m tradebot.spot_cli --demo --strategy channel-breakout
```

Đọc tiếp: [Cú pháp và giới hạn của bộ spot](https://github.com/PhiHungVo00/trading-bot/pull/30)

### Hai chân giao dịch và chênh lệch cơ sở

Đã vào main (PR #29). Mô-đun nghiên cứu riêng so giao dịch cặp spot tỷ lệ cố định và giao dịch mua spot, bán hợp đồng vĩnh cửu. Hai phía phải có báo giá, độ sâu và cùng mốc; mô hình tính spread, trượt giá, phí cùng funding hoặc chi phí vay khi cần. Giả định hai chân cùng khớp toàn bộ tại khung kế tiếp. Không mô phỏng rủi ro phải đợi chân thứ hai; chưa nối các quy tắc này vào bot chạy tiến.

Đọc tiếp: [Ví dụ phát lại nhiều thị trường](https://github.com/PhiHungVo00/trading-bot/pull/29)

## Kiểm tra đòn bẩy mà không chọn kết quả đẹp

Đã vào main (PR #31). Dự án giữ nguyên trước tổ hợp 9 cặp tham số SMA, 5 mức đòn bẩy từ 1× đến 10× và 2 mức chi phí; tổng cộng 90 lần mô phỏng trên mỗi tập đã lưu. Các giá trị này dùng để thử độ nhạy chứ không phải đề xuất mức đòn bẩy.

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

Đọc tiếp: [Video giải thích 180 ca và các mức đòn bẩy](https://github.com/PhiHungVo00/trading-bot/tree/676476ef0ac0421706e9db53bc0a6f14873c7ea3/docs/qa/risk-study)

## Khi nào nên đứng ngoài trong nghiên cứu?

Đã vào main (PR #34). Bộ lọc ngoại tuyến trả về họ chiến lược đủ điều kiện nghiên cứu tại một thời điểm, không đưa khuyến nghị giao dịch. Nó chỉ dùng nến đã đóng và bằng chứng có trước hoặc đúng mốc đánh giá.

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

PR #35 đã vào main trong đợt tích hợp #43. Chương trình thử ngoại tuyến độc lập. Nếu một biến thể trông tốt vì đã được chọn sau hàng loạt lần thử, lãi trên tập phát triển không tự chứng minh nó tốt hơn. Dùng phần thời gian chưa được xem để thử một lần, sau khi khóa phương án.

### Quy trình có thể lặp lại mà không dùng lại dữ liệu tương lai

1. Tách dữ liệu theo thời gian cho cùng mã, khung và sàn. Một người giữ riêng đoạn cuối. Ghi cố định phiên bản dự án, danh sách chiến lược, chiến lược đối chứng, phí, vốn và mã nhận dạng của tập cuối trước khi so kết quả.

2. Chọn trên tập huấn luyện rồi xác nhận trên đoạn kiểm tra kế tiếp. Lệnh select không mở tệp cuối. Chỉ ứng viên đạt các sàn kiểm thử có thể được chọn làm phương án duy nhất.

```console
py -3 -m tradebot.candidate_gate select manifest.json development.json
```

3. Ghi nhận quyền dùng một lần trong cùng sổ SQLite trước khi mở holdout. Sổ chặn dùng lại tập đã ghi hoặc khoảng thời gian trùng của cùng mã. Nếu lỗi sau khi đã ghi quyền, phần thời gian đó vẫn được coi là đã sử dụng; không làm mới sổ để thử lại.

4. Đọc kết quả sau phí cạnh chiến lược hiện hành và phương án giữ tiền. Xem số giao dịch, mức sụt giảm, lần dừng rủi ro và thanh lý. Dữ liệu tổng hợp hoặc tự tạo không thể tạo đề nghị thay cấu hình. Người xem duyệt đúng bằng chứng; chương trình không tự triển khai, tự đặt lệnh hoặc thay cấu hình.

Đọc tiếp: [Hướng dẫn chuẩn bị manifest và sổ kiểm chứng](https://github.com/PhiHungVo00/trading-bot/blob/a5e4db3cc24f3f6bd73f56bff4a5d5e9384e105c/docs/CANDIDATE_GATE.md)

## So sánh các quy tắc trong Strategy Lab

Đang ở nhánh PR #37 tại mốc 16:28 ICT ngày 28/12/2026. Đây là phòng thử trong trình duyệt, không phải màn điều khiển phiên đang chạy. Màn Lab có tên Vua Cờ Bạc và nhân vật chibi; đây là riêng màn thử chiến lược, không xác nhận diện mạo của các màn khác. Có thể phát lại ngoại tuyến. Windows cũng có thể mở scripts\Open-Strategy-Lab.cmd.

```console
py -3 -m tradebot.strategy_lab --port 8767
```

Mở http://127.0.0.1:8767/lab/ trên chính máy vừa chạy lệnh. Chọn Spot hoặc Futures và một bộ dữ liệu. Bộ mặc định là nến tổng hợp, không phải thị trường trực tiếp.

### Thử công bằng trong ba bước

1. Chọn tối đa bốn quy tắc khác nhau trong cùng một chế độ. Spot: mua và giữ, SMA, RSI. Futures: theo xu hướng, luôn long, luôn short hoặc giữ tiền mặt. Không so spot và futures như một sổ chung.

2. Điền vốn ban đầu, phân bổ, phí và trượt giá; với futures còn có đòn bẩy, ký quỹ và ngưỡng sụt giảm. Mỗi quy tắc có ví ảo riêng. Chọn cùng số nến làm nóng, ít nhất bằng mức lớn nhất các quy tắc cần.

3. Chạy mô phỏng. Đọc cả vốn, mức sụt giảm, số giao dịch thắng/đã đóng, phí, funding và thanh lý. So với giữ tiền; đừng chỉ chọn ô lãi cao nhất. Kết quả giữ nguyên thứ tự đã chọn, không tự xếp hạng, nâng đòn bẩy hoặc đưa vào bot.

Chủ máy có thể nạp CSV spot hoặc JSON futures khi khởi động. Web không tự mở đường dẫn hệ thống, không cần khóa, không gọi sàn. Tải JSON để lưu kết quả. Ctrl+C để kết thúc. Phòng thử hiện mở cục bộ; đừng mở cổng ra Internet để dùng trên điện thoại.

Đọc tiếp: [Cú pháp đầu vào, dữ liệu và giới hạn Strategy Lab](https://github.com/PhiHungVo00/trading-bot/blob/9b8ce81aa0794356d259eee0fe29159953072597/docs/STRATEGY_LAB.md)

## Thực hành đọc biểu đồ so sánh trên web

Ảnh dưới chụp trực tiếp Strategy Lab trên Chromium rộng 1.280 px. Mẫu DEMOUSDT dùng nến giá giả lập, vốn ảo, warmup chung. Không phải ảnh tài khoản, dữ liệu trực tiếp hay bản phát hành cuối trên Android.

*Quan sát nhãn mô phỏng, nguồn dữ liệu và đường vốn của từng quy tắc trước khi đọc kết quả ròng. Hình được cắt ở phần đầu màn để chữ và biểu đồ rõ khi in. (ảnh trong bản PDF/Word).*

Đừng nhìn riêng màu xanh của số dương: đọc số giao dịch đã đóng, drawdown, phí/funding, điều kiện thanh lý và thời gian của mẫu. Với quy tắc chưa có vị thế đóng, tỷ lệ thắng hiển thị dấu gạch thay vì 100%.

Đọc tiếp: [Hướng dẫn làm lại trên máy của bạn](https://github.com/PhiHungVo00/trading-bot/pull/37)

## Kiểm kết nối sàn Demo, không đặt lệnh

Sổ paper trên máy khác với ví ảo do sàn cấp. Dự án có một cổng chỉ đọc để kiểm endpoint Binance USDⓈ-M Demo; không tự chuyển qua sàn thật nếu endpoint bị chặn, mất mạng hoặc trả lỗi.

### Không tài khoản, không khóa

```console
py -3 -m tradebot.demo_exchange
```

Lệnh chỉ đọc đồng hồ và mark price của BTCUSDT. Xem thời gian quan sát, giá còn mới không, account_checked và orders_submitted. Mốc kiểm trong repo ngày 28/12/2026 lúc 07:30 UTC ghi nhận endpoint công khai có trả dữ liệu; không đọc ví riêng và không gửi lệnh. Đó không phải bằng chứng giá hiện tại.

### Tùy chọn cho chủ tài khoản Demo

Chỉ khi sàn cho phép ở nơi bạn sử dụng: tự đăng nhập Binance Demo và dùng khóa riêng cho Demo, chỉ cấp quyền đọc. Trên máy của chính bạn chạy lệnh dưới và điền vào các ô nhập ẩn; không đưa khóa vào câu lệnh, log, GitHub hay chat. Nếu không dùng nữa, thu hồi khóa.

```console
py -3 -m tradebot.demo_exchange --account
```

Ví thiếu dòng USDT khác với số dư 0; kiểm số dư thành công cũng không phải chứng minh đã khớp giao dịch. Dự án không cung cấp quyền rút tiền và không đặt lệnh demo hoặc thật qua cổng này.

Đọc tiếp: [Hướng dẫn và giới hạn của cổng chỉ đọc](https://github.com/PhiHungVo00/trading-bot/blob/78599a8c28369e29bf52163e79cf60dc23eeebe0/docs/DEMO_EXCHANGE.md)

Đọc tiếp: [Tài liệu chính thức: môi trường thử Futures USDⓈ-M](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/general-info)

## Nhận diện đã chọn và phạm vi bản minh họa

Vua Cờ Bạc là tên chủ dự án chọn cho sản phẩm mô phỏng. Tên không thay đổi mục đích: không có chức năng nạp tiền, mua bán thật hoặc bảo đảm thắng. Ảnh và bản tải mang nhãn Paper Lab trong sổ tay này là bằng chứng chức năng ở phiên bản trước, không phải bản vẽ lại đã hoàn thành.

### Máy tính, web và điện thoại không dùng một bố cục kéo giãn

Windows và web rộng cần dành chỗ cho biểu đồ, vị thế, số dư, giới hạn rủi ro cùng dấu thời gian. Điều khiển thiết yếu phải dễ tìm bằng chuột và bàn phím, có trạng thái đang chờ/đã áp dụng và không che khuất thông tin.

Android ưu tiên một việc mỗi màn: xem vốn ảo và độ mới dữ liệu, xem chi tiết hoặc mở cài đặt. Nút cần nhãn dễ hiểu và dễ chạm; không dùng riêng màu xanh/đỏ để báo trạng thái. Kích thước web mô phỏng không thay thế việc thử ghép nối, USB và cảm ứng trên điện thoại thật.

Robot nhỏ đội vương miện là hình V3 đã thử, được yêu cầu thay. Concept SVG SD #46 cũng bị từ chối. Lúc 18:44 ngày 28/12, chủ dự án đã chọn hướng A Sương Mai với raster nguyên bản nền trong suốt ở #49 (b1edb02d). Đây là phê duyệt hướng nhân vật, không phải phê duyệt toàn bộ giao diện. Ảnh minh họa cũ giữ để đối chiếu, chưa thay bằng ảnh app mới khi không có QA.

Quy tắc bàn giao: thay đổi chức năng cần qua kiểm thử đầu-cuối (E2E) trên luồng thật trước khi gộp. Ảnh chứng minh màn chạy được, không chứng minh mọi luồng đã hoàn tất, đã được chủ dự án duyệt hoặc đã phát hành. Bộ thu, màn tin và E2E cục bộ đã có minh chứng tại các nhánh; tình trạng tin thật, UI và tích hợp cuối đọc ở mục 27–31.

Đọc tiếp: [Video và hình đã quay của giao diện trước](https://github.com/PhiHungVo00/trading-bot/tree/52791f7e2c62deb20f473b108b8562a1edb6d3ff/docs/qa/walkthrough)

Đọc tiếp: [Nhân vật A Sương Mai đã chọn, PNG gốc đúng phiên bản](https://github.com/PhiHungVo00/trading-bot/blob/b1edb02dff2400932d87df78e9b678aa00e2fd5e/docs/qa/vcb-anime-art-direction/suong-mai-master.png)

Đọc tiếp: [Cổng kiểm riêng Sương Mai trước gộp, còn nháp](https://github.com/PhiHungVo00/trading-bot/pull/64)

## Sổ trên màn rộng: đọc vốn, giá và vị thế

Trong Thị trường mở sổ theo mã; chọn Giá để xem nến, Vốn để xem đường vốn. Bản xem trước Sương Mai #70 dưới đây giữ số liệu mô phỏng và cảnh báo dữ liệu cũ. Dashboard chỉ đọc; điều khiển ở tab Bot.

*Chromium 1280 px, #70 ed60fbac. DEMOUSDT là mẫu 240 nến dựng sẵn, 17 lần khớp, 8 vị thế đóng; còn Short mô phỏng. Giá đánh dấu cũ, không phải dữ liệu hiện tại hoặc lợi nhuận tiền thật. (ảnh trong bản PDF/Word).*

Đổi số nến hiển thị, mở Giao dịch/Rủi ro để đọc phí, drawdown, funding và cảnh báo ít mẫu; không làm thay đổi sổ đã ghi. Màu và ngôn ngữ chỉ đổi cách trình bày.

Đọc tiếp: [Preview #70 và clip trước/sau](https://github.com/PhiHungVo00/trading-bot/tree/ed60fbacc1f177081274d6f4a3aa24ac8fdc3626/docs/qa/suong-mai-dashboard-control)

## Điện thoại: tìm sổ và điều chỉnh phiên chưa bắt đầu

Mỗi mã trong Thị trường có sổ riêng. Cài đặt trước lần bắt đầu đầu tiên; nếu đã chạy, khóa thông số, giữ lịch sử và dùng phiên/thư mục mới. Không cộng sổ độc lập như ví chung.

*Hai ảnh #70, 390 px: Thị trường VI và Cài đặt EN/dark. Giao diện preview, không phải bản phát hành; nhãn DEMOUSDT synthetic, cấu hình khóa khi đã chạy. (ảnh trong bản PDF/Word).*

Đọc tiếp: [Bằng chứng #70 đủ chiều rộng](https://github.com/PhiHungVo00/trading-bot/pull/70)

## Nguồn tin chính thức và cách nhận biết lúc lỗi

Bộ thu ở PR #44, chưa gộp tại mốc 1.4. Chỉ dùng ba nguồn công khai đã định sẵn: công bố chính sách tiền tệ Federal Reserve, press release SEC và trạng thái sự cố Kraken. Đây không phải toàn bộ tin crypto. Không dùng mạng xã hội, không crawler vượt cấm, không lấy bài đầy đủ, không đặt lệnh.

```console
py -3 -m tradebot.official_news --once
py -3 -m tradebot.official_news --every 300
```

Mỗi vòng lưu SQLite hữu hạn, tự loại lịch sử quá 14 ngày và thay snapshot JSON nguyên tử trong run/market-news.json. Gọi sau ít nhất 5 phút, phụ thuộc thời điểm nguồn đưa thông báo; không gọi là tức thời. Cờ --offline chỉ lấy cache; Ctrl+C dừng. Không đưa SQLite của bạn lên GitHub. Mỗi nguồn có deadline tiến trình 12 giây gồm DNS/TLS/header/body, từ chối IP riêng, reserved và địa chỉ IPv6 chuyển đổi; DNS mock và header chậm đã có test hồi quy. Không tự thử lại hoặc dùng mirror khi nguồn bị chặn.

### Đọc đúng trạng thái trước khi phân tích

ok = các nguồn đã chọn vừa trả feed hợp lệ, chưa chắc có bài mới; partial = nguồn hoặc dòng bị lỗi; stale = lần kết nối thất bại còn lịch sử; error = lỗi và không có lịch sử; offline = không truy cập mạng. Dòng cũ không được đổi ngày quan sát để giả thành tin mới.

Lượt nguồn chính thức ngày 28/12/2026 09:38:06 UTC tại máy phát triển: cả ba nguồn báo lỗi, 0 bài, chưa có lần đọc thành công. Không thử qua máy chủ trung gian hoặc né hạn chế. Mã mới cho biết nhóm lỗi DNS/TLS/HTTP; chủ máy có thể thử một lần bằng lệnh trên khi được phép.

Đọc tiếp: [Nguồn và hướng dẫn collector](https://github.com/PhiHungVo00/trading-bot/pull/44)

Đọc tiếp: [JSON lỗi thật đã lưu](https://github.com/PhiHungVo00/trading-bot/blob/dbd598fb764c4c64ae54bd91cbc86e54cbbb316f/docs/qa/official-news/cloud-error-20261228.json)

## Màn Tin tức: tin trống cũng là kết quả hợp lệ

PR #41 có trình đọc web cục bộ. Cấu hình tệp JSON collector đã tạo; không gửi nội dung tin để AI tự giao dịch. Trình đọc không tự gọi mạng, kiểm dữ liệu cũ/không hợp lệ và lọc tiêu đề, nhà xuất bản, loại tin, tên mã nếu nguồn có xác nhận.

```console
py -3 -m tradebot.market_news_ui --feed run/market-news.json --port 8769
```

Mở http://127.0.0.1:8769/news/ trên máy đang chạy; khi có collector ghi mới, làm mới để xem. Không công khai cổng local.

*Ảnh Chromium 1280 px đọc đúng snapshot nguồn thật báo error và không có bài, không thay bằng tin giả. Giao diện đang chờ duyệt/thay đổi. (ảnh trong bản PDF/Word).*

Mẫu qua HTTP cục bộ là dữ liệu synthetic, không bấm vào như bài tin công bố thật. Bộ kiểm đánh dấu như vậy ngay trong snapshot.

Đọc tiếp: [UI, cách dùng và kiểm thử](https://github.com/PhiHungVo00/trading-bot/pull/41)

## Tin không biến thành tín hiệu dự báo hoặc lệnh

Bộ đánh giá sự kiện ở #39 chỉ đọc metadata có bằng chứng: nguồn chính thức đúng loại sự kiện, phạm vi sàn/mã, thời điểm công bố, quan sát, diễn ra và hết hiệu lực. Tiêu đề hoặc một từ khóa không đủ để kết luận mua bán hay rủi ro thấp. Nếu thiếu, trả không đủ bằng chứng; mẫu synthetic chỉ dùng học cách đọc.

Lõi nghiên cứu #43 đã gộp #29–32, #34–35 sau kiểm combined 558 test, 441 subtest và từng E2E. Bộ thu #44 hardening head 6ce8274 kiểm 75 ca riêng, 633 test +441 subtest trên main kết hợp; hosted CI và security xanh. Chặn NAT64/IPv6 special và deadline child 12s. Không có lần đọc nguồn chính thức thành công từ cloud. Tin, bộ đánh giá và UI vẫn từng PR và chờ kiểm tích hợp. Quy tắc repo yêu cầu E2E trước gộp.

### Hiểu nguyên tắc đánh giá ngoài mẫu

Cảnh báo sự kiện và điều kiện thị trường chỉ là bộ lọc kiểm soát rủi ro của mô phỏng. Không có cơ sở tuyên bố một tin chắc chắn làm giá tăng hay giảm. Muốn nghiên cứu, phải giữ timestamp thời điểm thực sự biết tin, chọn trước khoảng kiểm, điều kiện chi phí và quy tắc đứng ngoài; không dùng lại holdout để chọn tham số.

Đọc tiếp: [Bộ đánh giá sự kiện](https://github.com/PhiHungVo00/trading-bot/pull/39)

Đọc tiếp: [Đợt tích hợp kiểm thử lõi](https://github.com/PhiHungVo00/trading-bot/pull/43)

Đọc tiếp: [Bộ E2E nghiệm thu độc lập đang hoàn thiện](https://github.com/PhiHungVo00/trading-bot/pull/42)

## Một trạm duy nhất: phiên ghép nối và năm tab

Mốc lịch sử: các thông tin dưới đây mô tả PR #45. Kết quả mới của bản tích hợp Sương Mai nằm ở mục 40, các gói tải dùng ở mục 12.

### Năm điểm đến trong cùng phiên

Bot: bật hoặc tạm dừng quan sát và xem trạng thái worker. Thị trường: các sổ đã mô phỏng. Chiến lược: chạy so sánh trên dữ liệu đã có, không áp dụng quy tắc vào bot đang chạy. Tin tức: đọc snapshot cục bộ, hiện lỗi hoặc offline nếu chưa được cập nhật. Cài đặt: điều chỉnh phiên trước lần bắt đầu.

Nhánh đang dùng một origin cùng phiên ghép nối, giữ trạng thái quyền và kiểm logout. Không công khai token, không đưa địa chỉ websocket hay đường truyền tùy ý vào trình duyệt. E2E trình duyệt 320/390/1280 px đã chạy; kiểm từ chối xác thực, Origin/JSON và báo cáo. Ở mốc #45 chưa có bằng chứng Windows/Android trên cùng bản mã.

Đã đồng bộ VI/EN Lab và News, kiểm 320/390/1280 px. Ca lỗi trước là body GET/HEAD không hợp lệ, locator tên VI bị bỏ sót và màu trung gian thiếu tương phản khi đổi theme. Đã sửa đúng nguyên nhân, giữ assertions; hosted E2E đúng head 1989972c xanh. Kiểm kỹ thuật không thay cho phê duyệt thiết kế. Khi có bản package khác, kiểm lại Windows/Android trên cùng SHA; không chuyển mô phỏng thành giao dịch thật.

Đọc tiếp: [Phạm vi và trạng thái tích hợp](https://github.com/PhiHungVo00/trading-bot/pull/45)

Đọc tiếp: [Bằng chứng E2E/CI của bản tích hợp](https://github.com/PhiHungVo00/trading-bot/actions/runs/52273691324)

Đọc tiếp: [Cổng kiểm package native tích hợp](https://github.com/PhiHungVo00/trading-bot/pull/50)

## Tự cập nhật tin: chỉ khi chủ máy chủ động bật

PR #48 giữ mặc định không gọi tin trực tiếp. Exact 38744d4: 715 test + 441 subtest cục bộ, coverage 92,02%/87,59% branch; browser 320/390/1280 và core CI xanh. Lúc đầu Android smoke đỏ. Gate phụ thuộc #54 exact dcbf7166 đã sửa thao tác ghép nối và cuộn logout, cài đúng APK đủ năm tab; chi tiết ở mục 35. Chưa có nguồn tin bên ngoài thành công hoặc bản UI được duyệt.

### Bật trên host, không phải trên từng điện thoại

```console
py -3 -m tradebot.paper_control --root run/practice --open --collect-news
```

Lệnh trên cấu hình riêng khâu tin; muốn worker bot đồng thời, xem mục 13 về --worker và tránh hai worker cùng sổ. Windows có Start-Paper-Lab-with-News.cmd riêng. Launcher thường không bật tin. Android/Web ghép nối vào host đã chọn, không tự thu thập và không được nhập URL/đường dẫn bất kỳ. Không chạy --collect-news cùng --news-file; không dùng cùng một thư mục cho nhiều collector.

Khi host đã bật tùy chọn, Cài đặt mới hiện công tắc thật Bật/Tạm dừng; nếu chưa provision thì chỉ hiện hướng dẫn. Tạm dừng chặn nguồn tiếp theo; yêu cầu đã bắt đầu có thể hoàn tất. Tiếp tục giữ khoảng cách tối thiểu 300 giây, cả khi khởi động lại. Có thể thêm --news-every 300 (hoặc lâu hơn).

Tệp lưu ở ROOT/news: sổ headline, feed JSON, dấu lượt chưa hoàn tất và khóa host. Một collector mỗi root. Lượt mới lỗi vẫn giữ ngày gốc; bỏ nhãn sự kiện nếu SHA/timestamp không khớp. Dấu lỗi còn qua restart/crash. Giao diện đọc snapshot mỗi 30 giây. Nguồn thật vẫn lỗi; mẫu local ghi synthetic.

Đọc tiếp: [Cấu hình và giới hạn tính năng](https://github.com/PhiHungVo00/trading-bot/pull/48)

Đọc tiếp: [Bằng chứng browser E2E đúng bản auto-news](https://github.com/PhiHungVo00/trading-bot/actions/runs/52276445296)

Đọc tiếp: [Kiểm app/Windows/APK của nhánh auto-news](https://github.com/PhiHungVo00/trading-bot/actions/runs/52276445521)

Đọc tiếp: [Gate native đã sửa trên PR phụ thuộc #54](https://github.com/PhiHungVo00/trading-bot/actions/runs/52279633238)

## Tăng tỷ lệ thắng có làm vốn tăng không?

Nghiên cứu #55 và #56 dùng hai tập BTC perpetual đã xem trước đó: 100 ngày khung 1h và tháng 12 khung 4h. Không phải tập kiểm định độc lập. Các quy tắc được ghi trước trên GitHub, giữ cùng tài khoản ảo và phí/trượt giá hai chiều; chỉ khảo sát chứ không thay chiến lược đang dùng.

### Thay quy tắc đóng vị thế (#55): 16 ca

| Mẫu 1h (115 lần đóng) | Tỷ lệ thắng | Lãi/lỗ ròng |
|---|---|---|
| SMA 8/24, đối chiếu | 30,43% | +1,139% |
| Chốt mục tiêu ATR gần | 41,74% | −2,091% |
| Mục tiêu cân bằng | 40,00% | −2,611% |
| Bám xu hướng (trailing) | 37,39% | −0,788% |

Chốt gần tăng tỷ lệ thắng nhưng profit factor (tổng lãi chia tổng lỗ) chỉ 0,620; kỳ vọng −1,818 USDT ảo mỗi vị thế đóng. Khi gấp đôi chi phí, 8/8 ca âm trên hai tập. Không chọn phương án từ tỷ lệ thắng cao hơn.

### Lọc điểm vào lệnh (#56): 20 ca

| Kịch bản | Thắng/đóng | Lãi/lỗ ròng |
|---|---|---|
| 1h, SMA 8/24 đối chiếu | 35/115 | +1,139% |
| 1h, bộ lọc z1/cost2 | 29/88 | +2,38% |
| 1h, cùng bộ lọc, chi phí ×2 | 23/79 | +1,36% |
| 4h tháng 12, cùng bộ lọc | 1/7 | −1,90% |

Bộ lọc 1h có drawdown 2,89%, nhưng cả các ứng viên đều trượt cổng đã định trước trên hai tập. Chưa có ứng viên được tự kích hoạt, không đặt lệnh hoặc đổi cấu hình đang chạy.

Đọc tiếp: [Quy tắc đóng và đủ 16 ca](https://github.com/PhiHungVo00/trading-bot/pull/55)

Đọc tiếp: [Điểm vào và đủ 20 ca](https://github.com/PhiHungVo00/trading-bot/pull/56)

## Đọc lợi nhuận, chi phí và độ tin cậy cùng lúc

PR #58 phát lại đúng 180 ca của nghiên cứu độ nhạy #31 và bổ sung 16 so sánh cố định cùng hai mốc tiền mặt: 198 dòng. Đây vẫn là dữ liệu đã biết; không dùng để chọn lại bot. Mốc không giao dịch có win rate chưa xác định.

| Chẩn đoán | Kết quả lịch sử mô phỏng |
|---|---|
| SMA 8/24, 1h 1× | 35/115 thắng, +1,139% ròng. Trung bình thắng +27,78 USDT, thua −10,73 USDT; kỳ vọng +0,99 USDT/đóng. |
| SMA 8/24, chi phí ×2 | 29/115 thắng, −1,152% ròng, kỳ vọng −1,00 USDT. Cả 45/45 ca stress 1h âm. |
| Reversal-5, 4h | 14/25 thắng (56%), nhưng −1,749% ròng. Mẫu chưa đủ 30 lần đóng. |
| Toàn bộ 4h và cổng chi phí | 90/90 ca 4h âm, 18 ca thanh lý. Tất cả 90 cặp chi phí trượt cổng. |

### Vì sao phải tính cả phần lỗ và số lượng lệnh?

Kỳ vọng mỗi lần đóng ≈ xác suất thắng × mức thắng trung bình − xác suất thua × mức lỗ trung bình. Dùng lãi/lỗ sau phí, funding và trượt giá theo mô hình. Mức tăng vốn, drawdown, thanh lý, số mẫu và thời gian đứng ngoài phải đọc chung. Một tỷ lệ thắng cao không cứu được phân bố lỗ quá lớn.

Các khoảng Wilson chỉ là tham khảo với giả định lần giao dịch độc lập; moving-block bootstrap giữ cụm theo thứ tự nhưng không phải khoảng dự báo tương lai. Dữ liệu đã xem không phải holdout mới. Giữ nguyên kết quả xấu, không thử nhiều cấu hình rồi chỉ công bố cấu hình đẹp.

Mốc chấp nhận 90% thắng chưa đạt, không phải bảo đảm. Ba nghiên cứu tiếp theo #60–62 đã chạy trên dữ liệu đã biết và không ca nào đủ chuẩn; xem mục 36–37. Không tự kích hoạt hoặc gọi 90% từ vài lần thắng.

Đọc tiếp: [Báo cáo, toàn bộ bảng số và nguồn nghiên cứu](https://github.com/PhiHungVo00/trading-bot/pull/58)

Đọc tiếp: [Cổng đánh giá ứng viên chỉ đề xuất, không kích hoạt](https://github.com/PhiHungVo00/trading-bot/pull/35)

Đọc tiếp: [Video kết quả nghiên cứu có lời tiếng Việt, không phải giao dịch thật](https://github.com/PhiHungVo00/trading-bot/pull/59)

## Chuẩn bị dữ liệu độc lập mà không xem trước kết quả

PR #57 mới cung cấp phương pháp/kiểm dữ liệu tại máy giữ tệp, chưa có archive Kraken thật. Tài liệu Kraken xác nhận có archive OHLCVT theo quý; một yêu cầu HEAD đến archive Q2/2026 từ cloud timeout 8,002 giây, không nhận byte hay hash thật. Không thử đường vòng, không thay dữ liệu khác để báo thành công.

| Nguồn hoặc thời đoạn | Phạm vi đúng |
|---|---|
| Kraken spot BTC/USD, ETH/USD 1h, Q2/2026 | 2.184 giờ dự kiến mỗi cặp; khác sàn nhưng trùng lịch nghiên cứu Binance đã biết. Chỉ là kiểm tra chuyển giao, không phải holdout mới. |
| Q1/2027 UTC, hai cặp 1h | 2.160 giờ dự kiến mỗi cặp, còn ở tương lai; chỉ là đề xuất giữ lại. Đóng băng chiến lược/chi phí/warmup rồi mới nhận dữ liệu hoàn chỉnh. |
| Coinbase, OKX, Bitstamp | Coinbase không dùng do giới hạn điều khoản AI/thuật toán; OKX/Bitstamp chỉ xem xét khi quyền sử dụng phù hợp. Không nguồn nào đã tải. |

### Kiểm tệp riêng, chỉ xuất siêu dữ liệu

Chạy trên máy giữ dữ liệu được phép, ngoài worktree Git. Dùng đúng member theo manifest; không khai thác giá trước khi protocol khóa. Không đưa archive, CSV, biểu đồ hay kết quả dẫn xuất từ nguồn hạn chế vào repo công khai.

```console
py -3 -m tradebot.independent_data_audit --csv PRIVATE/XBTUSD_60.csv --pair BTC/USD --interval 3600 --start-utc 2026-04-01T00:00:00Z --end-utc 2026-07-01T00:00:00Z
```

Kiểm hash, khoảng UTC, đúng cặp, duplicate và tất cả khoảng thiếu; exit 2 nếu tệp lỗi/thiếu. Giữ phiếu lưu giữ riêng. Phí mô phỏng đã nêu trước 80 bps + trượt 10 bps mỗi phía, stress 160+20; không coi là phí Q2 thực hay mức tài khoản. Spot không chứng minh funding/thanh lý futures.

Đọc tiếp: [Quy trình, điều khoản theo hãng, reservation và fixture](https://github.com/PhiHungVo00/trading-bot/pull/57)

Đọc tiếp: [Kraken công bố archive và SHA của bộ đầy đủ](https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data)

Đọc tiếp: [Điều khoản thị trường Coinbase](https://www.coinbase.com/legal/market_data)

## Trạm năm tab: gate thiết bị mới đã đạt

PR #54 phụ thuộc #48, head dcbf7166. Sau khi sửa harness dùng nút Ghép nối thật và cuộn tới Ngắt ghép nối, cổng 4/4 app jobs đã xanh, core CI 5/5 và E2E browser độc lập xanh. Đây là sửa bước kiểm, không thay UI đã bị yêu cầu thiết kế lại.

### Có thể tải chính gói đã kiểm, nhưng chưa phát hành

| Bề mặt | Bằng chứng đúng commit |
|---|---|
| Windows x64 | Gói portable đã chạy smoke, host còn hoạt động và lưu trạng thái đúng. |
| Android 8+ debug | Giả lập API 35 cài đúng APK; ghép nối, duyệt năm tab, Bắt đầu/Tạm dừng và logout. Kiểm news chưa provision (tắt mặc định). |
| Web / wheel | Cài sạch, kiểm browser 320/390/1280, 41 ca độc lập và các bước phiên/điều hướng. |

Cổng này không thử smartphone vật lý, VPN thật, thu nguồn RSS ngoài thành công, giao dịch sàn hoặc bản ký phát hành. Luồng bật/tạm dừng tự thu tin bằng fixture vẫn được kiểm ở #48. Không dùng artifact cũ làm bằng chứng giao diện cuối.

Đọc tiếp: [Gate native #54](https://github.com/PhiHungVo00/trading-bot/actions/runs/52279633238)

Đọc tiếp: [Core CI #54](https://github.com/PhiHungVo00/trading-bot/actions/runs/52279633337)

Đọc tiếp: [Browser E2E #54](https://github.com/PhiHungVo00/trading-bot/actions/runs/52279633331)

Đọc tiếp: [Windows portable thử nghiệm (8cd9512)](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281299011/artifacts/18044587071)

Đọc tiếp: [APK debug thử nghiệm (8cd9512)](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281299011/artifacts/18044876334)

Đọc tiếp: [Ảnh/video Android giả lập (8cd9512)](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281299011/artifacts/18043268352)

Gate tăng cường #54 exact 8cd9512 cũng xanh 4/4 paper-apps, core và browser độc lập. Đã xác minh tải biểu đồ, ghép nối và logout thật. Đây là bằng chứng mới đúng bản giao diện trước khi Sương Mai tích hợp, không thay cổng kiểm riêng UI mới.

Đọc tiếp: [Gate tăng cường 8cd9512](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281299011)

Đọc tiếp: [Clip Android cập nhật](https://github.com/PhiHungVo00/trading-bot/pull/52)

## Lọc theo độ tin cậy và chế độ thị trường

Đợt nghiên cứu 90% thứ hai dùng quy tắc khóa trước, trên hai tập lịch sử BTC futures đã xem. Không tự chỉnh ngưỡng sau kết quả. Không có dữ liệu độc lập mới. Tất cả các nhánh vẫn riêng, không kích hoạt bot hoặc giao dịch thật.

### Độ tin cậy chọn lọc (#60): khi không đủ chứng cứ thì không giao dịch

| Kiểm trước chi phí / độ tin cậy | Kết quả |
|---|---|
| Baseline 1h không lọc | 18/43 = 41,86%, +1,622% ròng; stress 16/43, +1,188%. |
| Cả bốn ứng viên chọn lọc | 0 lần đóng trên 43 epoch 1h và 4 epoch 4h; win rate không xác định, lợi nhuận 0%, coverage 0%. |
| Hỗ trợ của mẫu | Bin calibration cao nhất 37,5% ở 1h; 4h thiếu mẫu. Không được chọn tín hiệu. |

### Chế độ và xác nhận nhiều chỉ báo (#61): 0/20 ca đạt

| Mẫu 1h hoặc 4h | Quan sát mô phỏng sau chi phí |
|---|---|
| SMA đối chiếu 1h | 113 nonterminal đóng, 30,09% thắng, +0,716%. |
| Trend theo regime / xác nhận kép | 52/32 nonterminal đóng; 25%/28,13% thắng, −0,715%/−0,215%. |
| Regime-switch 1h | 533 nonterminal, 34,52%, −6,391%; chi phí ×2 dừng drawdown ở −9,961%. |
| Hai biến thể 4h | 1 trên 1 thắng, coverage 1,19%, Wilson lower 26,99%. Mẫu thiếu, không kết luận 100%. |

Cổng full yêu cầu thanh khoản/chi phí có bằng chứng; thiếu depth/spread thì đứng ngoài. Thử chỉ giá mang tính giả định, không tín hiệu hợp lệ. Cả #60 và #61 đã kiểm CI/security, không chứng minh hiệu suất tương lai.

Đọc tiếp: [Đủ ca chọn lọc và phương pháp](https://github.com/PhiHungVo00/trading-bot/pull/60)

Đọc tiếp: [Đủ 20 ca regime/ensemble và phương pháp](https://github.com/PhiHungVo00/trading-bot/pull/61)

## Cổng 90% nghiêm: điều kiện, không phải lời hứa

PR #62 đã ghi protocol trước khi chạy. Audit lại 234 dòng kết quả từ #55, #56, #58: tất cả bị chặn, 232 dưới 90%; hai dòng apparent 100% đều là một giao dịch thắng của cùng long-only với hai mức phí. 189/234 dưới 100 lần đóng ngay cả trước loại vị thế terminal. Mẫu 1/1 hay 9/10 không đủ.

| Cổng kiểm | Yêu cầu khóa trước cho cả cơ sở và stress chi phí ×2 |
|---|---|
| Mẫu và kết quả | ≥100 vị thế đã đóng không-terminal mỗi nhánh, ≥90% tỷ lệ thắng quan sát (hòa vẫn trong mẫu số), net return và kỳ vọng sau phí dương. Không bỏ lỗ/vị thế cuối. |
| Độ không chắc chắn | Wilson lower một phía tham chiếu ≥85%; block 5/10 p05 thắng ≥80%, expectancy dương. Đây là phân tích nhạy, không dự báo xác suất tương lai. |
| Rủi ro và độ phủ | DD ≤10%, leverage 1×, allocation ≤10%, gross-mark/equity proxy ≤20%, exposure coverage ≥10% bar; 0 thanh lý/halt. Không martingale/grid. |
| Tách khỏi tối ưu | Một quy tắc allowlist/plan, cửa sổ tương lai ≥30 ngày, hash dữ liệu, engine/protocol, không chồng lấn, SQLite one-use. Chỉ người giữ dữ liệu độc lập xác nhận unseen/provenance sau chạy. |

Ví dụ 90/100 vẫn có thể âm; Wilson một phía chỉ khoảng 83,96%, chưa đạt floor85. Gate không tự chấp nhận hay đổi config đang chạy; kết quả qua vẫn chỉ đủ gửi review. Chưa có dữ liệu prospective đủ điều kiện. Không có bằng chứng đạt 90%.

Đọc tiếp: [Giao thức khóa, toàn bộ 234 dòng audit và kiểm thử](https://github.com/PhiHungVo00/trading-bot/pull/62)

Đọc tiếp: [Video 72,2 giây, stdout thực của ba nghiên cứu](https://github.com/PhiHungVo00/trading-bot/pull/63)

## Màn ghép nối Sương Mai

Ảnh dưới ghi lại giao diện ghép nối trên máy chạy thử. Người dùng nhìn thấy nhãn mô phỏng và có thể đổi ngôn ngữ hoặc giao diện sáng/tối trước khi nhập mã. Không chụp hoặc chia sẻ mã ghép nối. Khi ảnh nhân vật tải lỗi, cơ chế ghép nối vẫn phải dùng được.

*Ảnh thật trước/sau trên Chromium 390 px, đúng #70 ed60fbac. Mã ghép nối rỗng, giá và đường vốn bên dưới là dữ liệu tổng hợp. Không phải ảnh phát hành Android, không lợi nhuận thật. (ảnh trong bản PDF/Word).*

Đọc tiếp: [Ảnh trước/sau ở 320/390/1280 và video 30,5 giây](https://github.com/PhiHungVo00/trading-bot/tree/ed60fbacc1f177081274d6f4a3aa24ac8fdc3626/docs/qa/suong-mai-dashboard-control)

## Đọc tám báo cáo nghiên cứu ngay trong Chiến lược

Catalog #65 có 16 artifact của tám báo cáo, pin nguồn commit và SHA-256, chỉ đọc. Bản wheel và HTTP loopback trả kết quả giống nhau từng byte, sổ paper không đổi. #66 nối panel Nghiên cứu 90% vào Lab: gập mặc định, bảng chọn báo cáo, tóm tắt VI/EN, thông tin nguồn, tải JSON. Chưa tự bật chiến lược mới.

### Cách dùng khi host đã tích hợp

1. Ghép nối vào máy chủ của bạn. Chọn tab Chiến lược. Quick-run vẫn dùng phiên mô phỏng được chọn; cài đặt nâng cao thu gọn, chọn chính sách/nến/chi phí trước khi phát lại.

2. Mở Nghiên cứu 90% và đọc trạng thái ở đầu: không ứng viên được duyệt, không dữ liệu prospective đủ điều kiện. Chọn một báo cáo để xem từng kết quả, kích thước mẫu, chi phí, giới hạn và provenance.

3. Tải JSON nếu muốn đối chiếu ngoại tuyến. Dữ liệu archived là nghiên cứu đã biết hoặc mẫu tổng hợp có nhãn, không phải kết quả giao dịch trực tiếp. Trình xem độc lập không có catalog sẽ báo không khả dụng, không tự giả kết quả.

| Cổng / thao tác | Nội dung giữ nguyên |
|---|---|
| Catalog chỉ đọc | 8 báo cáo, 16 artifact, 234/234 audit bị chặn; không đạt 90%. |
| Phát lại chiến lược | Nếu chưa chọn, hiện thông báo và đưa focus tới lựa chọn; khi hoàn tất focus tới kết quả. |
| Tin tức | Đọc snapshot host, bộ lọc và nguồn; lỗi/offline rõ, không đoán headline thành lệnh. |

PR #65 exact e83cc72a: 578 +441, CI/security xanh, 16 artifact khớp blob. #66 đã kiểm cục bộ và trên wheel tích hợp phần catalog; kết quả final chỉ dựa trên #67 đúng SHA.

Đọc tiếp: [API catalog và file định danh](https://github.com/PhiHungVo00/trading-bot/pull/65)

Đọc tiếp: [Chiến lược/Tin tức và kiểm VI/EN](https://github.com/PhiHungVo00/trading-bot/pull/66)

## Bản tích hợp 5 tab và các điều kiện nghiệm thu

Lần kiểm cục bộ dùng bản 2c9db355 (tree 5381b103) sau khi sửa hai lỗi: thanh đầu tràn ngang khi máy dùng phông chữ rộng và kịch bản kiểm bản cũ gọi nhầm lệnh chỉ có ở bản mới. 739 kiểm thử cùng 441 ca con đạt; tỷ lệ bao phủ 92,13%. Đây là chất lượng phần mềm, không phải tỷ lệ thắng.

| Hạng mục | Kết quả và phạm vi |
|---|---|
| E2E độc lập | 56/56 trên cùng wheel: 41 ca chức năng/giao diện, 12 ca nhận diện và 3 ca bổ sung cho quyền truy cập và báo cáo. |
| Độ rộng và tương thích | 3/3 ở 320, 390 và 1280 px; ép DejaVu Sans ở 320 px. So sánh với main cũ bằng script đúng phiên bản: 1/1. |
| CI của PR #67 | Bản 78078c17 đạt cả 4 workflow: kiểm lõi, bảo mật, trình duyệt và paper-apps. Trình duyệt CI có 53 ca và 1 ca đối chiếu main. Kết quả này thay mốc đỏ c518010f, không phải bản phát hành. |
| Windows, Android, PWA | paper-apps đạt 4/4: web, Windows, build Android và cài APK trên giả lập Android 35. Kiểm PWA riêng #71 đạt: Chrome 159 cài và mở cửa sổ độc lập, ghép nối, chạy/tạm dừng, đăng xuất và gỡ ứng dụng; ảnh Sương Mai đọc đúng. News mặc định tắt. Chưa kiểm máy vật lý của bạn. |
| Dữ liệu và tiền thật | Chỉ kiểm mô phỏng. Chưa có ứng viên đạt mục tiêu thắng 90%; chưa xác minh dữ liệu tin/giá trực tiếp hoặc thiết bị vật lý. |

Ảnh, video và kiểm thử trình duyệt không tự chứng minh đã cài đúng APK. Khi đối chiếu bản tải xuống, dùng mã phiên bản, checksum của artifact và kết quả cài đúng tệp trên cùng bản mã.

Đọc tiếp: [Trạng thái bản tích hợp](https://github.com/PhiHungVo00/trading-bot/pull/67)

Đọc tiếp: [Đối chiếu 16 tệp của tám báo cáo](https://github.com/PhiHungVo00/trading-bot/blob/7264023fb3f7c7baf89209726eeca0bae7b5fb90/docs/qa/SUONG_MAI_LAB_NEWS_REVIEW.md)

Đọc tiếp: [Gate PWA cài và chạy độc lập](https://github.com/PhiHungVo00/trading-bot/actions/runs/52331880309)

Đọc tiếp: [Ảnh và JSON kiểm PWA](https://github.com/PhiHungVo00/trading-bot/actions/runs/52331880309/artifacts/18063334348)

## Lab và News trên bản ghép checkpoint

Ảnh dưới chụp hai tab của checkpoint c518010f. Ở bản này CI chưa đạt trên màn 320 px; hãy đọc phần kiểm thử ở mục 40 và ví dụ khắc phục ở mục 42, thay vì suy từ hai ảnh chụp đẹp rằng mọi nền tảng đều đã qua.

*Ảnh chụp thật từ artifact browser c518010f, ghép nguyên hai khung 390 px. Lab dùng mẫu tổng hợp; News chưa có snapshot/offline 0 mục; không tin thật mới, không lệnh sàn. (ảnh trong bản PDF/Word).*

Đọc tiếp: [Artifact QA của checkpoint có cả kết quả chưa đạt](https://github.com/PhiHungVo00/trading-bot/actions/runs/52292606757/artifacts/18047114606)

## Thử năm tab theo video

Video dài 1 phút 35 giây quay trình duyệt ở 390 và 1280 px. Để đối chiếu, chọn dữ liệu DEMOUSDT tổng hợp. Video không ghi mã ghép nối và không kết nối tài khoản sàn.

| Mốc | Thao tác nên thử | Kết quả cần thấy |
|---|---|---|
| 0:00 | Đối chiếu ảnh trước/sau rồi mở Sương Mai. | Nhãn mô phỏng vẫn luôn hiện. |
| 0:12 | Ghép nối; chọn cấu hình, bắt đầu và tạm dừng. | Nhãn trạng thái đổi theo thao tác. |
| 0:24 | Mở sổ và đối chiếu nến, đường vốn, lịch sử. | Giá mẫu đi kèm nhãn tổng hợp, không phải giá hiện hành. |
| 0:40 | Thử chiến lược giữ tiền mặt. | Không có lệnh đóng: tỷ lệ thắng hiển thị “—”. |
| 0:52 | Mở Nghiên cứu 90%; chọn một báo cáo. | Thấy rõ chưa có ứng viên đạt chuẩn. |
| 1:05 | Bật nguồn tin mẫu rồi làm nguồn mất kết nối. | Dữ liệu cũ vẫn có cảnh báo; không có tin mới bịa ra. |
| 1:20 | Tạm dừng nguồn tin; đổi ngôn ngữ và giao diện, đăng xuất. | Các lựa chọn có hiệu lực; phiên ghép nối bị thu hồi. |

Đọc tiếp: [Xem video thao tác và nghe thuyết minh](https://github.com/PhiHungVo00/trading-bot/blob/cec949712cda104c619e1e4c29d549e5b4523be1/docs/qa/suong-mai-integrated-video/Suong-Mai-tich-hop-5-tab.mp4)

### Trên điện thoại rộng 320 px

*Cùng một thanh đầu, dùng phông DejaVu Sans: trước sửa ở trái, sau sửa ở phải. Nhãn rút gọn, trình đọc màn hình vẫn đọc đầy đủ; hai nút giữ vùng chạm 44 × 44 px. (ảnh trong bản PDF/Word).*

Đọc tiếp: [Ảnh toàn màn trước/sau và thông tin kiểm tra](https://github.com/PhiHungVo00/trading-bot/blob/e341d4dc35ff24ba35b89d00ed6054277d6b6cb6/docs/qa/suong-mai-dashboard-control/fallback-font-320-before-after.webp)

## Bản bàn giao để người khác tiếp tục không trùng việc

Bản tích hợp 78078c17 đạt bốn workflow trên GitHub và gate PWA riêng #71. Có ZIP Windows x64, APK chạy trên giả lập Android 35 và PWA cài/mở cửa sổ độc lập trên runner Windows Chrome 159. Chưa phát hành, chưa kiểm máy thật của anh, không bật giao dịch thật.

### Bạn có thể làm ngay

Tải đúng gói ở mục 12; thử ghép nối, đổi cấu hình, chạy và tạm dừng với tiền mô phỏng. Video ở mục 42 minh họa năm tab. Thử riêng trên thiết bị của bạn và ghi lại phiên bản, màn hình, bước tái hiện khi có lỗi.

### Những gì còn mở

Sương Mai là phương án nhân vật đã chọn, không phải xác nhận mọi màn hình. Máy Windows/Android của anh, VPN cá nhân, triển khai công khai, giao dịch thật và iOS chưa được xác nhận. Nếu nguồn tin thật không truy cập được, giữ cảnh báo và thời điểm cập nhật cuối, không thay bằng tin giả.

Bộ nghiên cứu chưa đưa ra chiến lược đạt 90% ngoài mẫu. Không sử dụng kết quả kiểm phần mềm, dữ liệu tổng hợp hoặc tỷ lệ trên số ít lệnh để suy thành lợi nhuận.

### Bằng chứng cho người tiếp nhận

Đọc tiếp: [Trạng thái PR tích hợp](https://github.com/PhiHungVo00/trading-bot/pull/67)

Đọc tiếp: [Tải gói Windows và APK đã kiểm](https://github.com/PhiHungVo00/trading-bot/actions/runs/52331880309/artifacts/18064472799)

Đọc tiếp: [Bằng chứng cài PWA trên Windows](https://github.com/PhiHungVo00/trading-bot/actions/runs/52331880309/artifacts/18063334348)

Đọc tiếp: [Đối chiếu các báo cáo ngoài mẫu](https://github.com/PhiHungVo00/trading-bot/blob/7264023fb3f7c7baf89209726eeca0bae7b5fb90/docs/qa/SUONG_MAI_LAB_NEWS_REVIEW.md)

Đọc tiếp: [Video 5 tab Sương Mai](https://github.com/PhiHungVo00/trading-bot/blob/cec949712cda104c619e1e4c29d549e5b4523be1/docs/qa/suong-mai-integrated-video/Suong-Mai-tich-hop-5-tab.mp4)

Đọc tiếp: [Bàn giao mã nguồn, tài liệu và phần chưa kiểm](https://github.com/PhiHungVo00/trading-bot/pull/26)

## Kiểm tra bản cài trước khi thử chiến lược

Bản mô phỏng Sương Mai đã vào nhánh chính. Người dùng có thể theo hướng dẫn ở mục 12 và 42 để cài gói kiểm thử và đi qua năm tab. Các công cụ ở mục 44–47 thuộc các nhánh thử riêng; không giả định chúng có sẵn trong gói đã phát hành.

### Khi chạy chẩn đoán trên nhánh #74

Dùng gói Python đã cài từ đúng bản #74. Trên Windows, có thể chạy Paper-Lab-Diagnostics.cmd trong thư mục đã giải nén từ gói của nhánh này. Để tái hiện ca kiểm an toàn, chọn một tên thư mục chưa tồn tại và cổng cục bộ chưa sử dụng:

```text
tradebot doctor --root empty-demo-state --port 43873 --json
```

Trong lần quay thử, pwa_assets = present cho biết đủ tệp giao diện; local_service = not listening nghĩa là không có dịch vụ ở cổng đã chọn. control_sqlite = missing và news = offline là kết quả đúng cho thư mục trống. external_network = unknown (unchecked): không có phép thử mạng bên ngoài.

Báo cáo không in đường dẫn cá nhân, mã ghép nối, token hay nội dung sổ. Với SQLite đang dùng WAL, công cụ bỏ qua thay vì mở cơ sở dữ liệu và làm phát sinh tệp phụ. Kết quả không xác nhận đã cài PWA trên máy của bạn.

[Lệnh và đầu ra đã lọc](https://github.com/PhiHungVo00/trading-bot/blob/334b4e91763c0d2623f6f307824ac675038022d5/docs/qa/paper-research-progress-2912/terminal.md) · [Video có lời dẫn · 71 giây](https://github.com/PhiHungVo00/trading-bot/blob/334b4e91763c0d2623f6f307824ac675038022d5/docs/qa/paper-research-progress-2912/Suong-Mai-bon-phep-kiem.mp4)

### Chọn nguồn phù hợp với câu hỏi

Muốn kiểm cấu trúc phản hồi: Coinbase Advanced Sandbox trả mẫu tĩnh. Muốn thử vòng đời lệnh mô phỏng: Alpaca Paper Only là ứng viên cho spot nhưng không tái tạo đầy đủ hàng đợi hay tác động thị trường. Kraken đã dừng demo futures cũ; Deribit tách môi trường test khỏi production.

Giá tham chiếu của Coin Metrics và vị thế tổng hợp CFTC không phải giá khớp. Đợt rà nguồn #73 không tạo tài khoản, tải dữ liệu thị trường hay gửi lệnh. Điều kiện sử dụng và độ phù hợp phải được xác minh trước mỗi nghiên cứu mới.

[Đối chiếu sáu nguồn và điều kiện sử dụng](https://github.com/PhiHungVo00/trading-bot/pull/73)

## Hai phép thử: khớp được bao nhiêu, còn gì sau phí?

Mỗi lệnh dưới đây chạy trong thư mục mã nguồn của chính PR được dẫn, với Python 3.11 trở lên. Tải và giải nén riêng từng bản tại liên kết mã nguồn. Các tệp ví dụ đi kèm là dữ liệu dựng sẵn; hai lệnh không cần tài khoản, khóa API hay kết nối sàn.

### 01  /  Đặt chờ tại giá tốt nhất

Một lệnh mua 3 đơn vị không nhất thiết được khớp hết khi giá chạm mức đặt. Mô hình #76 xét khối lượng xếp trước, giao dịch đã xảy ra, độ trễ gửi/hủy và phí. Chạy từ thư mục gốc của bản #76:

```text
python -m tradebot.maker_replay examples/maker_replay_synthetic.json
```

Ở kịch bản gốc, khớp 1,5 đơn vị ở giá 100; 1,5 còn lại bị hủy. Định giá phần đang giữ ở 94 cho kết quả ròng −8,985 đơn vị tiền định giá, đã tính khoản hoàn phí. Khi dùng mức phí bất lợi, còn −9,075. Khi tăng khối lượng xếp trước, không khớp gì và lãi/lỗ bằng 0.

Khoản âm là lãi/lỗ định giá của vị thế còn mở, không phải giao dịch đã đóng. Trường hợp không khớp cũng không phải một lần thắng.

[Mã nguồn và tệp ví dụ #76](https://github.com/PhiHungVo00/trading-bot/tree/75f7dace54a0014a7bee4f2adfbdc0afce33f844)

### 02  /  Đổi qua ba cặp spot

Từ bản #77, xem 1.000 CASH giả lập đi qua ALPHA và BETA rồi quay về CASH. Công cụ xét giá hai chiều, độ sâu, độ trễ và phí ở cả ba chặng:

```text
python -m tradebot.spot_triangle_paper examples/spot_triangle_synthetic.json
```

Danh nghĩa còn thêm 2,485511 CASH. Khi áp điều kiện bất lợi, kết quả là −6,479326288 CASH. Kết luận: bác bỏ kịch bản, không có lần khớp thật. Hai kết quả của cùng một ví dụ không đủ để tính tỷ lệ thắng.

[Mã nguồn và tệp ví dụ #77](https://github.com/PhiHungVo00/trading-bot/tree/ab132a960c4ae6d0b7f4c1e686cbe30cac594638)

## Phân biệt biên nhận dữ liệu và bằng chứng hiệu suất

### Một biên nhận chỉ chứng minh việc tiếp nhận

Nhánh #75 gắn kế hoạch kiểm đã chốt với người giữ dữ liệu, nguồn, thời gian khởi động, kỳ quan sát và điều kiện về độ mới. Công cụ ghi metadata vào sổ riêng và từ chối tái sử dụng hay chồng lấn dữ liệu phát triển. Không đăng sổ hoặc dữ liệu gốc lên Git công khai.

Trong ca mẫu quay ở #79, biên nhận của #62 được ghi nhận với nguồn synthetic và trạng thái registered_not_evaluated. Chưa tiếp nhận dữ liệu độc lập thật, chưa chạy đánh giá, không có chiến lược nào được tự kích hoạt.

[Quy trình tiếp nhận #75](https://github.com/PhiHungVo00/trading-bot/pull/75) · [Xem bước đăng ký trong video](https://github.com/PhiHungVo00/trading-bot/blob/334b4e91763c0d2623f6f307824ac675038022d5/docs/qa/paper-research-progress-2912/Suong-Mai-bon-phep-kiem.mp4)

### Hai bộ dữ liệu không tạo thành 76 phép thử độc lập

Chạy từ bản #78 để xem các nhóm chiến lược đã dùng lại dữ liệu như thế nào:

```text
python -m tradebot.trial_inventory
```

Bốn nhóm nghiên cứu cùng dùng hai bộ dữ liệu BTCUSDT có kỳ chồng lấn. Có 76 tổ hợp kết quả; 20 tổ hợp không có vị thế đóng, nên tỷ lệ thắng của chúng không xác định. Số quan sát tương lai độc lập mới bằng 0. Không cộng các hàng hoặc chọn hàng đẹp nhất để công bố tỷ lệ thắng.

[Mã nguồn kiểm kê #78](https://github.com/PhiHungVo00/trading-bot/tree/0f2946e63bdbe82e429158d90f9f17a9134c89ed)

### Vị thế CFTC không phải giá để tính lãi

Nhánh #80 đọc tệp CSV TFF Futures Only đã có trên máy. Ngày ghi nhận vị thế không phải lúc số liệu được công bố: trước thời điểm công bố đã xác minh, hàm tra cứu trả về không có dữ liệu, chứ không điền số 0. Phép kiểm đã dùng dữ liệu tổng hợp; không nhập giá thị trường thật, không tạo tín hiệu giao dịch.

[Bộ đọc ngoại tuyến và giới hạn #80](https://github.com/PhiHungVo00/trading-bot/pull/80)

Kết luận hiện tại: chưa có bằng chứng tỷ lệ thắng 90% ngoài mẫu. CI xanh xác nhận phần mềm qua bộ kiểm trên đúng phiên bản; không xác nhận khả năng sinh lời.

## Bảng bàn giao: tìm đúng phiên bản và kết quả CI

Đối chiếu lúc 12:26 (giờ Việt Nam), ngày 29/12/2026. #67 (ứng dụng), #71 (kiểm bản cài) và #26 (sổ tay 1.8.2) đã gộp vào main. Đây là bản mô phỏng; chưa xác nhận phát hành công khai hoặc thử trên thiết bị vật lý của người dùng.

| Đầu việc | Phiên bản | Kiểm tra GitHub |
|---|---|---|

| [#73  Nguồn dữ liệu](https://github.com/PhiHungVo00/trading-bot/pull/73) | [8975f9cf](https://github.com/PhiHungVo00/trading-bot/commit/8975f9cf7e7a402bdecdbd6f263964b7486ae348) | 2/2 đạt |

| [#74  Chẩn đoán](https://github.com/PhiHungVo00/trading-bot/pull/74) | [a91d62e3](https://github.com/PhiHungVo00/trading-bot/commit/a91d62e3d7e86432c97894a6839bbe4ade452be3) | 4/4 đạt |

| [#75  Tiếp nhận dữ liệu](https://github.com/PhiHungVo00/trading-bot/pull/75) | [313a8e12](https://github.com/PhiHungVo00/trading-bot/commit/313a8e12f84f9c7c504f1a082a59e45528f73b24) | 2/3 đạt; đang chạy |

| [#76  Hàng đợi khớp](https://github.com/PhiHungVo00/trading-bot/pull/76) | [75f7dace](https://github.com/PhiHungVo00/trading-bot/commit/75f7dace54a0014a7bee4f2adfbdc0afce33f844) | 3/3 đạt |

| [#77  Ba chặng spot](https://github.com/PhiHungVo00/trading-bot/pull/77) | [ab132a96](https://github.com/PhiHungVo00/trading-bot/commit/ab132a960c4ae6d0b7f4c1e686cbe30cac594638) | 3/3 đạt |

| [#78  Kiểm kê phép thử](https://github.com/PhiHungVo00/trading-bot/pull/78) | [0f2946e6](https://github.com/PhiHungVo00/trading-bot/commit/0f2946e63bdbe82e429158d90f9f17a9134c89ed) | 3/3 đạt |

| [#79  Video hướng dẫn](https://github.com/PhiHungVo00/trading-bot/pull/79) | [334b4e91](https://github.com/PhiHungVo00/trading-bot/commit/334b4e91763c0d2623f6f307824ac675038022d5) | 2/2 đạt |

| [#80  Vị thế CFTC](https://github.com/PhiHungVo00/trading-bot/pull/80) | [6c5d04da](https://github.com/PhiHungVo00/trading-bot/commit/6c5d04dac8d48dcd06a519883202d629253a2316) | 2/3 đạt; đang chạy |

| [#81  Thiết kế tab Lab](https://github.com/PhiHungVo00/trading-bot/pull/81) | [c5c7b77a](https://github.com/PhiHungVo00/trading-bot/commit/c5c7b77aeb30baed3553fefbadb24656dd2ecb03) | 2/2 đạt |

### Cách dùng bảng

Các mục #73–81 đều là PR nháp tại thời điểm đối chiếu. “Đạt” tính theo workflow đã hoàn thành trên đúng commit, không phải số ca unit test và không có nghĩa đã gộp. Mở mã phiên bản để đối chiếu, hoặc xem liên kết từng workflow trong Bàn giao.

Riêng #81 là đề xuất bố trí hai ví dụ trong tab Lab. Không coi đề xuất này là nút đã có trong ứng dụng, và không cần cấp quyền giao dịch để đọc bất kỳ kết quả nào ở đây.

[Bản chính của đợt bàn giao](https://github.com/PhiHungVo00/trading-bot/tree/a74cc9b8344142ea6d956912d45cdb912e8f98e4) · [Video bốn phép kiểm](https://github.com/PhiHungVo00/trading-bot/blob/334b4e91763c0d2623f6f307824ac675038022d5/docs/qa/paper-research-progress-2912/Suong-Mai-bon-phep-kiem.mp4)


## Thử ngay trên sàn bằng tiền ảo

Nếu muốn nhìn thấy sàn mở và đóng vị thế, dùng Instant Demo trên trang Toobit. Nếu muốn đánh giá bot, dùng sổ mô phỏng riêng và dữ liệu đủ điều kiện. Hai cách thử trả lời hai câu hỏi khác nhau.

### Trên trang chính thức, chọn đúng Instant Demo

1. Mở hướng dẫn của Toobit và vào chế độ khách. Xác nhận màn hình ghi Instant Demo và hiển thị số dư ảo. Không chọn tài khoản thật, không đăng nhập hay cung cấp mã xác thực. Nếu không thấy chế độ khách, dừng ở đó.

2. Khi có vị thế demo, phân biệt lãi/lỗ đang chạy với kết quả ròng sau khi đóng. Kiểm lại cả hai danh sách: vị thế mở và lệnh chờ. Đừng dùng thay đổi giá trong vài giây để suy ra lãi sau phí.

Nguồn: [Hướng dẫn Instant Demo của Toobit](https://www.toobit.com/support/experience-futures-trading-risk-free-with-instant-demo) · [Bằng chứng thử thủ công](https://github.com/PhiHungVo00/trading-bot/pull/87)

### Kết quả đã quan sát

Trong phiên khách có 10.000 USDT ảo, người kiểm thử yêu cầu mở vị thế BTCUSDT 10 USDT, đòn bẩy 1× rồi đóng bằng tay. Sàn báo lỗ ròng 0,01484203 USDT ảo; kết thúc còn 0 vị thế và 0 lệnh chờ. Đây là một lượt thử thao tác, không phải giao dịch do chiến lược chọn.

Tài liệu API chính thức tách dữ liệu thị trường công khai khỏi công cụ đặt lệnh cần thông tin xác thực. Chưa xác minh được API đặt lệnh dành cho khách không tài khoản. Vì vậy, không coi một yêu cầu đọc giá thành lệnh khớp trên sàn.

[Phân biệt thị trường công khai và lệnh tài khoản](https://api-docs.toobit.com/agent/mcp-server.html)

## Khi nào phải bỏ qua một lần đọc sổ lệnh?

Một lệnh đọc qua mạng có thể thành công ở lớp HTTP nhưng vẫn không cho dữ liệu dùng được. Trước khi tính lời/lỗ, phải biết đúng thời điểm, đơn vị khối lượng và điều kiện khớp.

### Một lần đọc từ Windows

Yêu cầu công khai duy nhất nhận mã HTTP 200 với 5 mức mua, 5 mức bán. Thời điểm khớp ghi trên dữ liệu đi trước thời điểm máy nhận 169 ms: tuổi tính ra −169 ms. Bộ kiểm từ chối ảnh chụp. Chưa biết đồng hồ nào lệch. Không sửa đồng hồ, không lấy lại mẫu và không tính lời/lỗ từ lần đọc này.

Phần mềm không xuất giá, địa chỉ IP, thông tin tài khoản hay khóa. Bản thử trước trên cloud không nhận được một quan sát hợp lệ. Không kết luận sàn từ chối theo vùng, vì không quan sát được mã HTTP chứng minh điều đó.

### Tự kiểm ngoại tuyến trên nhánh #88

```sh
python -m unittest discover -s tests -p 'test_toobit*.py'
```

Lệnh này chạy mẫu tổng hợp. Lệnh đọc sổ trong hướng dẫn #88 chỉ gửi yêu cầu khi có --public. Không dùng tham số đó để vượt qua một lần đọc thất bại. Mặc định không cần tài khoản hay kết nối mạng.

Tài liệu sàn chỉ ghi “quantity” cho khối lượng ở mỗi mức giá. Đơn vị dùng khi đặt hợp đồng không chứng minh đây cũng là đơn vị của sổ lệnh. Giữ nguyên khối lượng gốc; không đổi sang BTC, không suy ra quy mô lệnh có thể khớp và không tạo giao dịch mô phỏng từ mẫu này.

[Cách bộ đọc kiểm tuổi dữ liệu](https://github.com/PhiHungVo00/trading-bot/blob/e4f0b8baee0bcb1a45e307b0d53950ba9e2c7b65/docs/TOOBIT_PUBLIC_OBSERVATION.md) · [Đối chiếu đơn vị sổ lệnh #93](https://github.com/PhiHungVo00/trading-bot/pull/93)

## Chạy hai ví dụ định lượng, không cần mạng

Mỗi lệnh sau dùng gói đã cài từ chính nhánh ghi bên cạnh, không giả định rằng mọi lệnh đều có trong bản chính. Cả hai chỉ làm việc với dữ liệu mẫu; không có lệnh gửi lên sàn.

### Áp lực bên mua và bán ở giá tốt nhất (#89)

```sh
python -m tradebot.l1_microstructure
```

Trong ví dụ có giá mua 99 và giá bán 101, trung điểm có trọng số là 100,5. Đây là chỉ dấu về tương quan khối lượng, không phải giá có thể bán. Hai ảnh chụp nối tiếp cũng không chứng minh biết mọi sự kiện đặt, sửa, hủy lệnh giữa hai ảnh.

### Ghi trước cách tính, rồi mới nhận dữ liệu (#90)

```sh
python -m tradebot.forward_l1
```

Giao thức khóa nguồn, thị trường, cửa sổ, chi phí và chiến lược trước khi đọc ảnh chụp đầu tiên. Với 5 ảnh tổng hợp, kịch bản minh họa đóng một vị thế lỗ: 100 đơn vị vốn còn 98,80417; nếu gấp đôi phí và trượt giá còn 98,77601. Mục đích là kiểm phép tính và cách ghi nhận lỗ, không phải đo hiệu quả trên thị trường.

[Bài thực hành dữ liệu L1](https://github.com/PhiHungVo00/trading-bot/blob/f969470d239f63b66f1e022b5b171f42962bbaf6/docs/QUANT_L1_FEATURES.md) · [Cách đọc sổ mô phỏng](https://github.com/PhiHungVo00/trading-bot/blob/58c4eb77141cb2cb0158a00dbf75ef37fc8ac63f/docs/FORWARD_L1.md)

### Ngoài BTC và một lượt thử

Đề cương #91 dự kiến so sánh rổ spot với rổ chia đều và giữ tiền mặt trong 52 tuần; chưa có kết quả. Bộ kiểm #92 giữ riêng mẫu định trước ít nhất 30 ngày, 100 vị thế tự đóng và độ phủ phơi nhiễm từ 10%. Phải tính lỗ, hòa, phí, trượt giá, funding và vị thế mở. 0/0 không có tỷ lệ; 1/1 không đủ. Kể cả quan sát 100/100 cũng không bảo đảm lần tiếp theo.

[Thiết kế kiểm rổ spot](https://github.com/PhiHungVo00/trading-bot/pull/91) · [Điều kiện báo cáo, không tự bật chiến lược](https://github.com/PhiHungVo00/trading-bot/blob/e61d42d451d50a97d07709a1be409d8f571b24e3/docs/OBSERVED_PERFECT_PAPER.md)

## Phân biệt bản chạy thử, video và kiểm tra tự động

Lab ở #85 cho chạy hai ví dụ trong ứng dụng đã ghép nối. Bản cài kiểm cục bộ qua 851 ca và 441 ca con; thử thật 12 tổ hợp kích thước, ngôn ngữ và giao diện. Video #86 quay thao tác trên web. Windows và giả lập Android là hai phép kiểm khác nhau; không suy từ video hay E2E web sang Android thật.

[Xem thao tác trong Lab (76 giây)](https://github.com/PhiHungVo00/trading-bot/blob/458ae6099806e8a29040926df6fc0488fdb40f1a/docs/qa/offline-workbench-video-2912/Suong-Mai-thu-kich-ban-Lab.mp4) · [Kiểm thử bản Android trước bị đỏ](https://github.com/PhiHungVo00/trading-bot/actions/runs/52460004001)

Ảnh chụp CI lúc 15:10 giờ Việt Nam, 29/12/2026. Các PR dưới đây đều là bản nháp tại mốc này. Mã ngắn liên kết tới đúng phiên bản; cột cuối đếm workflow, không đếm lần thắng hoặc số giao dịch.

| Đầu việc | Phiên bản | Kiểm tra GitHub |
|---|---|---|
| #85  Lab trong ứng dụng | [9ed3ac7c](https://github.com/PhiHungVo00/trading-bot/commit/9ed3ac7c752ae52e51ce1386a42dc3013ca61f17) | 1/4 đạt; 3 chưa xong |
| #86  Video Lab | [458ae609](https://github.com/PhiHungVo00/trading-bot/commit/458ae6099806e8a29040926df6fc0488fdb40f1a) | 2/2 đạt |
| #87  Demo trên web sàn | [3db39eb2](https://github.com/PhiHungVo00/trading-bot/commit/3db39eb2620a111339a6de7b03adf80da9de6630) | 2/2 đạt |
| #88  Đọc dữ liệu công khai | [e4f0b8ba](https://github.com/PhiHungVo00/trading-bot/commit/e4f0b8baee0bcb1a45e307b0d53950ba9e2c7b65) | 0/3 đạt; 3 chưa xong |
| #89  Chỉ báo L1 | [f969470d](https://github.com/PhiHungVo00/trading-bot/commit/f969470d239f63b66f1e022b5b171f42962bbaf6) | 3/3 đạt |
| #90  Sổ mô phỏng tiến tới | [58c4eb77](https://github.com/PhiHungVo00/trading-bot/commit/58c4eb77141cb2cb0158a00dbf75ef37fc8ac63f) | 3/3 đạt |
| #91  Đề cương rổ spot | [2677ead4](https://github.com/PhiHungVo00/trading-bot/commit/2677ead461410bed6249adabc894e6482cd932de) | 2/2 đạt |
| #92  Kiểm mẫu toàn thắng | [e61d42d4](https://github.com/PhiHungVo00/trading-bot/commit/e61d42d451d50a97d07709a1be409d8f571b24e3) | 2/3 đạt; 1 chưa xong |
| #93  Đơn vị khối lượng | [770ba9d9](https://github.com/PhiHungVo00/trading-bot/commit/770ba9d9a556cf91f8206f59d4e6ab2955578c1a) | 2/2 đạt |

Chưa có mẫu độc lập xác nhận tỷ lệ thắng của bot trên Toobit. CI đạt chứng minh phần mềm qua đúng bộ kiểm ở phiên bản đã ghi, không chứng minh có lãi.


## Một đồng hồ lệch có thể chặn dữ liệu thế nào?

### Đọc Toobit lần hai trên Windows

Lần kiểm này chỉ gồm hai GET công khai được cho phép. REST time trả HTTP 200, thời gian khứ hồi 373 ms; khoảng chênh đồng hồ REST so với máy là +348 đến +712 ms. Không có căn cứ đồng nhất thời gian REST với thời gian khớp lệnh.

Sau đó depth trả HTTP 200, mất 133 ms, đủ 5 mức mua và 5 mức bán, nhưng tuổi tính theo máy là −132 ms. Bộ kiểm vẫn loại mẫu. Không sửa giờ, bù độ trễ, truy cập tài khoản hay phát sinh lệnh. Đơn vị lượng trong depth vẫn chưa xác minh; không nhận các mẫu này làm bằng chứng khớp.

[Bộ đọc công khai #88 và giới hạn đồng hồ](https://github.com/PhiHungVo00/trading-bot/pull/88) · [Tài liệu USDT-M](https://api-docs.toobit.com/api/usdt-m-market-data.html)

### Dùng sổ quan sát riêng thay cho lệnh đặt

Ở #94, một nguồn Toobit perpetual không được khai nhầm là spot hoặc khối lượng BTC. #95 nối bộ đọc với sổ SQLite, giữ riêng giờ sự kiện và giờ nhận, ghi cả ô không có dữ liệu. Tự đứng ngoài thay vì bịa giá; mặc định không gọi mạng. Cách xem tham số khi đã cài đúng nhánh:

```sh
python -m tradebot.toobit_forward --help
```

Bộ kiểm 38/38 ca liên quan qua từ gói cài; E2E với mạng chặn nhận 3/3 ảnh tổng hợp. Đây chưa phải một phiên quan sát thật 15 phút. Không có vị thế, giao dịch đóng hay tỷ lệ thắng; không đưa sổ chứa dữ liệu thô lên Git.

[Bảo vệ tên nguồn #94](https://github.com/PhiHungVo00/trading-bot/pull/94) · [Sổ quan sát #95](https://github.com/PhiHungVo00/trading-bot/pull/95) · [Video phát lại 65 giây, tiếng Việt](https://github.com/PhiHungVo00/trading-bot/blob/b2adfc6511ad0c0ebe6128932d4159a98c407f42/docs/qa/video-nhat-ky-chi-quan-sat/Suong-Mai-ba-luot-quan-sat.mp4)

## Đọc đúng kết quả Spot: không đủ mẫu vẫn là chưa đo

### Hai lần thử được đăng ký riêng

Binance BTCUSDT Spot (#97): lần đọc đầu tiên timeout sau 8 giây. Không có mẫu nến hợp lệ, 0 giao dịch; không mở phiên theo dõi. Không thử lại bằng tuyến khác và không dùng giá giả thay thế.

Kraken XBT/USD Spot (#98): nhận một lần làm nóng bằng nến đóng lúc 15:33 ngày 29/12 (giờ Việt Nam). Biến động 15 phút trước đó là +0,11725%, biên độ 0,25611%. Đây là mẫu quan sát một cặp spot bằng USD, không đại diện cho toàn thị trường.

Lần đọc kế tiếp lúc 15:34:11 timeout sau 8 giây; phép thử dừng ngay. Cả mười tài khoản mô phỏng đều chưa giao dịch; tiền ảo giữ nguyên 10.000 USD ở mốc làm nóng, chưa đo được lợi nhuận đầu tư hoặc drawdown sau kích hoạt. Tỷ lệ thắng không xác định, không phải 0% hay 100%. Không phát sinh lệnh sàn.

Những thử nghiệm này không dùng futures, không đo hiệu quả đòn bẩy và không phải vốn VND. Không gộp số liệu Toobit USDT, Kraken USD hoặc Binance USDT để tạo một kết quả lớn hơn. Xem giao thức đã khóa trước và nguyên nhân dừng:

[Binance #97](https://github.com/PhiHungVo00/trading-bot/pull/97) · [Kraken #98](https://github.com/PhiHungVo00/trading-bot/pull/98)

### Một mục tiêu rất lớn cần được đo bằng dữ liệu đủ

10 triệu VNĐ thành 100 tỷ VNĐ là tăng gấp 10.000 lần. Trong mô hình toán học giả định tăng đều và tái đầu tư toàn bộ, hệ số mỗi ngày là 10.000^(1/n): tương đương khoảng 35,9%/ngày nếu n=30, hoặc 10,8%/ngày nếu n=90. Chưa trừ chi phí, thuế và lỗ. Đây là độ lớn của mục tiêu, không phải dự báo hoặc mức bot sẽ đạt.

## Kiểm đòn bẩy và chi phí bằng mẫu tổng hợp

### Hạn mức thay đổi theo điều kiện (#99)

```sh
python -m tradebot.adaptive_risk_study examples/adaptive_risk_synthetic.json
```

Đòn bẩy trần do người thử cấu hình 1–10×. Khi biến động cao, mẫu thử thu hẹp giới hạn, thay vì tăng đòn bẩy tự động. Có kiểm thanh khoản, margin, chi phí, funding và drawdown. 29/29 ca ngoại tuyến đạt. Trên cùng 9 lượt tổng hợp, cả hai cách chọn rủi ro đều có 2/5 lần đóng thắng, 4 lượt đứng ngoài. Có phản chứng: tín hiệu mạnh nhưng sai khiến adaptive lỗ hơn đối chứng. Không dùng mẫu đó để chọn mức đòn bẩy thật.

[Đề cương và kết quả #99](https://github.com/PhiHungVo00/trading-bot/pull/99)

### Kế toán hợp đồng và thanh lý (#100)

```sh
python -m tradebot.futures_fixture demo-fixture-001 --leverage 2
```

Chọn tên thư mục chưa tồn tại (ví dụ demo-fixture-001). Lệnh chỉ chạy dữ liệu giả với hợp đồng synthetic, lot, minimum notional và phí/trượt giá, funding, giá mark, long/short, thanh lý. Vốn tham chiếu 10 triệu VNĐ chỉ là quy mô hóa theo tỷ suất, không đổi ngoại tệ hay số dư thật. Trong phép kiểm 2×: 1/2 lần đóng thắng; vốn đánh dấu tham chiếu còn 9.799.553 VNĐ, hoặc 9.792.487 VNĐ khi phí/trượt gấp đôi. Ca stress thanh lý còn 9.022.073 VNĐ.

764 test + 444 subtest ngoại tuyến đạt trên đầu a645a7d9. Không tự nhập hợp đồng thật hoặc dùng thông tin hợp đồng giả cho Toobit. Không khuyến nghị đòn bẩy 2×; không có giao dịch thật hoặc bằng chứng đạt mục tiêu.

[Tài liệu kế toán #100](https://github.com/PhiHungVo00/trading-bot/blob/a645a7d94207220c327e4ac832951b0080eb7337/docs/SYNTHETIC_FUTURES_ACCOUNTING.md)

## Bàn giao các phép kiểm độc lập

Mốc 15:45 ICT, 29/12/2026. Các nhánh sau vẫn là bản nháp. Số đạt là số workflow trên đúng phiên bản, không phải phép đo lợi nhuận. Các phép quan sát chưa đủ dữ liệu không được bổ sung bằng mẫu tổng hợp.

| Đầu việc | Phiên bản | Kiểm tra GitHub |
|---|---|---|
| #85  Lab tích hợp | [f555a27e](https://github.com/PhiHungVo00/trading-bot/commit/f555a27e8e813d25d7279a02fd6119591b0607e0) | 2/4 đạt; 2 chưa xong |
| #88  Toobit đọc công khai | [e4f0b8ba](https://github.com/PhiHungVo00/trading-bot/commit/e4f0b8baee0bcb1a45e307b0d53950ba9e2c7b65) | 3/3 đạt |
| #92  Kiểm mẫu toàn thắng | [e61d42d4](https://github.com/PhiHungVo00/trading-bot/commit/e61d42d451d50a97d07709a1be409d8f571b24e3) | 3/3 đạt |
| #94  Bảo vệ nguồn | [1a4c26e4](https://github.com/PhiHungVo00/trading-bot/commit/1a4c26e4ea5c72d11b92f1bbac9c30a79be9b3f3) | 1/2 đạt; 1 chưa xong |
| #95  Sổ quan sát | [67a47561](https://github.com/PhiHungVo00/trading-bot/commit/67a47561da92c603477282f8912727715b484d52) | 3/3 đạt |
| #96  Video 65 giây | [b2adfc65](https://github.com/PhiHungVo00/trading-bot/commit/b2adfc6511ad0c0ebe6128932d4159a98c407f42) | 1/2 đạt; 1 chưa xong |
| #97  Binance Spot | [a53121f6](https://github.com/PhiHungVo00/trading-bot/commit/a53121f6c6b6bfbcc35dea759d0c661b03ca9fc9) | 1/2 đạt; 1 chưa xong |
| #98  Kraken Spot | [06187ab5](https://github.com/PhiHungVo00/trading-bot/commit/06187ab51df509443527157cd41051662752bb38) | 0/2 đạt; 1 lỗi; 1 chưa xong |
| #99  Risk thích ứng | [f215cc89](https://github.com/PhiHungVo00/trading-bot/commit/f215cc8926aa3bcff2ea4856174aa6bfd651a3b0) | 0/3 đạt; 3 chưa xong |
| #100  Kế toán futures | [a645a7d9](https://github.com/PhiHungVo00/trading-bot/commit/a645a7d94207220c327e4ac832951b0080eb7337) | 0/3 đạt; 3 chưa xong |

Bản #92 đã đạt các workflow trên đúng đầu nhánh, nhưng chưa có một đợt Toobit đánh giá độc lập. #85 vẫn cần xem đủ kiểm tra web, Windows và Android ở phiên bản mới. Kết quả phần mềm và video không xác nhận đã phát hành, không xác nhận có lãi.

[Điều kiện kiểm #92](https://github.com/PhiHungVo00/trading-bot/pull/92) · [Bảng CI của Lab #85](https://github.com/PhiHungVo00/trading-bot/pull/85/checks)
