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
- [Lahiri, *The Impact of Bootstrap Methods on Time Series Analysis*](https://projecteuclid.org/journals/statistical-science/volume-18/issue-2/The-Impact-of-Bootstrap-Methods-on-Time-Series-Analysis/10.1214/ss/1063994977.full):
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
