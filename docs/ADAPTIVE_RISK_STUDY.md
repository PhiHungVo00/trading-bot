# Thí nghiệm hạn mức biến thiên (chỉ mô phỏng)

Ghi trước quy tắc, không đổi engine, risk gate #62, Toobit hay giao diện đang chạy. Các nghiên cứu #31/#58 đã thử mức 1–10× cố định; đây chỉ kiểm tra một quy tắc *chọn hạn mức trước mỗi lượt*, chưa chứng minh lợi thế, không dùng dữ liệu lịch sử để chọn tham số. Không thử đặt lệnh.

## Giao thức cố định trước thực thi

- Tất cả tiền là đơn vị chuẩn hóa **giả lập**, mặc định 1.000.000 đơn vị; không phải USDT/VND và không quy đổi. Mỗi lượt giả định vị thế riêng biệt, bắt đầu sau quyết định (dấu giờ đầu vào quan sát ≤ thời điểm quyết định < thời điểm kết quả); bàn giao vốn đã chốt sang lượt mới, không có vị thế chồng hay nhồi lệnh. Chỉ các trường tín hiệu đã nhận tại quyết định đi vào chọn quy mô. Mỗi lượt nhận sẵn cùng một kết quả giả định về lợi suất *theo hướng vị thế*, biến động bất lợi cực đại và funding debit; đó không phải bộ thực thi khớp lệnh.
- Không dự đoán xác suất thắng. Điểm hỗ trợ 0–10.000 là điểm chất lượng tín hiệu do fixture cung cấp, không phải tần suất thắng. Không giao dịch nếu thiếu quan sát/đơn vị, quá hạn, thiếu depth hai phía, không biết funding/chi phí/maintenance, sai dấu giờ, không có tín hiệu, regime không thuận/trung tính hoặc điểm < 6.000.
- Cả hai chính sách cùng hạn mức gốc: 1% tài khoản cho tổn thất trong kịch bản (10–200 bps tùy cấu hình, mặc định 100), ký quỹ tối đa 10% tài khoản (10–2500 bps), gross tối đa 50% vốn (10–10.000 bps), trần leverage 6× (1–10), dừng drawdown tại 8% (tùy chỉnh 1–10%). Khóa cấu hình trước cả lượt; mọi giới hạn đều không phải cam kết ngăn lỗ.
- Adverse *planning* = 2 × biến động dự kiến từ quan sát trước + 100 bps gap, cộng chi phí khứ hồi và funding debit budget. Không tăng leverage chỉ vì volatility cao. Điều kiện buffer báo động: initial margin/ notional phải đủ cho adverse + maintenance + mọi chi phí + thêm 200 bps buffer. Luôn lấy leverage nguyên lớn nhất không vượt trần và trần buffer; benchmark có **trần cố định 2×**, không được quyền bỏ guard. Nếu 1× không đủ buffer thì đứng ngoài.
- Adaptive: nếu trend thuận và support ≥ 8.000, trần là max cấu hình, sử dụng 100% budget; trend thuận support 6.000–7.999: max 2× và 50% budget; trung tính: 1× và 25% budget. Cả hai bị giảm budget tuyến tính theo headroom drawdown (còn bao nhiêu so với ngưỡng dừng). Benchmark không thay leverage theo chất lượng sau admission, vẫn giảm headroom và chịu buffer.
- Notional luôn nhỏ nhất trong: risk budget chia tổng adverse (kịch bản sau phí), margin-cap × leverage (tính chi phí vào ngân sách), gross cap, 50% giá trị depth nhỏ hơn của hai phía (đã xác định đơn vị). Mọi phép tính làm tròn xuống, chi phí lên. Margin/ phí thực tế giả định không vượt vốn; không dùng stop-loss như cam kết. Nếu lệnh trống thì không có win. Không auto-promote.
- Hai lượt so sánh toàn bộ **định trước** dưới cơ sở và stress 2× mọi phí/slippage (cùng giả định episode). Funding debit dùng dữ liệu tổng hợp, không suy tỷ lệ sàn; không lấy funding âm giảm budget. Khi excursion + chi phí/maintenance phá buffer khả năng thanh lý thì đánh dấu kết quả không định lượng, không điền P&L giả; dừng phần còn lại. Mọi loss, tie, abstention, halt và khoảng thiếu vẫn nằm trong nhật ký; win rate chỉ mẫu có kết toán (không biến 0/0 thành 100%). Report drawdown *tại các lần settlement*, không phải drawdown intrabar của sàn.
- Synthetic fixture định trước: 1 trend mạnh biến động thấp có lời; 1 trend mạnh biến động cao thua; 1 tín hiệu yếu/thiếu; 1 trung tính thua; 1 thiếu depth; 1 stale; 1 trend mạnh sau drawdown; 1 đúng hướng nhưng chi phí thắng gross; và 1 trend trái chiều. So sánh fixed/adaptive, giữ tất cả kể cả kết quả xấu. Những kiểm thử thêm về gap, leverage cap, input dạng sai, stop phải chạy offline.

