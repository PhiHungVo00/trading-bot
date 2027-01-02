# Đọc tỷ lệ thắng đúng cách: cổng chẩn đoán lịch sử, không chọn bot

Mục tiêu là tìm nguyên nhân tỷ lệ thắng thấp mà không tối ưu trên lịch sử đã
nhìn thấy. Đây là công cụ nghiên cứu vốn **giả lập**, chỉ đọc file JSON cục bộ;
không có kết nối sàn, đặt lệnh, mã khóa, khẳng định lãi hay cấu hình live.

## Giao thức cố định trước khi chạy phép chẩn đoán

- Dùng chính hai tập đã lưu của nghiên cứu [#31](STRATEGY_STABILITY.md):
  2.400 nến BTCUSDT 1h và 156 nến BTCUSDT 4h. Hai tập chồng lấn, chỉ là dữ
  liệu lịch sử **đã kiểm trước đây**; không gọi mạng hay đổi giai đoạn.
- Chạy lại toàn bộ 90 ca trên mỗi tập: SMA nhanh 6/8/10, chậm 18/24/30;
  leverage 1/2/3/5/10, phí và trượt giá cơ sở 5 bps mỗi chân, stress gấp
  đôi; funding giữ nguyên. 30 nến warmup; khớp tại mốc mở sau hẳn khi
  quan sát; tài khoản một vị thế, vốn 10.000, allocation 10%, drawdown
  10%, đóng có chi phí cuối mẫu. Lấy trend 8/24 1x chi phí cơ sở làm
  đối chiếu mô tả, không chọn ca thắng.
- Giữ mốc tiền mặt (không giao dịch), cùng bốn quy tắc so sánh thứ cấp
  1x: trend-8, trend-20, reversal-5 (từ roster có sẵn trong
  `tradebot.research`) và luôn long perpetual. Chạy cả hai mức chi phí,
  không quét tham số hoặc lựa chọn theo kết quả.
- Ngưỡng mô tả tối thiểu **90 nến đánh giá, 30 vị thế đóng**. Win rate
  được ghi bằng số thực và số lượng kể cả mẫu nhỏ, nhưng đánh dấu
  *insufficient*, không đưa khoảng Wilson hay bootstrap khi dưới 30 vị thế.
  Đây là ngưỡng kỹ thuật, không phải power analysis.
- Với mỗi quy tắc và leverage, cổng chặn nếu mẫu thiếu ở một trong hai
  chi phí, net return hoặc expectancy ≤ 0, thanh lý, dừng rủi ro, hoặc
  phân vị 2,5% expectancy tái lấy mẫu không dương ở một trong hai độ dài
  block. **Mọi ca vẫn bị chặn chọn chiến lược** vì toàn bộ là lịch sử đã
  xem. Không dùng cổng như chỉ định live hoặc khẳng định lợi thế.

## Định nghĩa và giới hạn

| Đo lường | Diễn giải |
|---|---|
| Tỷ lệ thắng | Vị thế đóng có P&L ròng > 0 / tất cả vị thế đóng (gồm hòa). 0 vị thế = null, không phải 100%. Mỗi lệnh mở/đóng là một vị thế, không đếm fill thành chiến thắng. |
| Expectancy | Trung bình số tiền ròng mô phỏng trên mỗi vị thế đã đóng, gồm phí, trượt giá và funding của engine; tổng phải khớp thay đổi vốn tài khoản. Không coi số tiền ở leverage khác nhau là cùng phơi nhiễm. |
| Payoff | Lợi nhuận trung bình ca thắng, trị tuyệt đối lỗ trung bình ca thua, profit factor, tỷ lệ thắng hòa vốn điều kiện không tính ca hòa: lỗ trung bình / (lời trung bình + lỗ trung bình). Null nếu không có đủ hai phía để tính hòa vốn; profit factor null khi không có lệnh thua. |
| Rủi ro đuôi | Ca tệ nhất, phân vị P&L 5%, trung bình 10% ca tệ nhất (lấy ceil số quan sát), chuỗi thua dài nhất, drawdown và thanh lý. Mẫu nhỏ chỉ mô tả đã quan sát. |
| Wilson 95% | Mốc tham chiếu cho mẫu Bernoulli độc lập cùng xác suất. Ca trade trong một chuỗi và nhiều tham số chia sẻ thời gian, chế độ, khối lượng; giả định IID không được chứng minh. Không gọi đó là CI hợp lệ cho chiến lược hoặc xác suất thắng tương lai. |
| Moving-block expectancy | 500 lần lấy mẫu lại các block liên tiếp 3 hoặc 6 vị thế, seed 42, không vòng cuối mẫu về đầu; ghép tới đúng số giao dịch. Giữ thứ tự/phụ thuộc cục bộ trong block, không giữ liên hệ xa, thời gian nắm giữ khác nhau, tái định cỡ vốn hay halt. Phân vị 2,5/50/97,5% của mean net P&L chỉ là kịch bản có điều kiện trên lịch sử, không phải CI hoặc xác suất tương lai. |
| Regime khi vào | Nhãn từ đúng 61 nến đã đóng **trước** bar mở vị thế, dùng profile giá của market_regime. Không có dữ liệu depth/spread lịch sử đồng bộ, không suy ra được điều kiện thực thi hoặc tín hiệu vào lệnh. |
| Ba lát thời gian | Ba đoạn liền nhau của cùng một tài khoản. Mỗi đoạn báo return mark-to-market, P&L vị thế được gán thời điểm đóng, không độc lập; vị thế băng qua ranh giới có thể tạo khác biệt giữa hai phép đo. |
| Không giao dịch | Tỷ lệ bar không mở vị thế mới; tỷ lệ bar hoàn toàn phẳng (không có vị thế mang từ trước hay mở trong bar). Không phải tỷ lệ chính xác thời gian theo giây hoặc tỷ lệ vốn tăng; một vị thế mở lâu có thể ít lần vào nhưng phơi nhiễm cao. |

## Nguồn phương pháp

- [Bailey et al., *The Probability of Backtest Overfitting*](https://escholarship.org/uc/item/4w1110bb):
  chọn từ nhiều phép backtest trên dữ liệu trùng nhau tăng rủi ro overfit.
  180 ca không phải 180 thử nghiệm độc lập. Cần khóa giả thuyết và cách
  chọn trước trên một tập khác; sau đó kiểm ngoài mẫu chưa xem và theo
  thời gian thực giấy. Module không tuyên bố đã đo PBO bằng CSCV.
- [NIST, *Confidence intervals for proportions*](https://itl.nist.gov/div898/handbook/prc/section2/prc241.htm):
  công thức Wilson. Dùng như mốc tham chiếu với giả định nêu trên, không
  dùng p-value hay điều chỉnh tùy tiện khi không có mô hình phụ thuộc.
- [Dimitris N. Politis, *The Impact of Bootstrap Methods on Time Series Analysis*](https://projecteuclid.org/journals/statistical-science/volume-18/issue-2/The-Impact-of-Bootstrap-Methods-on-Time-Series-Analysis/10.1214/ss/1063994977.full):
  phụ thuộc chuỗi đòi hỏi cách tái lấy mẫu khác IID. Các block 3/6 là
  lựa chọn minh họa đặt trước, không phải ước lượng block tối ưu.
- [Novy-Marx & Velikov, *A Taxonomy of Anomalies and Their Trading Costs*](https://doi.org/10.1093/rfs/hhv063):
  kết quả trước chi phí có thể suy giảm mạnh sau chi phí và turnover.
  Nghiên cứu này về cổ phiếu, không chứng minh lợi thế cho crypto;
  dùng để biện minh kiểm tra độ nhạy chi phí, không sao chép tham số.

## Chạy tái lập

```sh
python -m tradebot.winrate_validation --dataset run/btc-100d.json > report.json
python -m pytest -q tests/test_winrate_validation.py
```

JSON giữ toàn bộ ca, các lát, nguyên nhân chặn và hash file/canonical dataset.
Dữ liệu thô không đưa lên repo. Không thay đổi engine hay strategy đang chạy,
không đổi cờ, không điều chỉnh rule sau khi chạy.

## Kết quả quan sát trên hai tập cũ (28/12/2026)

Toàn bộ giao thức và mã đầu tiên khóa trong commit cục bộ `6b45a2f`, trước
khi chạy. 180/180 ca gốc, canonical/raw dataset hash và 17 số liệu chung
(gồm tham số, số nến, lãi/lỗ ròng, vốn cuối, DD, phí, funding, thắng/thua/hòa,
thanh lý và dừng) khớp dữ liệu báo cáo #31; không thay engine. Các số dưới
đây chỉ mô tả lịch sử, không phải thử nghiệm ngoài mẫu mới.

- [BTC 100 ngày 1h — 99 dòng](research/winrate/btc-100d-1h-diagnostics.csv)
- [BTC tháng 12 4h — 99 dòng](research/winrate/btc-dec-4h-diagnostics.csv)

Mỗi CSV gồm 90 ca SMA, 8 ca chuẩn so sánh thứ cấp (4 × 2 phí) và 1 ca
tiền mặt. Hàng theo thứ tự giao thức, không xếp hạng. Ô rỗng = null. Trường
`entry_regimes` là `[wins, closed, expectancy_quote]`; trường
`chronological_slices` là `[số nến, return mark-to-market, wins, closed]`.
Toàn bộ chỉ số chi tiết từng nhóm có trong đầu ra JSON của CLI.

| Mốc SMA 8/24, 1x | BTC 1h cơ sở | BTC 1h phí x2 | BTC 4h cơ sở | BTC 4h phí x2 |
|---|---:|---:|---:|---:|
| Thắng / đóng | 35/115 | 29/115 | 3/8 | 3/8 |
| Win rate | 30,43% | 25,22% | 37,50% | 37,50% |
| Net return | +1,139% | −1,152% | −1,396% | −1,554% |
| Expectancy (USDT ảo/vị thế) | +0,99 | −1,00 | −17,45 | −19,43 |
| Khoảng Wilson IID tham chiếu | 22,77–39,36% | Có, chỉ tham chiếu | Không đủ mẫu | Không đủ mẫu |

- Với mốc 1h: trung bình lệnh thắng +27,78, lệnh thua −10,73 USDT ảo.
  Tỷ lệ hòa vốn mô tả (bỏ ca hòa) 27,86%; profit factor 1,133. Dù win
  rate thấp có một chút P&L dương, đây không phải bằng chứng lợi thế bền:
  cả hai đuôi block expectancy P2,5 đều âm (−4,40 / −4,27 USDT), ca tệ
  −46,09, chuỗi thua dài nhất 9. Gấp đôi chi phí thì net âm. 45/45 ca
  stress 1h âm, 71/90 đủ ngưỡng mẫu mô tả. Có 17/90 ca dương nhưng
  không được chọn ca cao nhất. 1h chỉ 0,04% nến hoàn toàn phẳng dù 95,15%
  không mở lệnh mới: phần lớn thời gian vẫn giữ vị thế.
- Mốc 1h theo regime lúc mở: range 14/59 thắng, expectancy −4,46; uncertain
  19/51 thắng, expectancy +6,04; các nhóm khác chỉ 1–2 ca. Không đủ chứng
  cứ để biến nhóm tốt hơn thành filter: chưa test filter, không có book
  history, dữ liệu đã xem. Ba khoảng mark-to-market: −1,41%, −1,02%,
  +3,64%. Không lãi liên tục.
- 4h cả 90/90 net âm, cả 90/90 dưới 30 vị thế, 18 ca thanh lý. Thậm chí
  **reversal-5** 1x mốc thứ cấp thắng **14/25 = 56%** nhưng net **−1,749%**,
  expectancy −7,00 USDT: không thể tối ưu win rate riêng. Long-only
  1/1 thắng +1,13% chỉ có một vị thế, hoàn toàn không đủ mẫu. Tiền mặt
  0 vị thế, 0% return, win rate null.
- Các mốc trend-8/trend-20/reversal-5 và hold-long bổ sung ở tập 1h đều
  âm ở cả hai chi phí. Cả 90 cặp SMA (mỗi cặp hai mức phí) bị chặn; tất cả
  mốc thứ cấp cũng bị chặn. Đòn bẩy trong ma trận này không giải quyết expectancy sau chi phí.

### Mốc đọc tiếp (không phải chọn từ kết quả)

Tập trung đo tỷ lệ cơ hội có lợi sau chi phí, giảm giao dịch khi thiếu dữ liệu
thanh khoản, giữ kỷ luật giá/độ trễ và hạn chế đuôi lỗ. Chốt trước một giao thức
test trên tập mới, không đổi ngưỡng dựa vào dòng range/uncertain trên. So sánh
bằng tiền giấy trên giai đoạn chưa xem, cùng rủi ro và chi phí; nếu mẫu chưa
đủ thì giữ trạng thái chưa có bằng chứng. Không tăng leverage, gấp thếp hoặc
chuyển sang tiền thật để bù tỷ lệ thắng thấp.

Dữ liệu và báo cáo đầu ra thực tế có SHA-256:

| Tập | SHA-256 file input | SHA-256 JSON đầu ra |
|---|---|---|
| BTC 1h | `2dc37da7262951d9e03c0a1da6ecd6da3cb6555aecc80c23ac8dbdbef7cc0a93` | `3b7cb44c01c3b897d5ed9a307d8a92882026057fcf8f4d3d5907748d77ec525e` |
| BTC 4h | `f0bba8dc051c6f57ab629579ee691ed6160f3c2f3ba50b02f4af58e2f58651d0` | `91ec13323937b44afb2bf362494a3d694fb3fd03ea8d9d9989df6c8b7ed1d124` |

Nguồn venue do dữ liệu khai báo, không phải xác nhận khớp lệnh trên sàn.
