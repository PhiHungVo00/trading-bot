# Vua Cờ Bạc — bàn giao gói kiểm thử miễn phí

**Đây là gói giao dịch mô phỏng, không nạp tiền, không khóa sàn, không chạy lệnh thật.**
Bản phát hành công khai chưa được tạo. Mã nguồn, bố cục UI hay CI xanh không đồng nghĩa đã cài trên điện thoại thật của chủ dự án.

## Lấy đúng bản

1. Dùng liên kết run **paper-apps** xanh đúng commit trong manifest QA. Chọn **Artifacts → Paper-Lab-Windows-x64** và **Paper-Lab-Android-debug**. GitHub Actions có thể yêu cầu đăng nhập; artifact lưu 30 ngày.
2. Giải nén ZIP ngoài của từng artifact. Đối chiếu SHA-256 của **tệp ZIP Windows hoặc APK bên trong**, với tệp *SHA256SUMS* cùng artifact. Windows PowerShell: `Get-FileHash -Algorithm SHA256 .\Paper-Lab-Windows-x64.zip` (hoặc tên file thực). Không cài nếu SHA-256 khác.
3. Khi chủ dự án duyệt xuất bản, có thể đưa **đúng byte đã kiểm** kèm manifest và SHA256SUMS vào một **GitHub Release nháp**; chỉ công khai khi được duyệt. Public Release assets thuận tiện hơn Actions vì không cần đăng nhập để tải. Không dùng tag stable hoặc tuyên bố bản phát hành khi chưa có xác nhận.

### Windows x64
- Giải nén toàn bộ ZIP Windows bên trong, mở `Vua Cờ Bạc.cmd` (tên tương thích: `Start-Paper-Lab.cmd`). Có runtime Python nhúng x64, không cần mua server, cài Python hay chạy quyền quản trị. Dữ liệu phiên nằm dưới `.paper-lab/practice` trong thư mục người dùng; không xóa/ghi đè phiên có sổ cũ.
- Giữ cửa sổ chạy máy chủ; trình duyệt mở `http://127.0.0.1:8770/`. Mã ghép nối chỉ dùng một lần, không gửi cho người khác. Vào Bot, Cài đặt trước lần bắt đầu, Thị trường/Lab/Tin tức để xem mô phỏng. Dừng/đóng ứng dụng Android không tự đóng host Windows.
- Chỉ dùng launcher **Vua Cờ Bạc - Tin tức.cmd** (tên tương thích `Start-Paper-Lab-with-News.cmd`) nếu anh chủ động muốn đọc RSS công khai. Mặc định launcher thường không kích hoạt tự thu tin. Nguồn có thể lỗi hoặc cũ; không dùng tin làm tín hiệu tự động đặt lệnh. Không đưa host ra Internet công khai.
- Bản Windows là portable x64, không phải MSI/WinUI/native desktop độc lập. Windows ARM/macOS chưa có gói riêng.

### Web hoặc desktop PWA
- Từ máy chạy bot, dùng URL loopback nói trên trong Chrome/Edge. Nếu trình duyệt cung cấp nút cài ứng dụng trên thanh địa chỉ hoặc menu Apps, chọn cài. Gói PWA vẫn cần kết nối host; offline không hiển thị trạng thái giao dịch mới, token/ledger không được cache.
- Khi dùng từ thiết bị khác, chỉ dùng private HTTPS/VPN do chủ máy quản lý, origin đã cấu hình/kiểm đúng. Không mở firewall công khai, không đưa mã lên URL. Quy trình cài có thể khác theo phiên bản trình duyệt; kiểm PWA manifest/khả năng cài không tự động chứng minh cài thành công trên máy thật.

### Android
- Đây là APK debug để QA, không phải bản Play Store/production, min API 26 (Android 8+). Chỉ cài từ artifact đúng checksum. Nếu mở file trực tiếp mà Android yêu cầu cho phép ứng dụng nguồn ngoài, chỉ cho phép trình mở file tin cậy đúng lúc QA rồi tắt lại; không bỏ qua cảnh báo package không khớp. Nếu đã có bản debug ký khác, Android có thể không cho cập nhật; không tự gỡ app/xóa dữ liệu, xác nhận trước khi thay thế.
- Trên cùng PC chạy bot, cài Android platform-tools miễn phí (từ Android SDK), bật USB debugging trên điện thoại thử, xác nhận máy PC tin cậy và nối USB. Nếu chưa cài APK, chạy `adb install <file-apk-da-kiem-sha256>` (không dùng cờ xóa/ghi đè dữ liệu); sau đó chạy `adb reverse tcp:8770 tcp:8770` rồi mở host mặc định trong app. Sau kiểm, có thể tắt USB debugging. Đây là cách kiểm phát triển, không phải giải pháp từ xa mặc định.
- Dùng không dây chỉ với VPN riêng/HTTPS origin đã tự cấu hình an toàn và chứng chỉ tin cậy; không dùng cổng HTTP công khai. **Host Windows cần đang chạy**. Không bắt buộc mua hosting, không hứa 24/7 miễn phí. Đừng đưa mật khẩu/tokens vào repo/video.
- CI dùng Android emulator API35, không thay thế kiểm trên điện thoại vật lý, VPN cá nhân hoặc trải nghiệm pin/mạng/USB thực. iOS làm sau.

