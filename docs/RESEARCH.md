# Nghiên cứu giao dịch: kiểm định một ý tưởng trước khi tin vào nó

**10 triệu → 100 tỷ đồng là tăng 10.000 lần, không phải tiêu chí mà backtest có thể chứng minh.** Ví dụ một chuỗi lãi ròng đều đặn 20%/năm vẫn cần hơn 50 năm để tăng 10.000 lần, chưa kể lạm phát hay thuế. Đây là minh họa số học, không phải dự báo. Một hệ thống có thể thắng rất thường xuyên nhưng mất toàn bộ khoản lãi trong một lần thanh lý. Không có quyền đặt lệnh tiền thật trong phần nghiên cứu.

## Từ bằng chứng đến giả thuyết có thể bác bỏ

| Ý tưởng | Cơ sở nghiên cứu | Điều bot thực sự thử |
|---|---|---|
| Đi theo xu hướng | [Moskowitz, Ooi & Pedersen, 2012](https://doi.org/10.1016/j.jfineco.2011.11.003) tìm thấy động lượng chuỗi thời gian trong mẫu lịch sử **58 hợp đồng truyền thống**, nổi bật theo tháng. [Liu & Tsyvinski](https://www.nber.org/papers/w24877) nghiên cứu lợi suất và động lượng của ba đồng tiền mã hóa trong mẫu lịch sử. | Hai quy tắc xác định hướng từ mức đóng cửa so với 8 hoặc 20 nến trước. Đây là **giả thuyết minh họa**, không phải tái lập giao dịch trong hai bài báo; '8 nến' không mặc nhiên là 8 ngày. |
| Đảo chiều ngắn hạn | [Nagel, *Evaporating Liquidity*](https://www.nber.org/papers/w17653) giải thích đảo chiều ngắn hạn như phần bù cung cấp thanh khoản trong **thị trường cổ phiếu**, thay đổi theo điều kiện thị trường. | Một quy tắc lấy hướng ngược với biến động 5 nến để đối chứng. Nó không quan sát sổ lệnh, không làm market making; khi có xu hướng mạnh hoặc phí lớn, kết quả có thể âm. |
| Basis và funding | [BIS Working Paper 1087, *Crypto carry*](https://www.bis.org/publ/work1087.htm) phân tích chênh lệch spot–futures của BTC/ETH và lý do chênh lệch có thể kéo dài. Basis của hợp đồng có ngày đáo hạn **khác** khoản funding thực trả giữa hai phía của perpetual. | Funding thực tế (nếu cung cấp) là dòng tiền theo dấu trong mô hình. **Chưa** mô phỏng hai chân spot–futures; không diễn giải funding dương là lãi chắc. Hai chân có thể khớp lệch thời điểm, phát sinh phí, margin call, rủi ro đối tác. |
| Đừng giao dịch khi không có lợi thế | Mức chuẩn đơn giản giúp phân biệt kỹ năng chọn thời điểm với thị trường tăng. | Tiền mặt là ứng viên thực sự và thắng nếu hòa điểm. Báo cáo so sánh với tiền mặt và vị thế perpetual long luôn bật theo cùng ngân sách/phí/giới hạn rủi ro. **Không** gọi long perpetual là mua spot. |

## Walk-forward: biết ở thời điểm nào thì được dùng dữ liệu đó

1. **Chốt trước** cặp, sàn, khung nến, dải UTC, nguồn mark, funding thực trả, chi phí, vốn, giới hạn rủi ro và số nến huấn luyện/kiểm. Giữ nguyên file, config, phiên bản chương trình và cả kết quả xấu.
2. Chỉ nhìn cửa sổ quá khứ. Chạy độc lập bốn ứng viên trên cùng dữ liệu. Chia đường vốn huấn luyện thành ba đoạn liên tiếp; **điểm = trung vị lợi suất ròng ba đoạn − sụt giảm lớn nhất cả cửa sổ**. Đây là tiêu chí mô tả tự chọn, không phải dự báo lợi nhuận hay kiểm định ý nghĩa thống kê. Điều chỉnh nó sau khi xem kết quả chính là một lần thử mới.
3. Khóa lựa chọn cho cửa sổ kiểm liền sau. Dùng giá đóng làm tín hiệu; không được khớp trước giá mở cửa nến sau. Tính kết quả của **một tài khoản mô phỏng liên tục**, không khôi phục vốn hoặc xóa lệnh ở ranh giới cửa sổ. Khi chuyển sang cửa sổ tiếp, phần lịch sử đã xảy ra mới được dùng lại để huấn luyện.
4. So sánh lãi ròng, sụt giảm vốn từ đỉnh xuống đáy, các cửa sổ thua, phí, funding, thanh lý và số giao dịch đã đóng. Không có giao dịch thì win rate không xác định, **không phải 100%**. Bản chạy chi phí gấp đôi giữ nguyên tín hiệu đã chọn; không thể tuyên bố một chiến lược bền vững nếu nó chỉ thắng với giả định khớp lệnh quá đẹp.
5. Chạy tiếp tiền ảo trên dữ liệu đến sau ngày chốt. Chỉ so kết quả với kế hoạch đã ghi từ trước. Khi đổi quy tắc, bắt đầu giai đoạn đánh giá mới.

Hàm Python: `tradebot.research.walk_forward(candles, marks=mark_candles, funding=actual_events, train_bars=120, test_bars=40, config=cfg)`. Đơn vị thời gian là **nến**; kết quả lợi suất và drawdown là tỷ lệ (0,02 = 2%). `folds` liệt kê đủ giai đoạn huấn luyện, điểm của từng ứng viên, lựa chọn và kết quả giai đoạn chưa dùng để chọn. `benchmarks` và `stress_double_cost` báo cùng cửa sổ ngoài mẫu. Cửa sổ cuối không đủ số nến vẫn được báo, không cắt bỏ để làm đẹp kết quả.

**Giới hạn:** [Bailey và cộng sự, *The Probability of Backtest Overfitting*](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf) chỉ ra rủi ro chọn kết quả tốt nhất sau nhiều lần thử. Walk-forward không xóa được thiên lệch sống sót khi chỉ chọn đồng đang nổi, rủi ro thay đổi chế độ hay việc người thiết kế nhìn lại tập kiểm nhiều lần. Mẫu ngắn là smoke test, không phải bằng chứng có lợi thế. Mục đích của bot là giúp **loại** ý tưởng yếu, không phải hứa biến 10 triệu thành 100 tỷ.
