# Cổng nghiệm thu gói Vua Cờ Bạc tích hợp (chưa phát hành)

Sau PR #45, mọi nền tảng chạy cùng một paper controller và một giao diện đã ghép nối. Không mở máy chủ nghiên cứu thứ hai từ tab. Chưa gộp bản giao diện cũ, chưa công bố bản phát hành.

| Kiểm | Bản cần thực thi |
|---|---|
| Web | Tạo và cài wheel Python sạch vào venv ngoài checkout, dùng ChromeDriver kiểm 320/390/1280 px hết 5 tab, bật/tạm dừng, Lab mẫu, bản tin cũ/mẫu và ngắt ghép nối. |
| Windows | Giải nén đúng gói portable x64 (runtime PSF được ghim SHA-256). Chạy entry point host đã đóng gói, kiểm worker và API rồi thực hiện cùng luồng Chrome từ Python nhúng trong gói. |
| Android | Cài đúng APK debug của job build sau khi kiểm SHA-256 và chữ ký. Host chạy từ wheel mới cài. Ghép bằng mã dùng một lần (USB forward trên máy giả lập API 35); chạm thực tế đủ 5 tab, vào sổ SQLite, chạy so sánh Lab tổng hợp, xem tin tổng hợp/cũ, Cài đặt, quay về Bot và ngắt ghép nối. |
| Phân phối | Gói QA trong Actions lưu 30 ngày và có hàng SHA-256; từng màn Android được chụp thật khi bài kiểm đạt. Không chụp mã ghép nối, không thay UI bằng kết quả giả. |

## Điều kiện đạt

Các job kiểm trên đúng đầu nhánh phải xanh. Không dùng việc build APK, kiểm web trên desktop hay kiểm API làm bằng chứng điện thoại vật lý. Không coi nguồn tổng hợp là giá/tin thật. Cổng không gửi lệnh lên sàn, không đo lợi nhuận, không cài đặt VPS/VPN. Windows phải chạy host khi Android điều khiển. Chưa có iOS.

## Kết quả tại lúc tạo nhánh kiểm

- Trên máy Linux/cloud, wheel được tạo/cài độc lập ngoài repo và chạy kiểm API của gói (worker idle, Auth, Lab 2 chiến lược, News offline, thu hồi phiên).
- Chrome thật từ wheel: 320/390/1280 đều qua (Lab tổng hợp, News mẫu/quá hạn, sổ tổng hợp, cài đặt và thu hồi; không truy cập sàn).
- Windows runner và APK giả lập 5 tab: cần đọc run CI mới của PR này. PR #33 trước đó đã qua Android Start/Pause; kết quả đó không thay cho kiểm 5 tab.
