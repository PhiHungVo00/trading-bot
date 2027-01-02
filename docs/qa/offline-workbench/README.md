# Hai ví dụ trong Phòng thử chiến lược

**Đây là bản mô phỏng trong PR nháp. Không đặt lệnh và không đo tỷ lệ thắng.**
Mã ứng dụng được kiểm từ hai đầu nhánh: API `f07d423` (#82), giao diện `4fce847` (#83). Dữ liệu cố định được đóng gói trong ứng dụng. Không dùng tài khoản sàn, ảnh dựng hay phản hồi API giả cho các ảnh dưới đây.

1. Mở ứng dụng Control, ghép đôi trên máy của bạn, chọn **Chiến lược → Thử kịch bản**. Chưa bấm **Chạy kịch bản** thì chưa có kết quả.
2. **Xếp hàng chờ khớp:** chọn **Cơ sở**, **Phí cao hơn**, rồi **Hàng chờ dài hơn**. Cơ sở giả định khớp 1,5/3 đơn vị; lãi/lỗ đang định giá là −8,985 đơn vị tiền định giá, không phải lãi đã chốt. Phí cao hơn cho −9,075; hàng chờ dài hơn không khớp. Đổi góc nhìn không tạo lần chạy mới.
3. **Đổi qua ba cặp spot:** 1.000 CASH đi qua ALPHA, BETA rồi trở về CASH. Chênh lệch giả định cơ sở là +2,485511 CASH; với phí cao và giá xấu là −6,479326288 CASH. Mở từng chặng để xem tài sản còn lại; đừng đọc chênh lệch dương đầu tiên như lợi nhuận giao dịch thực tế.
4. Tải lại trang hoặc thu hồi phiên ghép đôi để xóa kết quả khỏi màn hình. Ví dụ không ghi vào sổ giao dịch hay thay đổi bot.

| Xếp hàng chờ khớp | Ba cặp spot, trường hợp bất lợi |
| --- | --- |
| ![Màn 390 px: tiền định giá âm, 1,5 đơn vị chưa khớp](maker-390-vi.png) | ![Màn 390 px: trường hợp phí cao và giá bất lợi cho kết quả âm](triangle-390-vi.png) |

### Kiểm chứng

- Wheel cài ngoài repo. Bộ test thông thường: **851 đạt + 441 ca con**. Smoke từ wheel đã kiểm hai engine gốc, fixture, chặn mạng ngoài và truy cập SQLite trong quá trình tính.
- **12 cấu hình Chromium đạt:** 320/390/1280 px × Việt/Anh × sáng/tối; giảm chuyển động. Ghép đôi thật, đọc khả năng, chạy cả hai ví dụ bằng API thật, bàn phím và chạm, giữ focus khi chuyển ca, không tràn ngang, vùng chạm, axe, nạp lại, thu hồi phiên và so byte sổ SQLite. Ảnh ở trên chụp khi kiểm này chạy; các ảnh còn lại có trong artifact của workflow browser.
- Kiểm WebDriver từ wheel cũng chạy chuỗi ghép đôi → chạy/dừng paper → Lab → hai kịch bản → News → thu hồi ở cả ba cỡ. Kết quả Linux không thay thế việc chạy trên Windows hoặc Android.
- Windows: workflow `paper-apps / windows` chạy cùng luồng trên Python nhúng trong ZIP. Android: workflow `paper-apps / android-device` cài APK đã kiểm checksum vào emulator API 35, thao tác qua giao diện trợ năng. Xem kết quả trên **đúng đầu PR**, không dùng dòng này như xác nhận hai nền tảng đã đạt. Không có kiểm thử điện thoại vật lý hay giao dịch thật.