Trang chính thức: [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools), [WebView kết nối máy chủ phát triển](https://developer.android.com/develop/ui/views/layout/webapps/access-local-server), [Cài PWA trong Microsoft Edge](https://learn.microsoft.com/en-us/microsoft-edge/progressive-web-apps/ux).

## Cổng xác nhận bản phân phối

`scripts/qa_release_manifest.py` chỉ đọc metadata và artifact, từ chối run sai repo/SHA, workflow thất bại, thiếu một job trong bốn job, checksum khác và package thiếu các tài nguyên đóng gói. Không tạo release, không đổi cấu hình GitHub, không chạy package hoặc bí mật. Cần metadata REST của đúng workflow run và danh sách jobs (object gốc), hai thư mục artifact đã giải nén, **folder output mới**:

```bash
python scripts/qa_release_manifest.py \
  --repository PhiHungVo00/trading-bot \
  --revision <FULL_40_CHAR_TESTED_HEAD_SHA> \
  --run run.json --jobs jobs.json \
  --windows-dir extracted-windows --android-dir extracted-android \
  --out release-candidate
```

Nhãn phiên bản `qa-<12 ký tự commit>` là định danh kiểm thử, không tự tạo tag Git. Manifest JSON ghi SHA, kích thước, URL run, platform, filename gốc và filename QA; file đổi tên phải giữ đúng bytes SHA. SHA256SUMS đi kèm để kiểm bản đã tải. Công cụ kiểm đóng gói/manifest/icon geometry và maskable bằng chuẩn thư viện; **decode thật Sương Mai, cài PWA và chạy APK phải kiểm thêm**. Không coi một file có đuôi APK/ZIP hoặc signature PNG/WebP là bằng chứng chạy thực. `--baseline-no-artwork` chỉ để kiểm gói QA cũ, không dùng tuyên bố Sương Mai.

- [ ] Freeze commit integration, đúng mẫu UI đã duyệt.
- [ ] CI paper-apps đủ 4/4, core và independent product browser xanh đúng commit.
- [ ] APK checksum/chữ ký và giả lập cài chính APK từ job build, host từ wheel: ghép, Start/Pause, Market tải sổ, Lab, News, Settings, quay về Bot, logout.
- [ ] Windows từ ZIP đúng checksum, Python nhúng chạy worker, Chrome đủ tab; cả launcher thường và launcher opt-in hiện diện; mặc định không thu tin.
- [ ] Manifest PWA parser/installability, icon kích thước/brand, Sương Mai decode thật qua web/wheel/Windows và Android; nếu chưa kiểm cài OS/điện thoại thật ghi rõ.
- [ ] Bàn giao manifest và link tải đúng run. Chỉ Release công khai khi được chủ dự án duyệt; không đưa token, mã ghép nối, dữ liệu tài chính thật vào artifact.

## Mốc QA trước thiết kế Sương Mai (không phải final)

[Run #54 8cd9512a](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281299011) 4/4 xanh: Windows portable, web installed wheel và APK giả lập đã mở đủ năm tab, tự thu News chưa cấp quyền, logout hiện form đầy đủ. Hình ảnh thuộc giao diện cũ; **không dùng mốc đó để xác nhận bản Sương Mai mới**.

Bản Sương Mai: bổ sung manifest định danh và link exact run sau khi integration frozen đạt tất cả check. Không tạo một release mẫu để thay bằng chứng.

## Bằng chứng Sương Mai trước khi chạy CI phân phối

- [Luồng sử dụng thật trên trình duyệt ở 320/390/1280 px](qa/distribution-local/local-browser-e2e.txt), [giải mã ảnh và manifest PWA](qa/distribution-local/pwa-installability-local.json), [kiểm cấu trúc ZIP Windows trên cloud Linux](qa/distribution-local/local-package-proof.json). Đây là bằng chứng **cục bộ**, không phải là Windows đã chạy, Android vật lý, hoặc đã cài PWA vào hệ điều hành.
- Khi commit tích hợp cuối đã lên Git, điền chính xác commit và run ID của workflow `paper-apps` vào `docs/qa-release-candidate.json` theo [mẫu chưa kích hoạt](qa-release-candidate.example.json). Workflow độc lập kiểm 4 job trên đúng commit, checksum gói ZIP/APK và cài, mở, thao tác rồi gỡ PWA trên Windows runner dùng một lần. Trigger là thay đổi cấu hình ứng viên hoặc chạy thử thủ công; không tự tạo bản Release. Nếu sai commit, thiếu cấu hình hoặc run không đạt, không công bố gói ứng viên.
