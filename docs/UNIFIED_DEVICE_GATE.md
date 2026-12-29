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

## Gate riêng nhánh tự cập nhật tin (PR #48)

Run cũ của `38744d4b` đã cài APK nhưng thất bại trước nút Bắt đầu, khi script dùng phím Enter để gửi mã qua Android WebView; run không có ảnh/XML sau lỗi, nên chưa thể khẳng định nguyên nhân là IME hay giao diện. Gate này bấm đúng nút Ghép nối hiển thị và xác nhận chính host xoay mã dùng một lần trước khi đợi nút Bắt đầu. Không in mã cũ/mới; nếu chưa ghép mà lỗi, chỉ lưu cây trợ năng đã bỏ dữ liệu trường nhập, không chụp ô mã đã gõ.

Gate chạy đủ năm tab từ wheel thực, thêm kiểm trong Settings rằng tự cập nhật tin **chưa được chủ máy cấp quyền**, không có nút bật, News vẫn hiện tin mẫu từ tệp cục bộ. Host không khởi tạo kho RSS. Không chạy Launcher có `--collect-news` trong Android offline smoke; chế độ có quyền bật/tạm dừng được kiểm riêng bằng nguồn fixture trong `tests/browser_news_polling.py` và unit/integration suite, không gọi nguồn RSS thật khi chạy gate này.

Giữ nguyên cả hai launcher Windows: mặc định (không thu tin) và launcher riêng chủ máy tự chọn bật thu. Gate này chưa được gộp hoặc phát hành; cần kết quả CI của chính đầu nhánh.

Lần gate `76a6d089` đã ghép thật (nút Ghép nối + host xoay mã), kiểm Start/Pause, 5 tab và trạng thái News chưa cấp quyền. Sau khi chạm Ngắt ghép nối, ứng dụng đã chuyển về trạng thái chưa ghép nhưng giữ vị trí cuộn bên dưới. [Ảnh/XML CI](https://github.com/PhiHungVo00/trading-bot/actions/runs/52278032851/artifacts/18043716623) cho thấy đầu biểu mẫu/mã bị khuất, chỉ còn nút Ghép nối. Test browser mới thất bại đúng lỗi trên wheel cũ; sửa `show()` để scroll về đầu chỉ khi trạng thái ghép nối thực sự thay đổi (bao gồm hết phiên), không can thiệp cuộn mỗi lần đọc trạng thái. Wheel sau sửa qua lại 320/390/1280, cần native runner xác nhận. Không bỏ kiểm logout.

Rà ảnh bằng mắt sau run xanh `dcbf7166`: ảnh Thị trường được chụp lúc còn báo đang đọc sổ, dù các bài kiểm đã qua; chưa phải ảnh biểu đồ sổ đã tải. Gate tăng điều kiện nhìn thấy tên tổng vốn và giá đánh dấu từ sổ đã mở trước khi chụp. Thêm bản quay/chụp riêng sau chạm Ngắt ghép nối, chỉ sau khi đã ghép; màn đích phải thấy tiêu đề và nhãn mã. Không tạo ảnh hậu kiểm từ ảnh trước ghép.
