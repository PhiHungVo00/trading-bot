# Kiểm tra độc lập tính bền vững của một quy tắc (paper-only)

Nghiên cứu này **không chọn lại chiến lược hoặc tối ưu tham số** theo các kết quả 2024–2026 đã công bố. Kết quả âm hay không đủ mẫu đều được báo. Không đặt lệnh tiền thật, không tạo tài khoản và không dùng khóa sàn.

## Ba lớp chẩn đoán

**1. Phát hiện nhìn trước.** Tham khảo ý tưởng so sánh toàn bộ và tập cắt trong [Freqtrade lookahead analysis](https://www.freqtrade.io/en/stable/lookahead-analysis/). Hàm audit dựng quy tắc từ tập đầy đủ, từ tập chỉ có các nến đã đóng tại điểm cắt, và từ tập còn đủ mốc thời gian nhưng giá giao dịch, giá mark, khối lượng và funding *tương lai* bị đổi một cách cố ý. Tại mỗi điểm cắt (mặc định 12 điểm đều theo chiều dài), so sánh toàn bộ chuỗi tín hiệu đã xảy ra. Nếu bất kỳ chuỗi nào khác, không chạy mô phỏng hiệu suất trong báo cáo đó. Tập mutation không phải dữ liệu thật, không dùng để tính lợi nhuận. Funding ở đúng giờ mở nến tiếp không được nằm trong tập cắt trước đó.

Không thấy khác biệt tại những điểm đã lấy mẫu không chứng minh thuật toán hoàn toàn không nhìn trước. Factory phải dựng lại quy tắc độc lập từ đúng tập được truyền; module không sandbox mã chiến lược không tin cậy, cũng không kiểm tra rò rỉ từ nguồn ngoài trong mọi tình huống. Chỉ số hoặc mô hình phải có thời điểm công bố thực sự, không tự mặc định dữ liệu đã biết từ khi nến mở.

**2. Startup sensitivity.** Tương tự mục tiêu [Freqtrade recursive analysis](https://www.freqtrade.io/en/stable/recursive-analysis/), thử lại cùng tín hiệu cuối nến khi chỉ có 20/60/120 nến gần nhất (gồm nến ra quyết định). Báo số điểm so được và số khác nhau, hoặc thiếu dữ liệu. Đây là phép thử độ nhạy **theo hướng tín hiệu**, không so toàn bộ giá trị chỉ báo. Với trạng thái tích lũy hoặc chỉ báo đệ quy, khác biệt có thể là hợp lệ; cần giữ lịch sử cần thiết thay vì kết luận nhìn trước hoặc chọn độ dài làm lợi nhuận đẹp. Trạng thái của factory phải được reset hoặc tái dựng khi chạy lại.

**3. Moving-block bootstrap trên thay đổi vốn ròng.** Tham khảo khái niệm stress test thứ tự kết quả/đường đi trong [Jesse Monte Carlo](https://docs.jesse.trade/docs/research/monte_carlo), nhưng đây là mô hình đơn giản tự viết, không sao chép triển khai. Lấy các log-ratio vốn cuối nến đã tính **đồng thời** giá mark, khớp lệnh, phí, trượt giá và funding. Lấy ngẫu nhiên có hoàn lại các đoạn 10 nến liên tục, không vòng từ cuối về đầu, nối đến đúng chiều dài ban đầu (đoạn cuối có thể ngắn). Dùng seed=42, 500 kịch bản. Giữ thứ tự địa phương và hiệu ứng chi phí gộp trong cùng đoạn; không xáo phí/funding riêng rồi giả định độc lập. Không dựng lại giá hay lệnh mới và **không** tuyên bố tái mô phỏng chiến lược trên thị trường mới.

Báo các phân vị kinh nghiệm 5/25/50/75/95 của lợi nhuận và drawdown, tỷ phần kịch bản âm và tỷ phần kịch bản sụt giảm ít nhất ngưỡng đặt trước. Đây chỉ là stress có điều kiện trên một đường vốn đã nhìn, **không phải xác suất lỗ trong tương lai, khoảng tin cậy, p-value, hay bảo đảm lợi nhuận**. Nối đoạn phá phụ thuộc dài hạn, đường đi khớp lệnh, chuyển trạng thái vị thế, thanh lý, dừng rủi ro, sizing hoặc quan hệ BTC/ETH. Từng giao dịch/funding không được lưu lại theo kịch bản giả lập ở đây; không diễn giải chúng là giao dịch. Mẫu có ít hơn 30 nến, dưới 5 độ dài block, dưới 10 giao dịch đã đóng, không biến thiên vốn, hoặc vốn đã bằng 0 sẽ không có phân vị. Ngưỡng này là quy tắc sàng lọc minh họa, không phải cỡ mẫu thống kê đủ để tuyên bố một chiến lược có lợi thế.

## Chạy và tái lập

Dùng dataset trade, mark, funding đã được bộ tải perpetual xác thực cấu trúc.

    python -m tradebot.robustness --dataset run/btc-perp.json --strategy trend-8-24

Có thể chuyền thời điểm bắt đầu giao dịch (chính xác mốc mở nến, có múi giờ), nến trước đó chỉ dùng startup:

    python -m tradebot.robustness --dataset run/btc-perp.json --strategy trend-8-24 --trade-start 2026-12-05T00:00:00Z

Trong Python, `robustness_report(dataset, factory, strategy_id=...)` nhận factory xây quy tắc mới mỗi lần, dùng tham số cố định và các tùy chọn chẩn đoán. Báo cáo JSON chứa hash SHA-256 canonical của trade/mark/funding, SHA-256 cấu hình, seed, độ dài block, số mẫu, số lệnh đóng, đường cơ sở chi phí và trạng thái kiểm tra. Hash tệp đọc thô từ CLI cũng được lưu; chúng không chứng thực nhà cung cấp. Giữ riêng mã nguồn/commit phiên bản quy tắc, vì config hash không thay thế code hash.

## Một phép chẩn đoán riêng (chốt trước khi đọc dữ liệu)

Chọn BTCUSDT USD-M 4h từ 01/12/2026 00:00 UTC đến trước 27/12/2026 00:00 UTC (156 nến đóng), không dùng những giai đoạn kiểm định 2024–11/2026 để chọn tham số. Nến đầu tháng 12 đến trước 05/12 chỉ startup 24 nến; 132 nến đánh giá. Dùng quy tắc trend 8/24 có sẵn (không đổi tham số), một tài khoản giấy 10.000 đơn vị với 1x, phân bổ 10%, phí/trượt giá mỗi chân 5 bps, funding/mark theo dữ liệu và dừng drawdown 20% lấy mẫu cuối nến, không bảo đảm giới hạn lỗ. Nếu không đủ dữ liệu thì ghi thiếu, không thay sang thị trường hoặc giai đoạn có kết quả đẹp hơn. Đây là chẩn đoán lịch sử ngắn, không phải holdout forward độc lập hay so sánh người thắng.

### Kết quả chẩn đoán lịch sử riêng

Giao thức đã được commit (70ef8fb) trước khi chạy bộ tải. Đã thực sự lấy đủ 156 nến giao dịch, 156 nến mark và 78 sự kiện funding BTCUSDT 4h từ API dữ liệu USD-M công khai, từ 01/12/2026 00:00 đến nến mở 26/12/2026 20:00 UTC. Đánh giá 132 nến từ ngày 05/12.

| Chỉ số | Kết quả tiền ảo |
|---|---:|
| Lợi nhuận ròng | −1,36% |
| Drawdown | 2,62% |
| Giao dịch đã đóng | 8 |
| Tỷ lệ thắng trong mẫu | 37,5% |
| Phí | 7,9550 đơn vị |
| Funding thu/trả ròng | −0,5955 đơn vị |
| Thanh lý | 0 |

12 mốc kiểm prefix/suffix không phát hiện khác biệt tín hiệu. Khi chỉ giữ 20 nến thì có 10/10 tín hiệu khác (không đủ 24 nến SMA chậm); 60 nến 0/7, 120 nến 0/3. Điều đó không chứng minh hết lỗi nhìn trước. Bootstrap báo **insufficient_data: too_few_closed_trades** (8 < 10), vì thế không sinh kịch bản giả, không có phân vị. Không đổi tham số sau khi thấy kết quả lỗ, không hạ ngưỡng để tạo số đẹp.

Tái lập chính xác thiết lập chẩn đoán trên:

    python -m tradebot futures fetch --symbol BTCUSDT --interval 4h --start 2026-12-01T00:00:00Z --limit 156 --out run/btc-dec2026.json

    python - <<'PY'
    from datetime import datetime, timezone
    import json
    from tradebot.futures_data import load_dataset
    from tradebot.futures_cli import trend_target
    from tradebot.futures import FuturesConfig
    from tradebot.robustness import robustness_report
    d = load_dataset("run/btc-dec2026.json")
    result = robustness_report(d, lambda _: trend_target(8,24),
        strategy_id="trend-8-24", config=FuturesConfig(leverage=1),
        trade_start=datetime(2026,12,5,tzinfo=timezone.utc))
    print(json.dumps(result, indent=2, allow_nan=False))
    PY

- Canonical data SHA-256: df77d5429242f5c24b4e300c5b2684b92529b34579c397d236b3dbaeb347faf6
- Raw exported file SHA-256: f0bba8dc051c6f57ab629579ee691ed6160f3c2f3ba50b02f4af58e2f58651d0
- Config SHA-256: 205fca308873e298d613067507983912a0ceab691a56827bf888dce61e420b2b
- Net-equity input SHA-256: 0747ce6548b18b113aa67fa4f7647a7e0c338bd800371c521d6e028c60f953b5

File thô không được đưa vào repo; tải lại dữ liệu có thể có khác biệt nếu nhà cung cấp cập nhật lịch sử. Chẩn đoán không kiểm chứng giao dịch thật, latency hay khớp lệnh testnet.

**Kiểm thử:** 12 test thêm xác nhận cả quy tắc đúng và cố tình nhìn trước giá/mark/funding, phát hiện lịch sử startup thiếu, ngừng mô phỏng khi có khác biệt, cấu hình/dữ liệu hash đổi đúng, seed và phân vị tái lập, giữ thứ tự trong block, đường vốn mất giá vẫn âm, từ chối thiếu mẫu/NaN/Inf/vốn âm. Toàn repo: 208 tests và 227 subtests đạt; không thêm thư viện.