Không dùng dữ liệu thị trường thật, không suy ra khả năng x10.000 vốn, không vượt qua gate #62. Cần hợp đồng, mark, lot, funding, điều kiện size thật, replay causal với đầy đủ dữ liệu và kiểm độc lập trước khi cân nhắc nghiên cứu thực tế. Tới lúc đó vẫn chỉ là paper.

## Chạy thử và kết quả (29/12/2026)

```sh
python -m tradebot.adaptive_risk_study examples/adaptive_risk_synthetic.json
python -m pytest -q tests/test_adaptive_risk_study.py
```

Cấu hình chỉ thuộc file giả lập. `max_leverage` là **trần**, không phải mức bắt buộc; 1–10×, còn `risk_bps`, `margin_bps`, `gross_bps`, `max_drawdown_bps`, `max_age_ms` đều có biên đã mô tả. Sổ thực tế và mọi cấu hình triển khai giữ nguyên. Phần số dưới không thể dùng cho đổi tiền hay suy lợi nhuận thực tế.

Tất cả bốn phép phát lại cùng chín lượt đã định trước. Vốn 1.000.000 đơn vị giả lập. `closed` chỉ là kịch bản có giá trị kết toán tính toán, không phải lệnh thực. Lợi suất từ kết toán trước khi trừ phí/trượt và funding debit giả lập; drawdown theo mốc kết toán.

| Chính sách | Phí/trượt | Số thắng/đóng | Lãi/lỗ ròng giả lập | Lợi suất | MDD sampled | Bỏ qua |
|---|---:|---:|---:|---:|---:|---:|
| Fixed ceiling 2× | 1× | 2/5 | +663 | +0,0663% | 0,43% | 4 |
| Fixed ceiling 2× | 2× | 2/5 | −863 | −0,0863% | 0,46% | 4 |
| Adaptive | 1× | 2/5 | +6.135 | +0,6135% | 0,23% | 4 |
| Adaptive | 2× | 2/5 | +3.469 | +0,3469% | 0,25% | 4 |

Lần trend thuận, biến động thấp ở ví dụ chọn trần 6× và giá trị mô hình 450.450 đơn vị; biến động tăng cao chọn **3× và 34.373**, regime trung tính **1× và 46.992**. Số tiền vẫn do envelope rủi ro và các giới hạn quyết định, không nhảy trực tiếp lên 6× danh nghĩa của cả tài khoản. Thắng 40% cho mọi dòng, hoàn toàn do fixture được dựng; không có bằng chứng tăng tỷ lệ thắng. [Chi tiết đủ mọi lượt, cả lỗ và abstain](research/adaptive-risk-synthetic-result.json).
 
Ca phản chứng kiểm riêng: nếu tín hiệu mạnh biến động thấp thật ra sai hướng, adaptive lỗ **nhiều hơn** 2× cố định. Ca biến động vượt buffer trả kết quả không biết và dừng (không bịa giá thanh lý), ca drawdown vượt ngưỡng không được mở lại. Dữ liệu/đơn vị không rõ, quá hạn hoặc thiếu quan sát cũng trả đứng ngoài. Đây là test logic, không phải báo cáo đầu tư.

**Kiểm:** 29 test offline trên cloud, gồm CLI process thật, malformed input, mất dữ liệu, causality, biên config, phí, drawdown, thanh khoản và phản chứng; coverage module kết hợp 99% làm tròn. Chưa xác nhận CI toàn repo hoặc chạy cùng sàn. Đầu vào chỉ cho phép schema synthetic, không có network/account/order logic. Không chỉnh model dựa trên fixture và không đưa vào hành vi mặc định. Vui lòng giữ nháp để review độc lập.
