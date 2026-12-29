# Hạn mức lớn hơn 10×: bảng stress giáo dục, không giao dịch

**Giao thức nghiên cứu khóa trước code/replay (29/12/2026).** Có sàn công bố mức 20×, 30×, 100× và cao hơn, nhưng không phải mọi mã và mọi giá trị vị thế đều được dùng cùng mức. Không thay giới hạn 1–10× của `FuturesConfig` trên main, không đổi #99 hay chính sách mặc định. Không kết nối sàn, không xác thực tài khoản, không đặt lệnh thật hay lệnh demo, không kiểm điều kiện truy cập hiện tại.

## Nguồn chính thức và hệ quả
- [Toobit: maximum leverage](https://www.toobit.com/en-US/blog/what-is-the-maximum-leverage-on-toobit) mô tả mức tới 200× với crypto futures đủ điều kiện; thực tế phụ thuộc sản phẩm, cặp, giá trị vị thế và risk control; không dùng giá trị tối đa quảng bá làm tham số của BTC. [Thông báo thay đổi tier 25/12/2026](https://www.toobit.com/announcement/toobit-to-adjust-leverage-and-position-limits-for-selected-usdt-perpetual-contracts) cho thấy tier có thể đổi cả khi giá không đổi.
- [Toobit: initial margin](https://www.toobit.com/en-US/support/perpetual-contracts-initial-margin-calculation) mô tả IM theo giá trị vị thế chia leverage. [Quy trình thanh lý Toobit](https://www.toobit.com/en-US/support/perpetual-futures-liquidation-mechanism) phụ thuộc mark, maintenance tier, phí đóng, funding, mode và điều kiện khớp, không đơn giản là ngược 1/leverage.
- [Bybit: risk limits](https://www.bybit.com/en/help-center/article/Risk-Limit-Perpetual-and-Expiry-Contracts), [maintenance](https://www.bybit.com/en/help-center/article/Maintenance-Margin-USDT-Contract), [initial margin](https://www.bybit.com/en/help-center/article/Initial-Margin-USDT-Contract) và [liquidation](https://www.bybit.com/en/help-center/article/UTA-Trading-Rules-Liquidation-Process) mô tả thay đổi maintenance theo tier và mark; chế độ cross hoặc hedge có thêm nội dung khác. Bybit còn có maintenance deduction và cơ chế thanh lý nhiều bậc; bài tập này không giả lập chính xác quy trình đó. Phí là một dòng tiền độc lập. Không copy biểu phí minh họa thành dữ liệu sàn.

## Mô hình đã chốt
- Chỉ JSON loại `synthetic`; tài sản không định danh sàn và mọi số tiền là **đơn vị giả lập**. Isolated, hợp đồng tuyến tính giả định, một vị thế, collateral cố định C, no auto-add, no cross. Vị thế danh nghĩa N=C×L, L nguyên dương, chọn danh sách hữu hạn từ 1–1000 và không vượt cap **cấu hình giả định** đã cung cấp. Đây là tính toán độ nhạy chứ không phải khả năng được cấp đòn bẩy hay lệnh có thể khớp. C không bao gồm tiền cá nhân.
- Cần khai báo đầy đủ cap, các tier tăng theo trần notional với maintenance không giảm, max leverage không tăng, phí vào, phí đóng dự trữ và slippage, cùng funding debit lũy kế được biết rõ. Thiếu terms hoặc mark/funding: không đánh giá như khỏe. Không suy giá trị mặc định của sàn.
- Mark input là tỷ lệ dương bps của giá vào (10.000 = 100%). Tại mark m, giá trị vị thế = N×m/10.000; Long/short unrealized = hướng × N×(m−10.000)/10.000, không phải lợi nhuận đã thực hiện. Reserve phí vào theo N (phí + slippage), phí đóng theo mark notional (phí + slippage), và funding debit lũy kế phải tách riêng. Dùng integer, làm tròn thận trọng về phía bất lợi. Giữ riêng chi phí vào/cumulative debit, maintenance và reserve phí đóng. Không mô hình funding credit hay ngụ ý biểu phí thật.
- Bậc được chọn bởi mark notional, làm tròn lên. Nếu vượt toàn bộ tier ở đầu thì reject; nếu sau đầu vào mark khiến tier không còn cho mức leverage khai báo, stop unknown; không tự giảm vị thế. Nếu margin ban đầu không đủ maintenance + fees, reject trước khi đọc trajectory. Tại sample, collateral + PnL chưa thực hiện − entry fee − funding phải lớn hơn maintenance + closing reserve. Không đủ thì đánh dấu có khả năng thanh lý; ≤0 thì cảnh báo insolvency. Không tự đặt giá thanh lý, không giả cắt loss ở collateral, không công bố lãi/lỗ sau đó. Cả kết quả khỏe ở sample không chứng minh đã qua hết rủi ro trong khoảng giữa hai sample.
- Trajectory phải nhận sequence timestamps theo cadence đã khai báo, đầu tiên là entry mark 10.000, funding debit 0, sau đó thứ tự tăng đúng bước; nếu mất hoặc gap ở bất kỳ vị trí nào, stop chưa biết. Đưa mọi dòng sau ngừng vào báo cáo dạng không đánh giá; không hồi sinh vị thế khi mark phục hồi. Không coi healthy là khớp thật. Không có tỷ lệ thắng/đóng lệnh hay return trên vốn.
- Synthetic cố định: collateral 10.000, leverage 20/30/100/200, cap 200; maintenance bậc tới 2.000.000 là 50bps, mức tiếp đến 5.000.000 là 100bps và max 100×; phí vào/đóng 10bps mỗi bên, slippage 5bps mỗi bên, funding debit tăng từ 0. Mark −0,2%, −0,5%, −1%, −3%, −5%, phục hồi +2%. Ca khác test gap, funding thiếu, thanh khoản/mark không biết, short, tier overflow và insolvency. Các con số **tự đặt**, không đại diện sàn hoặc đề xuất một mức leverage.

## Kết quả thử tổng hợp

```sh
python -m tradebot.high_leverage_stress examples/high_leverage_synthetic.json
python -m pytest -q tests/test_high_leverage_stress.py
```

Cùng 10.000 đơn vị collateral giả. Các tỷ số 50 bps maintenance và 15 bps/chiều phí+trượt **là giả định của bài tập**, không phải biểu phí Toobit/Bybit. So sánh cùng bảy mark, không thay đổi đường giá để chọn kết quả tốt.

| Leverage | N danh nghĩa giả | Sample cuối chưa chặn | Sample đầu chặn | Trạng thái tại sample chặn |
|---:|---:|---:|---:|---|
| 20× | 200.000 | −3% | −5% | Collateral theo mark sau phí vào/funding −400; có thể thanh lý, không biết kết quả khớp |
| 30× | 300.000 | −1% | −3% | Còn 470, nhỏ hơn maintenance + close reserve 1.892; có thể thanh lý |
| 100× | 1.000.000 | 0% | −0,2% | Còn 6.480, yêu cầu 6.487; chênh −7, có thể thanh lý |
| 200× | 2.000.000 | Không có | 0% | Thiếu 6.000 so với maintenance + fees; từ chối đầu vào |

Sample không bị chặn không phải giá thanh lý chính xác hay bảo đảm khỏe giữa hai sample. Khi mô hình chạm điều kiện thanh lý, **không báo lãi/lỗ cuối kỳ** và không tạo khớp giả khi mark phục hồi +2%; không báo mức lỗ cứng. Tỷ lệ thắng không xác định. [Đầy đủ 28 dòng quan sát giả định, gồm cả phần không đánh giá](research/high-leverage-synthetic-result.json).

Ca kiểm riêng trên **điều khoản tự đặt** 500×, maintenance 1 bp, zero fee: entry qua screen nhưng mark −0,2% báo insolvency. Điều này không có nghĩa có hợp đồng thực nào với điều khoản đó; giới hạn kỹ thuật CLI 1000× chỉ là phạm vi input, không phải lời khuyên hoặc mức sàn cho phép. Tier overflow, tier không cho mức leverage, gap, thiếu funding và missing mark đều ngừng xác minh. Khi chưa có chứng cứ đơn vị Toobit và cấu hình hợp đồng thật, không đưa phần này vào sổ giao dịch.

**Kiểm:** 26/26 test offline cloud, CLI subprocess thật, coverage kết hợp 99% làm tròn. Giữ engine và #99 không thay đổi, chỉ synthetic diagnostics; chưa xác nhận CI toàn repo hoặc release. Không thực hiện yêu cầu dữ liệu thị trường, lệnh, tài khoản, ghi máy Windows, hoặc đặt lịch giao dịch.
