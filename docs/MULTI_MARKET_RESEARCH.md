# Nghiên cứu giao dịch đa thị trường bằng dữ liệu ngoại tuyến

Một chiến lược, một cặp thị trường, một lần chạy. Module `tradebot.multi_market_research` dùng thư viện chuẩn Python và chỉ trả về kết quả mô phỏng trong bộ nhớ. Hai giả thuyết được triển khai là hồi quy chênh lệch giữa hai tài sản spot và mua spot kết hợp bán perpetual tuyến tính cùng tài sản. Dữ liệu ví dụ là dữ liệu tổng hợp. Mô phỏng không xác nhận lợi thế giao dịch hay bảo đảm lợi nhuận.

## Các nhóm phương pháp và dữ liệu cần có

Spot, futures có kỳ hạn, perpetual và options là công cụ. Swing mô tả khoảng nắm giữ. Trend, hồi quy, carry và tạo lập thị trường là các cơ chế kiếm lợi nhuận với yêu cầu dữ liệu khác nhau.

| Nhóm | Dữ liệu tối thiểu cho nghiên cứu | Phạm vi của module |
|---|---|---|
| Spot định hướng, swing, breakout, trend | Giá và thanh khoản theo thời điểm, lịch giao dịch, phí, cổ tức/split nếu dùng cổ phiếu | Chưa mô phỏng tín hiệu định hướng độc lập. [Moskowitz, Ooi & Pedersen](https://www.sciencedirect.com/science/article/pii/S0304405X11002613) nghiên cứu động lượng chuỗi thời gian trên futures và forwards. |
| Futures định hướng và calendar spreads | Từng hợp đồng, multiplier, lịch đáo hạn/roll, giá khớp và mark, margin, settlement; thêm đường cong kỳ hạn cho calendar spread | Chưa hỗ trợ roll, futures có kỳ hạn, giao nhận hay thanh lý. |
| Hồi quy về trung bình ở một thị trường | Báo giá hoặc nến có thời gian phát hành, chi phí, spread, thanh khoản và dữ liệu đủ nhiều chế độ | Chưa có quy tắc đảo chiều một chân. [Nagel](https://www.nber.org/papers/w17653) nghiên cứu đảo chiều ngắn hạn và thanh khoản trên cổ phiếu. |
| Pairs và statistical arbitrage | Hai chuỗi báo giá đồng bộ, kích cỡ khả dụng, lịch sử locate và phí vay; cần tập tài sản theo thời điểm để nghiên cứu chọn cặp | Có một cặp spot cố định và hedge ratio cho trước. Chưa có chọn cặp, cointegration hay rổ đa yếu tố. [Gatev, Goetzmann & Rouwenhorst](https://www.nber.org/papers/w7032) dùng phương pháp ghép theo khoảng cách trên cổ phiếu. |
| Basis và funding | Cùng underlying và đồng tiền định giá, báo giá spot và perpetual, funding thực trả theo lịch, mark tại settlement, mức phí vốn | Có long spot, short linear perp cùng số đơn vị underlying. Chưa có reverse carry, inverse perp hay kỳ hạn đáo hạn. [BIS, *Crypto carry*](https://www.bis.org/publications/working-paper-1087-crypto-carry) nghiên cứu basis của spot–futures. [Bybit, *Funding Fee Calculation*](https://www.bybit.com/en/help-center/article/Funding-fee-calculation) mô tả dòng tiền funding của perpetual tuyến tính. |
| Market making và giao dịch theo order flow | Dòng lệnh và giao dịch theo thứ tự sự kiện, chiều sâu, ưu tiên hàng đợi, độ trễ, hủy/sửa lệnh, maker fee, inventory | Chưa hỗ trợ đặt giá thụ động hay replay hàng đợi. Một báo giá mỗi bước không đủ mô hình hóa khả năng khớp. [Avellaneda & Stoikov](https://math.nyu.edu/~avellane/HighFrequencyTrading.pdf) nghiên cứu báo giá và rủi ro tồn kho. |
| Options, volatility, delta hedging | Option chain có timestamp, bid/ask, strike, expiry, loại quyền, multiplier, underlying, lãi suất, cổ tức, dữ liệu exercise và settlement; thêm bề mặt IV hoặc dữ liệu để ước lượng | Chưa có định giá, Greeks, khớp nhiều chân options hay hedge động. [Black & Scholes](https://www.journals.uchicago.edu/doi/10.1086/260062) trình bày mô hình định giá quyền chọn với các giả định riêng. |
| Arbitrage giữa sàn, tam giác FX và DEX | Báo giá đa địa điểm, phí, độ trễ, số dư ở từng địa điểm, settlement, chuyển tiền, gas và trạng thái pool nếu áp dụng | Chưa hỗ trợ chuyển tài sản, các chân độc lập hay rủi ro thực thi trên chuỗi. |
| Xếp hạng momentum/value, macro và event-driven | Universe point-in-time, tài sản đã hủy niêm yết, báo cáo và dữ liệu macro theo bản phát hành, lịch sự kiện, dữ liệu mô phỏng giao dịch | Chưa hỗ trợ xếp hạng chéo, tái cân bằng danh mục hay dữ liệu tin tức. |

## Dữ liệu đầu vào

Hàm `run(rows, strategy, execution)` nhận một chuỗi `Snapshot` theo thứ tự thời gian. Hai chân và các snapshot phải thỏa các điều kiện sau.

- Timestamp là Unix seconds UTC, đúng lưới `Execution.interval_seconds`. Hai `Quote.timestamp` phải bằng timestamp của snapshot. Thiếu bước, trùng, lệch giờ, quote crossed, giá không hợp lệ hoặc thiếu depth đều gây `DataError`. Kích cỡ bằng 0 là thanh khoản bằng 0. Người chuẩn bị dữ liệu chịu trách nhiệm về nguồn, độ tươi, thời điểm dữ liệu có thể được quan sát và đồng bộ hai chân. Không forward-fill hoặc gán timestamp mới cho quote cũ.
- Giá tính theo cùng đồng tiền định giá trên mỗi đơn vị tài sản. Depth, borrow và khối lượng perpetual phải quy đổi về đơn vị underlying. Với `Pairs`, hai chân là hai tài sản spot khác nhau. Với `Basis`, chân trái là spot và chân phải là linear perp cùng tài sản. Module nhận dữ liệu đã chuẩn hóa và không xác minh danh tính công cụ hay quy đổi FX và multiplier.
- `Pairs` yêu cầu `Borrow` cho cả hai chân ở từng snapshot. `available` là số đơn vị có thể vay mới tại snapshot đó. `interval_rate` là tỷ lệ thập phân áp dụng từ snapshot này đến snapshot tiếp theo. Báo cáo xác nhận không vay được bằng `available=0`. Pairs cần ít nhất `lookback + 2` snapshot.
- `Basis` yêu cầu `Funding(rate, mark)` cho mọi thời điểm settlement trên lưới cố định `(timestamp - funding_offset_seconds) % funding_interval_seconds == 0`. Rate là tỷ lệ cho đúng một lần settlement. Bên long trả bên short khi rate dương. `Funding(0, mark)` là một settlement quan sát được. Ngoài lịch, để `funding=None`. Phải có ít nhất một settlement trước hai snapshot cuối. Dữ liệu có lịch thay đổi hoặc settlement ngoài lưới cần một mô hình khác. Nếu nguồn không bảo đảm rate thực trả đã có trước snapshot kế tiếp, dữ liệu đó không đáp ứng hợp đồng đầu vào.
- Mức phí taker của hai chân và slippage tính bằng bps. `long_spot_interval_rate` là tỷ lệ vốn cho mỗi bước trên giá trị spot long. Cấu hình đòi hỏi chỉ rõ tất cả các chi phí, kể cả khi chủ động đặt một giá trị bằng 0 để so sánh.

## Tín hiệu, thực thi và P&L

**Pairs.** Chênh lệch là `mid_left - hedge_ratio * mid_right`. Độ lệch chuẩn tổng thể và trung bình lấy từ đúng `lookback` snapshot trước đó. Tín hiệu tại thời điểm hiện tại dùng z-score so với cửa sổ này. Spread cao mở short spread và spread thấp mở long spread. Nếu spread quay về vùng `exit_z` hoặc đi qua vùng đó, mô hình yêu cầu đóng. Cửa sổ có phương sai bằng 0 không phát tín hiệu. Hedge ratio cố định và phải được chọn trước giai đoạn đánh giá.

**Basis.** Tín hiệu mở yêu cầu `mid_perp / mid_spot - 1 >= entry_basis` và rate đã settlement gần nhất đạt `min_funding`. Đóng khi basis giảm về `exit_basis` hoặc rate lịch sử xuống dưới ngưỡng. Tín hiệu chỉ dùng settlement từ snapshot **trước** snapshot tín hiệu. Funding tiếp theo có thể đổi dấu và basis có thể nới rộng. Mô hình không annualize basis hoặc coi premium là funding.

**Thực thi.** Tín hiệu chỉ có thể khớp tại snapshot kế tiếp. Mua ở ask và bán ở bid, cộng slippage bất lợi. Mô hình dùng khối lượng cố định, giới hạn gross của lần mở tính theo giá hai chân lúc khớp, depth theo phía mua/bán và giới hạn vay cho short spot mới. Mô phỏng giả định cả hai chân cùng khớp toàn bộ hoặc cùng bị từ chối. Lệnh mở bị từ chối hết hiệu lực sau một lần thử. Yêu cầu đóng bị từ chối tiếp tục thử ở bước sau. `max_hold_steps` đặt thời điểm thử đóng đầu tiên tính từ lúc khớp mở. Nếu thanh khoản không đủ, vị thế có thể vượt giới hạn thời gian này. Giá trị gross sau khi mở có thể thay đổi theo giá.

**Hạch toán.** Mỗi bước ghi P&L giá từ thay đổi midpoint với vị thế đang giữ, chi phí vốn và vay, lãi/lỗ funding, chi phí khớp so với midpoint, và phí giao dịch. Funding và chi phí nắm giữ áp dụng cho vị thế đã giữ qua bước, trước khi thử khớp tại snapshot đó. Funding tính bằng `-perp_quantity * mark * rate`. `Point.net_pnl` là lãi/lỗ cộng dồn theo đồng tiền định giá, xuất phát từ 0. Cuối mẫu giữ nguyên vị thế còn mở, đánh dấu theo midpoint và trả yêu cầu chưa thực thi qua `Result.pending`. Giá trị này chưa bao gồm chi phí thoát vị thế còn mở.

Giả định khớp đồng thời thuận lợi hơn giao dịch thực tế. Mô hình không mô phỏng partial fills, queue, latency, price impact theo kích cỡ, margin/liquidation, quote-currency balances, lợi tức tiền mặt, phí vay lúc thu hồi, interrupt lịch thị trường, hoặc thay đổi phí trong đoạn chạy. Gross cap là ràng buộc mô phỏng lúc mở, không phải kiểm tra đủ vốn. API không chứa kết nối sàn hay chức năng đặt lệnh.

## Ví dụ tái lập tối thiểu

```python
from tradebot.multi_market_research import Basis, Execution, Funding, Quote, Snapshot, run

rows = [
    Snapshot(
        timestamp=t,
        left=Quote(99.5, 100.5, 10, 10, t),
        right=Quote(price - 0.5, price + 0.5, 10, 10, t),
        funding=Funding(0.002, 104.0) if t % 180 == 0 else None,
    )
    for t, price in zip(range(0, 420, 60), [104, 104, 104, 104, 100, 100, 100])
]
result = run(
    rows,
    Basis(funding_interval_seconds=180, entry_basis=0.02, exit_basis=0.005, min_funding=0.001),
    Execution(
        interval_seconds=60, units=1, max_entry_gross=250, max_hold_steps=10,
        left_fee_bps=10, right_fee_bps=10, slippage_bps=2, long_spot_interval_rate=0,
    ),
)
print(result.points[-1].net_pnl, result.points[-1].quantities)
print(result.attempts)
```

Các đường đi tổng hợp trong `tests/test_multi_market_research.py` kiểm tra dấu P&L, phí, funding trước khớp, giới hạn khối lượng, từ chối dữ liệu thiếu và tính bất biến của kết quả trong quá khứ khi đổi dữ liệu tương lai. Chạy bằng `python -m unittest discover -s tests -p test_multi_market_research.py`.

Khi có dữ liệu lịch sử, khóa trước cặp, hedge ratio, ngưỡng, chi phí và nguồn dữ liệu. Dùng giai đoạn chưa tham gia chọn tham số, đối chiếu với giữ tiền mặt, và chạy lại với chi phí lớn hơn và depth thấp hơn. Báo rõ số lần từ chối, vị thế mở cuối kỳ và các giai đoạn mất tiền. Không dùng kết quả từ ví dụ tổng hợp để suy ra lợi nhuận thị trường.
