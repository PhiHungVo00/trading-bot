# Toobit Instant Demo: thử một vòng mở và đóng vị thế không cần đăng ký

**Ngày 29/12/2026 · Phạm vi: giao diện web khách của sàn, tiền ảo.** Đã kiểm tra một việc: người chưa có tài khoản cá nhân có thể mở rồi đóng một vị thế trên giao diện demo của chính Toobit. **Bot không đặt lệnh này.** Không có giao dịch bằng tiền thật; đây không phải phép đo tỷ lệ thắng.

## Kết quả quan sát

| Bước | Kết quả trên giao diện demo |
|---|---|
| Bắt đầu | Hiện nhãn tài khoản demo, số dư **10.000 USDT ảo**. Không tạo tài khoản cá nhân, không nạp tiền. |
| Mở | Mở thủ công một vị thế mua BTCUSDT perpetual, ký quỹ chéo, 1×; giá trị yêu cầu 10 USDT ảo. Số lượng khớp hiển thị xấp xỉ 0,0002 BTC. |
| Đóng | Chênh lệch giá theo hướng có lợi, tương ứng khoảng +0,00086 USDT trước chi phí. Tuy nhiên, hộp kết quả của sàn báo **lỗ ròng 0,01484203 USDT ảo**. Không suy ngược biểu phí từ một lần khớp. |
| Đối soát | Cuối lượt: **9.999,9851 USDT ảo** theo độ chính xác hiển thị; **0 vị thế, 0 lệnh chờ**. |

Để kiểm lại luồng giao diện, mở [hướng dẫn Instant Demo chính thức](https://www.toobit.com/support/experience-futures-trading-risk-free-with-instant-demo), chọn **Instant Demo** ở trang đăng ký (không điền tài khoản). Kiểm tra nhãn demo và số dư ảo trước khi thao tác; khi đóng, kiểm cả mục vị thế lẫn lệnh chờ. Sàn công bố phiên khách có hạn **7 ngày** và có thể yêu cầu xác minh bảo mật. Kết quả lãi/lỗ không phải giá trị kỳ vọng khi lặp lại.

## Phần nào bot có thể làm mà không cần tài khoản?

| Cách thử | Ai ghi nhận khớp lệnh? | Phạm vi đã xác minh |
|---|---|---|
| Thao tác tay trên Instant Demo | Sàn, trong phiên demo | Đã thử mở và đóng. Không chứng minh bot kết nối được. |
| Dùng dữ liệu thị trường công khai và sổ mô phỏng nội bộ | Sổ cục bộ của bot; sàn **không** nhận lệnh | [API dữ liệu USDT-M](https://api-docs.toobit.com/api/usdt-m-market-data.html) công bố các điểm đọc. Chưa chạy chiến lược theo thời gian thực trong lần kiểm này. |
| Bot gửi lệnh ảo và nhận xác nhận của sàn | Phải là hệ thống demo chính thức của sàn | Chưa xác minh được API đặt lệnh dành cho khách. Theo [tài liệu quyền API](https://api-docs.toobit.com/agent/mcp-server.html), dữ liệu thị trường không cần khóa; chức năng đặt/hủy lệnh được mô tả lại cần khóa có quyền giao dịch. **Khóa giao dịch thông thường không chứng minh đó là môi trường demo.** |

Không dùng phiên khách làm API, không tự động hóa nút trên web, không dùng khóa tài khoản thật. Nếu cần lệnh do sàn xác nhận qua API, phải xác minh tài liệu và môi trường **chỉ dùng tiền ảo** trước; nếu sàn yêu cầu tài khoản demo thì bước đó không đáp ứng điều kiện “không tài khoản”. Tôn trọng [giới hạn vùng](https://www.toobit.com/announcement/notice-on-regional-service-availability) và [điều khoản của sàn](https://www.toobit.com/en-US/support/toobit-terms-of-use); dừng nếu bị chặn. Không công khai dữ liệu thị trường thô hoặc thông tin phiên.

## Lần kiểm chiến lược kế tiếp (đề xuất, chưa chạy)

1. Trước khi nhận dữ liệu tương lai, công bố mã phiên bản, hợp đồng, khung thời gian, chiến lược, điều kiện vào/ra, vốn, quy tắc phí/khớp, thời điểm bắt đầu và ngày kết thúc cố định (ít nhất 30 ngày). Tách dữ liệu khởi động khỏi dữ liệu chấm.
2. Chỉ đọc dữ liệu công khai theo điều kiện sử dụng. Đối chiếu mã hợp đồng, thời gian UTC, nến giao dịch/giá đánh dấu, funding và khoảng thiếu. Gặp nguồn cũ hoặc khoảng trống thì dừng ghi nhận khớp; không lấp bằng giá giả.
3. Tín hiệu chỉ dùng thông tin đã biết; khớp giả định ở quan sát kế tiếp với chi phí đã khóa. Tính phí hai chiều, spread, trượt giá và funding theo thời gian nắm giữ; chạy lại với chi phí gấp đôi. Giữ cả lệnh lỗ, lần bỏ qua và vị thế còn mở cuối kỳ. Không gắn nhãn “sàn đã khớp” cho dữ liệu này.
4. Người kiểm độc lập đối chiếu nguồn, dấu thời gian công bố, tính toàn vẹn dữ liệu và việc không dùng lại tập đã xem. Báo số giao dịch, mẫu số tỷ lệ thắng (hòa không tính là thắng), lợi nhuận ròng, sụt giảm vốn lớn nhất và tỷ lệ thời gian có vị thế. Đối chiếu đầy đủ ngưỡng [giao thức #62](https://github.com/PhiHungVo00/trading-bot/pull/62); dưới 100 giao dịch đóng đủ điều kiện là thiếu mẫu, không có giao dịch thì tỷ lệ thắng không xác định.
5. [Quy trình tiếp nhận dữ liệu #75](https://github.com/PhiHungVo00/trading-bot/pull/75) được thiết kế cho **Binance USD-M**, không phải Toobit. Muốn đánh giá Toobit theo quy trình tương đương phải duyệt cấu hình nguồn riêng **trước** khi quan sát; không đổi nhãn sàn cho dữ liệu. Không dùng lần bấm thử phía trên làm mẫu đánh giá hoặc căn cứ kích hoạt giao dịch thật.
