# Cơ chế thị trường crypto và kiểm định chi phí mô phỏng

Tài liệu kỹ thuật ngày 28/12/2026, đối chiếu các mô tả chính thức của sàn, giao thức
và tài liệu nghiên cứu gốc. Các quy tắc của từng sàn có thể thay đổi. Không có tín
hiệu nào bảo đảm hướng giá hoặc lợi nhuận; phí, độ trễ, thanh khoản và nguy cơ mất
vốn phải được tính cả trong quá trình học máy lẫn kiểm thử tiền ảo.

## Ai tham gia, giá đến từ đâu?

- CEX (sàn tập trung) giữ sổ lệnh: người cung cấp thanh khoản đặt lệnh giới hạn,
  người lấy thanh khoản khớp với các mức đang chờ. Giá khớp gần nhất, giá mua tốt nhất
  (bid), giá bán tốt nhất (ask) và trung điểm là các đại lượng khác nhau. Lệnh thị
  trường lớn quét nhiều mức, có thể khớp từng phần. Lệnh giới hạn chạm giá không
  chứng minh đã khớp; còn phụ thuộc thứ tự ưu tiên và lượng lệnh đứng trước.
- Market maker giữ tồn kho và thu chênh lệch/ưu đãi có điều kiện; phải chịu phí và
  bất lợi khi đối tác có thông tin nhanh hơn. Arbitrageurs tìm chênh lệch giữa
  sản phẩm/sàn nhưng chênh lệch nhìn thấy không phải lãi khả dụng khi thiếu vốn ở
  hai nơi, giá thay đổi, lệnh khớp lệch thời điểm hoặc không rút/nạp được.
- DEX không đồng nhất với AMM. Với AMM v2, hợp đồng giữ dự trữ hai tài sản, định
  giá theo đường tích không đổi có điều chỉnh phí. V3/v4 có thanh khoản tập trung,
  từng tick có thể thay đổi độ sâu; không được áp công thức dự trữ toàn pool v2
  cho v3/v4. Giá oracle có thể khác giá giao dịch, không phải cứ nhìn giá oracle
  là mua bán được tại giá đó.
- Nến OHLCV là tóm tắt khoảng thời gian; không tiết lộ thứ tự mọi biến động,
  khối lượng lệnh chờ, vị trí trong hàng đợi, ai mua/bán hay lịch sử cập nhật sổ.
  Mất sequence, timestamp lệch hoặc dữ liệu sửa quá khứ phải chặn mô phỏng thay
  vì âm thầm điền số.

