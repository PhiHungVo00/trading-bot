# Toobit: thu dữ liệu công khai vào sổ quan sát trên máy

Máy chỉ đọc sổ lệnh công khai của BTC-SWAP-USDT; phiên này **không đăng nhập,
không đặt lệnh thật hoặc lệnh demo trên sàn, không tạo lần khớp cục bộ**.
Khối lượng nguyên bản chưa xác minh là số hợp đồng hay BTC. Không có tỷ lệ
thắng hay lãi/lỗ để báo. Không sửa giờ máy, không tự thử lại qua IP khác.

```sh
python -m tradebot.toobit_forward --help
# Chỉ người muốn chạy mới thêm --public. Tên tệp phải mới.
python -m tradebot.toobit_forward my-local-observation.sqlite --public --slots 3 --cadence 10
```

Chạy ở cửa sổ dòng lệnh, không có dịch vụ nền. Nhấn **Ctrl+C** để dừng.
Đăng ký một giao thức trong tương lai trước lần đọc đầu tiên; chỉ có thể dùng
một lần cho mỗi tệp. Mặc định 3 ô, mỗi ô 10 giây. Cho phép 3–60 ô, cách nhau
5–60 giây, cả phiên không quá 15 phút; tối đa một GET cho mỗi ô. Thời gian
gốc của sàn và lúc nhận được lưu riêng. Ô bị lỡ không được điền lại. Dừng khi
nguồn không dùng được, đồng hồ nhảy hoặc dữ liệu không đúng định danh. Trường
`observed_slots` chỉ đếm quan sát hợp lệ; `missing_slots` chỉ tính các ô đã ghi
nhưng không có quan sát. Các ô tương lai sau khi dừng sớm không được tính.

Chỉ chia sẻ bản tóm tắt trên màn hình nếu cần. Sổ SQLite chứa giá/khối lượng
cấp 1 thật khi chạy với sàn; giữ trên máy, **không đẩy sổ lên Git**. Sổ này do
người dùng quản lý, không phải chứng nhận độc lập của sàn. Kết quả kiểm thử
tự động dùng dữ liệu tổng hợp và chặn socket, không phải phiên thị trường thật.

**Triển khai:** ghép adapter công khai của #88 (`e4f0b8ba`) với sổ #90
(`58c4eb77`) và bảo vệ định danh #94 (`1a4c26e4`). Mọi quan sát đều đi qua `PublicFeed.depth()` và
`forward_l1.session()`. Chỉ nhận Book thật của adapter với định danh cố định;
không có tham số CLI để tự đổi nguồn, loại thị trường hoặc đơn vị. Đã ghép chẩn đoán đồng hồ #88 và bảo vệ định danh khi nạp tay của #94. Xem [adapter](TOOBIT_PUBLIC_OBSERVATION.md) và
[giao thức](FORWARD_L1.md).
