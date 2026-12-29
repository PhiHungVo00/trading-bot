# Sổ quan sát L1 theo thời gian thực (chỉ mô phỏng)

## Giao thức khóa trước, phiên bản 1

Phần này bổ sung vào sổ paper điều khiển (#23), không thay giao thức futures
(#62), biên nhận dữ liệu lịch sử (#75) hoặc kiểm kê số lần thử (#78). Một sổ
SQLite mới chỉ chứa **một** thí nghiệm và một cửa sổ tương lai. Công bố biên nhận
kèm mã băm giao thức trước khi thu dữ liệu; sổ tự tạo trên máy không phải dấu
thời gian độc lập và không ngăn người vận hành bỏ một sổ bất lợi.

- Đăng ký nguồn, thị trường, đơn vị khối lượng, mã cặp, thời điểm bắt đầu và kết
  thúc, nhịp lấy mẫu, độ trễ, phí, trượt giá và bộ tham số trước khi bật. Nguồn
  do bên ngoài cung cấp, chỉ nhận ảnh sổ lệnh L1; không tự gọi mạng, không giữ
  tài khoản hay đặt lệnh sàn. Không dùng dữ liệu quá khứ để lấp khoảng trống.
- Mỗi ô thời gian xử lý một lần; không suy ra số thứ tự gói tin từ thời gian.
  Ghi cả lần không có dữ liệu, từ chối, đứng ngoài, vào/ra vị thế và còn mở.
  Không đánh giá lại sau khi dừng. Thí nghiệm hiện tại khác việc giao dịch thử
  trực tiếp trên sàn.
- Tín hiệu kiểm chứng đường ống: mid tăng so với ô liền trước theo ngưỡng đã
  khóa. Chỉ giả lập mua ở **ask của ảnh sau**, sau độ trễ; bán ở bid sau số ô
  đã định. Có trượt giá bất lợi và phí cả hai chiều, thêm kịch bản gấp đôi.
  So khối lượng ở giá tốt nhất; không giả định lệnh lớn khớp hết. Không có
  short, vay hay tăng vốn khi thua. Đây không phải khuyến nghị chiến lược.
- Chỉ mô phỏng vị thế spot khi khối lượng đã biết là đồng cơ sở. Không tự đổi
  số hợp đồng thành BTC; ảnh Toobit BTC-SWAP-USDT là phái sinh: chỉ quan sát,
  không tính lãi/lỗ. Dừng hoặc hết kỳ không tự thanh lý; vị thế mở và ngày đánh
  dấu gần nhất vẫn hiển thị, kể cả sau khoảng trống. Không tính vị thế mở là
  thắng. Tỷ lệ thắng 0/0 là không xác định. Không tự đưa vào sử dụng kể cả
  khi toàn bộ các lượt đóng quan sát được đều thắng.

## Thử qua bản đã cài

Chuẩn bị cửa sổ **trong tương lai**, đăng ký và bật trước khi tới giờ. Ví dụ
dưới đây đăng ký **chỉ quan sát** với định danh nguồn của adapter công khai
Toobit. Lệnh không kết nối sàn. Ví dụ dùng trình bao POSIX; trên Windows có
thể chuyển cùng JSON vào stdin từ PowerShell.

```sh
python -c 'import json,time; print(json.dumps(dict(venue="toobit", market="linear-perpetual", symbol="BTC-SWAP-USDT", provenance="toobit-public-rest", size_unit="native-unknown", start_ms=(time.time_ns()//1000000)+60000, slots=12, cadence_ms=60000, max_age_ms=1500, latency_ms=500, hold_slots=2, threshold_bps=25, fee_bps=10, slip_bps=5)))' | python -m tradebot.forward_l1 register paper-l1.sqlite --input
python -m tradebot.forward_l1 start paper-l1.sqlite
python -m tradebot.forward_l1 status paper-l1.sqlite
```

Trong mỗi ô thời gian, bên vận hành truyền một quan sát **mới** do nguồn độc lập
thu và kiểm tra; không thay bằng ví dụ tổng hợp. Qua Python, hàm
`book_input(book)` chuyển đối tượng của adapter thành JSON. Khóa bắt buộc:
`venue, market, symbol, provenance, size_unit, event_ms, received_ms, bid, ask,
bid_size, ask_size`; giá/lượng là chuỗi thập phân dương, thời gian là mili giây
UTC. Tệp JSON phải được tạo trong chính ô chưa xử lý, không phải một tệp cũ
được gắn giờ mới.

```sh
python -m tradebot.forward_l1 observe paper-l1.sqlite --input < current-book.json
# Nếu không có nguồn, ghi nhận thiếu thay vì bịa dữ liệu:
python -m tradebot.forward_l1 observe paper-l1.sqlite
python -m tradebot.forward_l1 history paper-l1.sqlite
python -m tradebot.forward_l1 stop paper-l1.sqlite
```

`stop` kết thúc không cho mở lại cùng sổ. Khi hết kỳ mà ứng dụng không hoạt
động, lần `observe` hay `stop` tiếp theo chốt các ô bị lỡ; `status` chỉ đọc.
Không có định thời chạy ngầm trong công cụ này. Sổ mặc định không gửi ra ngoài.
Định danh nguồn là khai báo của bên thu, không phải chứng thực độc lập. Khi xem
`mark`, nếu `enough_size=false` hoặc thiếu dữ liệu gần nhất thì đó là đánh dấu
tham khảo có thời điểm, **không phải** tiền có thể rút hay lần khớp đã xác nhận.
Giả lập spot không mô hình hóa độ ưu tiên hàng đợi, thiếu thanh khoản giữa các
ảnh hoặc bước khối lượng cụ thể của sàn. Giao thức này không thay kiểm định
ngoài mẫu và không tạo lệnh thử hay lệnh thật trên Toobit.

**Ràng buộc nguồn:** `toobit-public-rest` chỉ nhận cặp `toobit/BTC-SWAP-USDT`. Cặp này phải khai báo `linear-perpetual` và `native-unknown`, kể cả khi nhập tay hoặc đổi tên nguồn. Khai báo sai bị từ chối trước khi tạo phiên; không tự sửa nhãn, không tính khớp lệnh. Dữ liệu tổng hợp phải ghi rõ là tổng hợp; tên nguồn hợp lệ không chứng minh bản ghi đến từ sàn. Sổ cũ không được sửa hay xác minh lại bằng thay đổi này.
