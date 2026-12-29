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