Nguồn: [Coinbase order book](https://www.coinbase.com/learn/advanced-trading/what-is-an-order-book),
[Coinbase Prime API](https://www.coinbase.com/en-gb/blog/maintaining-a-real-time-order-book-using-the-coinbase-prime-api),
[Uniswap v2 whitepaper](https://app.uniswap.org/whitepaper.pdf),
[Uniswap concentrated liquidity](https://developers.uniswap.org/docs/get-started/concepts/liquidity-providers/concentrated-liquidity).
Repo: `orderbook.py` đã kiểm tính liên tục và ước lượng taker trên độ sâu hữu hạn;
`market_diagnostics.py` bổ sung chi phí theo khối lượng và điều kiện tại thời điểm quan sát.

## Phân biệt sản phẩm trước khi dùng dữ liệu

| Loại | Tài sản/P&L và chi phí | Rủi ro cần mô hình hóa |
|---|---|---|
| Spot | Đổi thực hai tài sản; phí, spread, trượt giá | Tài sản giảm giá, lưu ký, sai quy mô lệnh |
| Spot margin | Đi vay coin hoặc stablecoin rồi giao dịch; trả lãi vay/phí | Lãi vay biến đổi, tài sản thế chấp, gọi bổ sung ký quỹ, thanh lý; cross margin lan rủi ro giữa mã |
| Futures kỳ hạn | Hợp đồng đến ngày đáo hạn; không đồng nhất kỳ hạn với spot; giá hội tụ theo cơ chế thanh toán | Basis, thanh toán đáo hạn, lịch chuyển kỳ hạn, phí và quy cách hợp đồng |
| Perpetual | Hợp đồng không đáo hạn; funding theo kỳ dùng để giảm lệch so với chỉ số; phí khớp | Mark/index, funding thực nhận, maintenance margin, thanh lý, ADL/rủi ro sàn |
| Options | Call/put có quyền theo giá thực hiện và kỳ hạn; người mua trả premium, người bán có nghĩa vụ theo hợp đồng | Giá phi tuyến, biến động hàm ý, delta/gamma/vega/theta, đáo hạn/settlement, thanh khoản; người mua có thể mất toàn bộ premium, short có thể mất rất lớn |
| DEX AMM | Swap dự trữ; phí pool, price impact, gas, đường đi/số hop | Thứ tự giao dịch (MEV), rủi ro smart contract, oracle, bridge, reorg, token fee; người cung cấp thanh khoản còn chịu tổn thất cơ hội so với giữ token |

Nguồn trực tiếp: [Binance margin](https://www.binance.com/en/support/faq/detail/360041505471),
[Deribit linear futures](https://support.deribit.com/hc/en-us/articles/31424954805405-Linear-Futures),
[Deribit inverse perpetual](https://support.deribit.com/hc/en-us/articles/31424954847133-Inverse-Perpetual),
[Deribit linear USDC options](https://support.deribit.com/hc/en-us/articles/31424932728093-Linear-USDC-Options),
[OCC principal risks of options positions](https://www.theocc.com/getcontentasset/d1d5cc6b-8267-485d-a743-6d73ddb19be0/dfc3d011-8f63-43f6-9ed8-4b444333a1d0/october_2021_riskstoc.pdf).

**Phạm vi bot:** hiện chỉ có spot và perpetual tuyến tính USDT trong simulator.
Không sử dụng chung công thức P&L tuyến tính với hợp đồng inverse thanh toán bằng
coin. Margin, options và DEX settlement chưa được xây dựng; chẩn đoán AMM v2
bên dưới chỉ tính một kịch bản đại số, không phải engine on-chain.

## Cơ chế funding, basis, OI và thanh lý

- Với perpetual tuyến tính, dùng giá mark để đánh giá giá trị ký quỹ theo
  quy tắc từng sàn; P&L thực hiện phụ thuộc giá khớp. Mark so với index và last
  so với index có thể lệch nhau. Basis kỳ hạn khác chênh lệch proxy mark/index khi
  chưa có hợp đồng đáo hạn. Không biến chênh lệch này thành lợi suất năm.
- Funding dương thường là long trả, short nhận ở lần thanh toán; dấu âm đảo chiều.
  Dùng sự kiện settlement thực tế và giá/tài sản tính phí đúng thời điểm.
  Kỳ funding có thể thay đổi; không mặc định mỗi 8 giờ và không nhân funding
  vừa quan sát thành lợi suất hứa hẹn. Đòn bẩy khuếch đại P&L và chi phí theo
  notional; đừng đánh đồng notional với vốn ký quỹ.
- Open interest (OI) đếm hợp đồng còn mở theo một phía; một hợp đồng vốn có hai phía.
  OI tăng không tự cho biết ưu thế long hay short. Khối lượng đếm giao dịch trong
  khoảng; OI là lượng tồn tại tại một thời điểm. OI hợp đồng, coin và USD là ba
  thang đo khác nhau; thay đổi giá USD có thể làm tăng OI quy USD dù số coin không đổi.
- Thanh lý xảy ra theo quy tắc ký quỹ, vị thế, giá mark và các ngưỡng của nhà
  cung cấp. CEX có tier, partial liquidation, phí và cơ chế xử lý đối tác, khác
  simulator đơn giản. Chỉ có nến hoặc OI không đủ để xác định cụm thanh lý hay
  vị thế từng tài khoản; các thông báo thanh lý quan sát được chưa chắc là toàn bộ.

Nguồn: [Binance mark/index](https://www.binance.com/en/support/faq/detail/360033525071),
[Binance funding](https://www.binance.com/en/support/faq/detail/360033525031),
[Binance liquidation protocols](https://www.binance.com/en/support/faq/detail/360033525271),
[CME open interest](https://www.cmegroup.com/education/lessons/open-interest).
Xem `futures_data.py`, `futures.py`, `futures_paper.py` cho việc sử dụng mark/funding
và trình tự quan sát trước tín hiệu. Chưa có bằng chứng chiến lược dựa trên funding
hoặc OI sinh lợi. Không tự dùng dấu funding làm tín hiệu mua/bán.

## Stablecoin, gas và rủi ro on-chain

USDT/USDC là loại token nhắm tới một mốc giá quy chiếu, không phải USD tiền mặt.
Khả năng đổi lại, dự trữ, rủi ro đối tác/sàn, cầu trên thị trường thứ cấp và hoạt
động chuỗi có thể làm token lệch mốc. Một vị thế lãi bằng USDT vẫn có thể lỗ tính
theo đơn vị khác. Muốn quy đổi VND phải có tỷ giá độc lập đúng thời điểm;
không lấy USDT/USD bằng 1 theo mặc định.

Gas là công tính toán trên blockchain; chi phí còn tùy mạng, đơn vị token thanh
toán và tình trạng hệ thống. Giao dịch thất bại có thể vẫn tốn phí. MEV liên quan
đến quyền chọn/thứ tự giao dịch trong block, có thể gây giá khớp bất lợi. Oracle
lấy dữ liệu bên ngoài vào hợp đồng nên phải xem chất lượng, độ mới, thao túng;
bridge thêm giả định an toàn, khả năng chuyển đổi, phí và độ trễ. Không coi
kịch bản swap snapshot là giao dịch sẽ thực thi nguyên vẹn. Không suy đoán
MEV cụ thể, giá trị bridge hay lượng thanh lý khi chưa có dữ liệu.

Nguồn: [BIS, Will the real stablecoin please stand up?](https://www.bis.org/publications/paper-141-will-real-stablecoin-please-stand-up),
[BIS Pyxtrial](https://www.bis.org/publications/project-pyxtrial-monitoring-backing-stablecoins.pdf),
[Ethereum gas](https://ethereum.org/developers/docs/gas/),
[Ethereum MEV](https://ethereum.org/developers/docs/mev/),
[Ethereum oracles](https://ethereum.org/developers/docs/oracles/),
[Ethereum bridges](https://ethereum.org/developers/docs/bridges/).

## Chạy kiểm tra trên file dữ liệu, không cần Internet

```sh
python -m tradebot.market_diagnostics examples/market_conditions_synthetic.json
```

Đây là ví dụ **tổng hợp**, không phải giá BTC ngày 01/01/2024 và không phải
dữ liệu live. Tạo bản sao hoặc chuẩn bị file theo schema của ví dụ. Không bỏ API
key, URL hoặc thông tin tài khoản vào file; công cụ không hỗ trợ truy vấn mạng.
Mỗi số tiền/khối lượng dùng chuỗi thập phân cố định; thời gian là Unix UTC
milliseconds. Đầu vào tối đa 1 MiB; JSON trùng key bị từ chối. Mọi timestamp
phải thỏa thời điểm quan sát ≤ nhận tại máy ≤ thời điểm quyết định. Chỉ dùng
dữ liệu của **cùng hợp đồng USDT-M đã khai báo**; `submitted_public` là nguồn
do người nhập khai báo, không xác thực độc lập.

- `quantity_base`: coin cơ sở; `fee_bps`: phí taker mỗi chiều theo quote;
  1 bps = 0,01%. `liquidity_fraction`: phần thanh khoản nhìn thấy giả định khớp được.
  Phải áp thêm quy tắc số lượng/tick/min-notional của đúng phiên bản hợp đồng
  (xem `instruments.py`); bộ chẩn đoán không xác nhận khả năng đặt lệnh.
- `book`: snapshot đồng bộ, hai phía giá/khối lượng, timestamp giao dịch, event,
  nhận, update ID. Rebuild từ diff phải thực hiện theo `orderbook.py` trước. Không
  ghép hai snapshot khác thời điểm để tạo một book giả. Không dùng cho sổ CEX spot
  khác chuẩn đồng hồ và symbol. Book sai, locked/crossed hoặc giá lặp bị từ chối.
- `observations`: mỗi chỉ số là `{value, observed_ms, received_ms}`; có thể bỏ nếu
  chưa có. `last/mark/index`: quote cho 1 coin của hợp đồng. `funding`: tỷ lệ kỳ
  settlement gần nhất đã quan sát (0,0001 = 1 bps), không nhập % hay tỷ lệ dự đoán.
  `open_interest/previous_open_interest`: cùng hợp đồng và số coin cơ sở;
  trước phải thực sự có timestamp sớm hơn. `usdt_usd`: tỷ giá từ nguồn USD
  độc lập. Không đổi OI USD sang coin bằng giá ở thời điểm khác.
- `max_age_ms` mặc định 5000, cho phép tới 60000; dùng để kiểm book, mark,
  index và OI hiện tại. Funding đã thanh toán gần nhất/điểm OI trước được
  chấp nhận trong tối đa 24h. Thời gian dữ liệu và thời gian quyết định cách xa
  nhau phải đặt lại tiêu chí thí nghiệm, không làm giả timestamp. Thiếu/quá cũ →
  trạng thái missing/stale, giá trị null. Mốc ở file là mốc replay, không phải
  đồng hồ hiện tại và không xác minh rằng dữ liệu trên file là thật.
- `amm_v2_scenario`: mô hình v2 toàn dải, hai dự trữ và input cùng đơn vị với
  token tương ứng trên snapshot. `fee_bps`: phí pool áp lên input;
  `gas_in`: tổng chi phí gas đã quy sang token input, hoặc bỏ nếu thiếu. Đây là
  kịch bản độc lập với hợp đồng CEX, không đồng nhất hai giá. Không mô phỏng
  integer rounding theo decimals ERC20, transfer tax, v3 tick, smart-contract
  revert, gas thực, route nhiều hop hoặc MEV.

### Các phép tính và kết quả minh họa

- Mid = (bid+ask)/2; spread bps = (ask-bid)/mid × 10000. Độ sâu hiển thị hai
  phía trong dải ±25 bps, imbalance = (bid qty − ask qty)/(bid qty + ask qty);
  nếu tổng bằng 0 thì null. Đây là mô tả, **không phải xác suất giá tăng**.
- Dùng VWAP tính từ các mức giá có thực và haircut khối lượng, phí = notional ×
  fee bps/10000. Chi phí mua + bán cùng snapshot = chi phí mua gồm phí − tiền
  thu từ bán sau phí, chia mid notional khi biểu diễn bps. Nếu một phía không đủ
  khối lượng, chỉ trả phần tính được, không giả định giá phần còn thiếu.
- Basis proxy = (price/reference − 1) × 10000; funding minh họa một kỳ
  = hướng × qty × mark × funding rate (outflow dương). Đây là kịch bản tái dùng
  funding đã quan sát trên notional hiện tại, **không** phải funding thực hoặc
  dự báo kỳ tiếp theo.
- AMM v2: input hữu hiệu a'=a(1−fee); amount out = reserve out × a'/(reserve
  in+a'). So với lượng ra theo tỷ giá biên ban đầu để đo shortfall do
  đường cong và phí; nếu có gas, so với tổng input+gas. Mọi giá trị tính
  bằng Decimal và trả chuỗi thập phân, có phép chia số gần đúng.

Ví dụ đi kèm: spread 10 bps, 0,03 coin giả định, haircut 50%, taker 5 bps/chiều:
mua mẫu 300,20 và bán mẫu 299,80 USDT trước phí, round-trip 0,70 USDT
(~23,33 bps theo mid). Funding dương 1 bps cho notional 300 → long outflow
0,03 USDT, short nhận 0,03 USDT ở kịch bản một kỳ. USDT/USD mẫu 0,998 → −20 bps.
AMM mẫu 1000 input và 30 bps phí → gần 0,987158 output; chi phí tương đối
so với tỷ giá biên ban đầu gồm fee/impact/lượng gas 2 input ≈148,12 bps.
Đây chỉ là kết quả số học có thể tái tạo, hoàn toàn không chứng minh lợi nhuận.

## Dùng kết quả để nâng độ thực tế khi nghiên cứu bot

1. Lưu file đóng dấu thời gian nhận và SHA-256. Không dùng thứ biết sau điểm quyết
   định. Giữ cửa sổ OI cũ với timestamp gốc. Ghi lại nguồn, loại hợp đồng, số mẫu
   thiếu; snapshot đã lưu không tự đảm bảo xác thực.
2. So sánh phí/slippage giả định trong `futures backtest` với chi phí theo size
   từ nhiều snapshot trước đó, trên tập train riêng. Mức chi phí benchmark có thể
   xây từ phân vị bảo thủ của mẫu **đã có**, sau đó đánh giá trên holdout.
   Không lấy một mẫu để kết luận; tránh tối ưu chi phí bằng cách bỏ mẫu depth thiếu.
   Khi dùng chi phí rồi, đừng cộng spread/funding lần hai.
3. `book.same_snapshot_roundtrip_cost_bps` chỉ cho ảnh tĩnh. Dùng kết quả để thiết
   kế stress test phí và thanh khoản, không dùng trực tiếp làm một-leg slippage:
   phải tách phần phí mỗi chiều và không giả định tính đối xứng. Engine hiện
   vẫn mô phỏng dựa trên nến; chưa tự ingest file chẩn đoán, chưa có trình mô phỏng
   queue, gas hay sổ lệnh cho mọi phút. Đừng đưa snapshot tương lai vào backtest.
4. Dữ liệu chưa đủ, rate-limit, sai timestamp/mất sequence → không có bằng chứng
   cho phép mở mới theo dữ liệu đó. Công cụ này không thay lệnh điều khiển supervisor
   và không tự ghi vào sổ. Tăng rủi ro, dùng đòn bẩy hoặc tự động kích hoạt tín hiệu
   khi dữ liệu thiếu không phải là cách kiểm định. Mọi thay đổi luật cần thêm ca
   tái hiện, so sánh phí gấp đôi, replay và đánh giá ngoài mẫu.
5. Không gọi API private, không đặt lệnh, không so sánh "lãi chắc" giữa sàn/DEX.
   Mọi lệnh kiểm thử ở đây là số giả lập. Trước khi mở rộng sản phẩm, cần bộ dữ
   liệu lịch sử thật được phép, cơ chế thanh toán đúng, kiểm định độc lập và
   phân tích rủi ro riêng.
