# Kiểm thử sổ perpetual: lô/hệ số, phí, funding và rủi ro

Đây là **luồng kiểm thử tổng hợp**, không phải nghiên cứu hiệu quả và không
phải một tài khoản sàn. Bổ sung vào engine perpetual sẵn có (#3/#12/#14),
không thay mặc định của engine hoặc bất kỳ đường dẫn mạng nào.

```sh
python -m tradebot.futures_fixture --help
python -m tradebot.futures_fixture my-synthetic-check --leverage 2
```

CLI yêu cầu tên thư mục chưa có, không cần tài khoản, token hay mạng. Đòn bẩy
mô phỏng có thể đổi 1–10 để đo độ nhạy, mặc định 2, ngân sách mỗi vị thế tối đa
10% tiền còn lại. Đây chỉ là tham số thử, không phải khuyến nghị đòn bẩy.
Hướng long/short là kịch bản cố định kiểm tra kế toán, không phải tín hiệu
đầu tư. Bắt đầu với 1.000 đơn vị margin tổng hợp, hiện tham chiếu vốn ảo
10.000.000 VND bằng cách nhân tỷ lệ vốn đầu/cuối (không phải tỷ giá VND/USDT
hay số tiền có thể rút).

- Cùng một sổ đã có, khóa cấu hình lot, multiplier và nguồn fixture trước
  lần đầu. Contract fixture định nghĩa 1 hợp đồng = 0,05 đơn vị base và
  market lot từng hợp đồng nguyên. Dùng logic static market filter đã có để
  làm tròn **xuống**, từ chối khi thiếu lot/minimum notional. Sau khi làm
  tròn, chỉ giữ đúng phần margin và phí cần dùng.
- Chỉ mở ở mốc ý định đã ghi theo thời gian nhận trước đó. Lot bị từ chối
  được ghi vào sổ, không thử mở lại hồi tố ở mốc chưa quan sát. Báo thiếu mẫu,
  feed gap, thay đổi dữ liệu/quy tắc không phải cơ hội khớp lệnh.
- Chạy 3 kịch bản: phí/trượt giá 5 bps mỗi chân, gấp đôi chi phí, và stress
  mark cực đoan. Funding settlement có thời gian và giá mark riêng.
  Tỷ lệ thắng chỉ dùng vị thế đã đóng. Lỗ, vị thế đang mở, thanh lý giả lập
  và giá trị vốn đánh dấu không được loại bỏ. Engine dùng margin cô lập,
  không mô phỏng chính xác rủi ro tầng mức sàn, phí thanh lý, queue hoặc
  thanh khoản sổ lệnh.
- Spec này **chỉ** được nhận vào sổ persistent nếu venue là `synthetic`
  và symbol khớp fixture. Không chấp nhận spec tự khai cho dữ liệu thực.
  Mô hình lịch sử cũ vẫn có kích thước liên tục; không tuyên bố nó đã đạt
  lot rule ngoài sàn. Đơn vị lượng REST depth Toobit chưa được xác minh,
  nên #95 chỉ quan sát; không tự dùng multiplier fixture để tạo fill.

Không có số tỷ lệ thắng/ROI dự báo từ fixture; không tự chọn hoặc phát hành
mô hình. Tất cả kết quả ở đây đều là QA tổng hợp. Test gồm lot/min-notional,
nguồn sai, ngăn đổi spec, thời gian thật sự của ý định, gap/stale, giữ lỗ,
phí/funding, leverage biến đổi, stress thanh lý, CLI và dữ liệu lưu.
