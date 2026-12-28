# Futures: phòng thí nghiệm hợp đồng vĩnh cửu

Mục tiêu là trả lời câu hỏi **“quy tắc còn có ích sau chi phí và ngoài dữ liệu đã dùng để chọn nó không?”**. Không có tiêu chí “phải thắng 100%”. Đi từ 10 triệu lên 100 tỷ cần nhân vốn **10.000 lần**, chưa tính nạp/rút, thuế hay thời gian. Một tháng giao dịch có lời, tỷ lệ thắng cao, một lần backtest hay tài khoản demo đều không chứng minh được điều này.

## Bắt đầu không tài khoản, không mạng

```sh
python -m tradebot futures demo
python -m tradebot futures demo --strategy always-short --json
python -m tradebot futures research --synthetic --train-bars 120 --test-bars 40 --json
```

240 nến của ví dụ là **dữ liệu giả lập**, không phải lịch sử BTC. Mark trong ví dụ bằng giá giao dịch và funding là số giả dùng để kiểm tra đường tính. Vốn là **đơn vị tiền định giá ảo**, không tự quy đổi sang VND. Không dùng kết quả ví dụ làm bằng chứng lợi nhuận. Dashboard và sổ SQLite tại các lệnh `dashboard`, `paper`, `watch` (không có tiền tố `futures`) vẫn là **spot**. Sổ theo dõi hợp đồng nằm riêng trong [futures watch](FUTURES_WATCH.md).

## Kiểm lại với dữ liệu hợp đồng, không dùng nến spot thay thế

```sh
python -m tradebot futures fetch --symbol BTCUSDT --interval 1h --limit 240 --out run/btc-perp.json
python -m tradebot futures backtest --dataset run/btc-perp.json --strategy trend --json
python -m tradebot futures research --dataset run/btc-perp.json --train-bars 120 --test-bars 40 --json
```

`fetch` **chỉ đọc** dữ liệu công khai, không cần khóa. Dùng `--start 2024-06-01T00:00:00Z` cùng một bộ tham số để tái tạo một khoảng thời gian đã chọn trước, hoặc không truyền để lấy các nến vừa kết thúc. Không ghi đè file đã có. Bản ghi lưu giá giao dịch, chuỗi giá đánh dấu (**mark price**) và các sự kiện funding. Khi đọc file, nguồn khai báo trong file không có chữ ký xác thực. Lỗi mạng hoặc quyền truy cập không đồng nghĩa với không có funding hay lãi bằng 0. Không tự thay bằng dữ liệu spot hoặc tìm đường vòng qua giới hạn của sàn.

## Cách đọc một lần chạy

* `trend`: so sánh trung bình nhanh/chậm của nến đã đóng. Khi chưa đủ nến thì không mở vị thế. Tín hiệu đặt hướng mục tiêu (-1 short, 0 đứng ngoài, +1 long) chứ không phải lệnh mỗi nến. `cash`, `always-long`, `always-short` là các mốc so sánh đơn giản, không phải khuyến nghị.
* Tín hiệu cuối nến không được khớp ngược về nến đó: khớp sớm nhất ở giá mở nến kế, có phí và trượt giá. Vị thế chưa đóng cuối kỳ vẫn phải định giá, không được bỏ khoản lỗ chưa thực hiện khỏi đường vốn.
* Với hợp đồng tuyến tính, giữ long có lợi khi giá tăng, short có lợi khi giá giảm. Funding dương thường là khoản long trả cho short; funding âm đảo chiều. Kiểm giá đánh dấu, phí, mức sụt giảm vốn, số lần thanh lý và lãi/lỗ ròng thay vì chỉ nhìn tỷ lệ thắng.
* Mô hình có đòn bẩy và quy tắc ký quỹ đơn giản hóa. Nến OHLC không xác định được thứ tự mọi giao dịch bên trong nến. Không tái hiện chính xác thanh khoản, sổ lệnh, hàng đợi, bậc ký quỹ hoặc cách sàn xử lý lệnh thanh lý. Giá khớp giả lập không phải giá có thể giao dịch chắc chắn. Cơ chế ngừng vì sụt giảm không bảo đảm mức lỗ tối đa.

## Nghiên cứu trước khi tin kết quả

Xem [phương pháp, cách chọn ứng viên và ý nghĩa từng trường](RESEARCH.md). Kết quả [kiểm định dữ liệu BTC và ETH giai đoạn 2024–2025](research/2024-2025/README.md): mô hình chọn đứng ngoài trong toàn bộ các đợt; không chứng minh được lợi thế.

1. **Chốt giả thuyết trước.** Theo xu hướng là một giả thuyết có cơ sở nghiên cứu: [Moskowitz, Ooi và Pedersen (2012)](https://www.aqr.com/insights/research/journal-article/time-series-momentum) khảo sát 58 hợp đồng futures/forward truyền thống. Đó **không** phải bằng chứng đường trung bình 8/24 giờ sẽ thắng trên BTC.
2. **Tách thời gian chọn và kiểm.** Chọn trong đoạn huấn luyện, đo ở đoạn sau; lặp lại theo tiến trình thời gian. Báo cả đoạn âm, đối chiếu với đứng ngoài và benchmark cùng chi phí. Không thử liên tục đến khi thấy kết quả đẹp rồi gọi đoạn đã xem là “ngoài mẫu”. [Bailey và cộng sự](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2326253) giải thích vì sao thử nhiều cấu hình làm tăng rủi ro chọn nhầm nhiễu. Công cụ này không triển khai hay tự ước lượng PBO của bài báo.
3. **So chi phí và rủi ro.** Stress phí/trượt giá thay vì giả định khớp miễn phí. Tỷ lệ thắng phải đọc cùng số giao dịch, lãi/lỗ ròng, funding, drawdown và thanh lý. 240 nến giờ là ví dụ ngắn; cần nhiều giai đoạn thị trường khác nhau, rồi giữ lại một giai đoạn tương lai chưa từng xem.
4. **Phân biệt mô phỏng và tài khoản ảo của sàn.** Lệnh `futures backtest` không gửi lệnh đến sàn. [Kiểm tra kết nối sàn demo](DEMO_EXCHANGE.md) là bước riêng: thấy giá công khai không chứng minh có ví ảo, phiên đăng nhập hay lệnh đã khớp. Không gửi API key qua chat, không nhập key tài khoản thật.
