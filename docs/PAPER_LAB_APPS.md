# Vua Cờ Bạc: Windows, Android và web

**Miễn phí, chỉ mô phỏng.** Windows chạy bot; ứng dụng Android và trình duyệt chỉ điều khiển phiên trên máy đó. Không nạp tiền; không có chức năng đặt lệnh trên sàn. Mỗi thị trường của **supervisor** có sổ tiền ảo riêng, không phải ví tổng. Pin/băng thông Windows và dữ liệu Internet của bạn vẫn cần thiết. Không có máy chủ công cộng hay dịch vụ chạy hộ 24/7.

## Windows x64: bắt đầu trong 3 bước

Biểu tượng cài đặt Windows/PWA và biểu tượng, màn hình khởi động Android dùng cùng chân dung cắt từ [bản gốc Sương Mai](https://github.com/PhiHungVo00/trading-bot/blob/b1edb02dff2400932d87df78e9b678aa00e2fd5e/docs/qa/vcb-anime-art-direction/suong-mai-master.png).

1. Mở tab **Actions → paper-apps** của repo, chọn run xanh đúng nhánh và tải artifact **Paper-Lab-Windows-x64** (GitHub có thể yêu cầu đăng nhập khi tải artifact). Giải nén hết cả gói ngoài và tệp ZIP bên trong.
2. Mở **Vua Cờ Bạc.cmd** (hoặc **Start-Paper-Lab.cmd**). Không cần cài Python, không cấp quyền quản trị. Giữ cửa sổ đang mở. Trình duyệt sẽ mở trạm điều khiển tại `http://127.0.0.1:8770/`. Nếu không tự mở, dán địa chỉ đó vào Edge/Chrome.
3. Nhập **mã ghép nối** in trong cửa sổ vừa mở. Trước lần bắt đầu đầu tiên, mở tab **Cài đặt**, mục **Cài đặt mô phỏng** để chọn thị trường, chiến lược, khung nến, phân bổ và giới hạn sụt giảm. Bắt đầu quan sát khi đã sẵn sàng. Mặc định là **giữ tiền mặt**; sẽ không tự mua/bán ảo chỉ để làm biểu đồ đẹp.

**Cửa sổ app riêng:** trên Edge/Chrome, dùng biểu tượng cài ứng dụng hoặc mục Apps/Cài đặt trong menu. PWA mở ở cửa sổ riêng nhưng vẫn cần tiến trình trên máy chủ. Bạn cũng có thể dùng trình duyệt thông thường. Dữ liệu mặc định trong `~/.paper-lab/practice`, được giữ khi đóng cửa sổ. Không gỡ ứng dụng bằng cách xóa thư mục sổ. Khi khởi động lại, trạng thái yêu cầu trước đó được giữ; bấm **Tạm dừng** trước khi thoát nếu không muốn nhận dữ liệu khi mở lại.

## Android: APK kiểm thử, chưa phát hành trên Play Store

- Tải đúng artifact **Paper-Lab-Android-debug** của cùng run. So SHA-256 với `SHA256SUMS` từ run tin cậy. Cài `Paper-Lab-debug.apk` lên Android 8+ nếu bạn tin cậy nguồn. Đây là APK kiểm thử ký bằng khóa tạm; giữa hai build có thể phải gỡ bản cũ trước khi cài. Không phải chữ ký phát hành ổn định, chưa phát hành Play Store.
- **USB, không mở cổng LAN:** trên Windows cài [Android SDK Platform Tools](https://developer.android.com/tools/releases/platform-tools), bật USB debugging, nối máy Android và xác nhận đúng máy. Chạy `adb reverse tcp:8770 tcp:8770` trên Windows. Trong app bấm **Mở trạm điều khiển** với địa chỉ có sẵn, nhập mã đang hiện trên Windows. Tắt cầu nối sau khi dùng: `adb reverse --remove tcp:8770`. Có thể dùng Chrome trên điện thoại với cùng địa chỉ khi đã nối.
- **Không dây bằng mạng riêng đã có:** nếu bạn có VPN riêng và TLS proxy trên máy chủ, cấu hình proxy **chỉ nghe trong VPN**, có chứng chỉ được Android tin cậy, chuyển đến `127.0.0.1:8770` và giữ `Host` gốc. Chạy máy chủ bằng `python -m tradebot.paper_control --root ./paper-data --worker --private-https-origin https://ten-may-trong-vpn.example` (thay bằng tên thật). Nhập chính origin HTTPS ấy vào app và kiểm tên máy trước khi ghép nối. Trên bản Windows portable chạy bằng `runtime\python.exe` từ thư mục gói để dùng cùng tùy chọn. Không dùng IP LAN HTTP, không mở port router hoặc public tunnel, không bỏ xác minh chứng chỉ. Dự án không tự cài VPN/proxy hoặc cung cấp hosting; cần kiểm riêng theo thiết bị và mạng của bạn.

## Dùng web từ bản mã nguồn

Tại thư mục repo, cần Python 3.11+. Chạy:

```console
python -m tradebot.paper_control --root ./paper-data --worker --open
```

Trạm điều khiển tự khởi tạo **phiên tạm dừng** nếu thư mục chưa có sổ; thêm `--worker` để chạy worker trong cùng tiến trình. Nếu có worker riêng đừng thêm `--worker`. Không nhập đường dẫn hệ thống từ giao diện web. Sau lần Bắt đầu đầu tiên, cấu hình bị khóa để tránh thay đổi ngược lịch sử. Muốn chiến lược/cấu hình khác, chạy với **thư mục --root mới**; không xóa sổ trước. Có thể xem cùng phiên từ nhiều máy: mỗi máy nhập mã ghép nối riêng đang hiện trên console. Mã dùng một lần, phiên hết hạn sau 8 giờ; đóng tab có thể cần ghép nối lại.

- **Đã yêu cầu chạy** chỉ là yêu cầu. Kiểm **Tiến trình trên máy**, thời gian tín hiệu và trạng thái từng thị trường. `idle` là chờ; `polling` là quan sát; `stale` là dữ liệu/nhịp tim cũ, **không khẳng định đang chạy**.
- **Tạm dừng** chặn cập nhật sổ mới; **không đóng** vị thế mô phỏng. Khi nhà cung cấp chưa trả dữ liệu sẽ chưa có biểu đồ thực của phiên đó. Khi sổ có dữ liệu, bấm **Mở sổ** ở thị trường tương ứng. Không coi 0 giao dịch là 100% thắng.
- **Ngắt ghép nối** chỉ đăng xuất trình duyệt; không dừng bot. Tắt máy chủ để đóng dịch vụ. Đóng app Android **không** tự đóng vị thế hay tiến trình Windows.
- Bản đầu tập trung Windows x64, Android và web; **chưa có iOS, bản macOS hoặc Windows ARM riêng**.
- [Hướng dẫn chính thức: Android WebView với ADB reverse](https://developer.android.com/develop/ui/views/layout/webapps/access-local-server) · [Cài PWA trên Edge](https://learn.microsoft.com/en-us/microsoft-edge/progressive-web-apps/ux).

## Chẩn đoán trên máy chạy Vua Cờ Bạc

- **Windows portable:** giải nén toàn bộ gói, rồi mở **Paper-Lab-Diagnostics.cmd**. Trong Command Prompt, dùng `Paper-Lab-Diagnostics.cmd --json` để nhận kết quả dạng JSON.
- **Python đã cài gói:** chạy `tradebot doctor`. Nếu lệnh chưa có trong PATH, dùng `python -m tradebot.diagnostics` trong môi trường Python đã cài gói. Thêm `--json` nếu cần gửi kết quả.
- Nếu máy chủ dùng tùy chọn riêng, truyền cùng `--root`, `--port`, `--news-file` và `--news-stale-after` vào lệnh chẩn đoán. Ví dụ `tradebot doctor --root "./paper-data" --port 8770`.

Kết quả chỉ gồm phiên bản, trạng thái cổng nội bộ, kiểm tra nhanh tệp điều khiển SQLite, tệp PWA và trạng thái bản tin đã lưu. SQLite báo rõ khi tệp chưa có, bị khóa, hỏng hoặc dùng WAL. Nếu báo `locked`, đợi hoạt động hiện tại kết thúc rồi chạy lại. Nếu báo `corrupt`, giữ tệp hiện có để đối chiếu với bản sao lưu. Kết quả có thể chia sẻ dưới dạng văn bản mà không kèm mã ghép nối, đường dẫn cá nhân, dữ liệu sổ hoặc tiêu đề tin. Lệnh không tải dữ liệu lên hoặc kiểm tra Internet. Kiểm tra mục **Cài đặt ứng dụng** trong Edge/Chrome để xác nhận trình duyệt của bạn hỗ trợ cài PWA.

## Kiểm chứng gói

APK dùng SDK 35, JDK và các công cụ chính thức của Android; không thư viện native ngoài. `ANDROID_HOME=... bash apps/android/build-debug.sh` tạo APK và SHA-256, kiểm chữ ký với apksigner. Windows x64 đóng gói [CPython 3.14.11 bản nhúng chính thức](https://www.python.org/downloads/release/python-31411/) (giữ nguyên LICENSE), kiểm SHA-256 trước khi thêm mã dự án. Workflow chạy trên Windows thật để kiểm server di động, ghép nối, đọc trạng thái và ngắt phiên; lập trình viên có thể chạy `python apps/windows/smoke.py` từ môi trường đã cài gói. CI không thay thế việc kiểm USB, VPN hay trải nghiệm cảm ứng trên điện thoại thật.

## Màn hình đã kiểm

[Ghép nối · 390 px](screenshots/paper-control/pair-390.webp) · [Điều khiển · 320 px](screenshots/paper-control/control-320.webp) · [390 px](screenshots/paper-control/control-390.webp) · [1280 px](screenshots/paper-control/control-1280.webp). Ảnh từ trình duyệt; sổ có dữ liệu là bản sao kiểm thử, không phải lệnh thật hay bằng chứng hoạt động hiện tại.


## Giao diện hiện hành

- **Bot**: một nút bắt đầu hoặc tạm dừng, trạng thái máy đang chạy thật, và vốn của **một sổ** kèm mã thị trường. Đường vốn lấy từ SQLite sau nến đã đóng, không phải báo giá trực tuyến. Dữ liệu tổng hợp và dữ liệu cũ được ghi rõ; chưa có sổ thì hiện trạng thái trống, không vẽ số liệu giả.
- **Thị trường**: tất cả sổ riêng và đường vào chi tiết. **Cài đặt**: các tham số thường dùng trước; phân bổ, đòn bẩy và sụt giảm ở phần nâng cao. Trên điện thoại các tab ở đáy; trên Windows/web rộng có thanh bên. Có giao diện sáng/tối và VI/EN.
- [Thị trường 390 px](screenshots/paper-control/watch-390.webp) · [Cài đặt Windows/web rộng](screenshots/paper-control/settings-1280.webp). Ảnh sử dụng **DEMOUSDT tổng hợp** từ ví dụ chạy cục bộ: không đại diện tài khoản thật, lợi nhuận có thể âm ở phiên khác.
- Trợ lý vương miện là hình vẽ riêng của dự án; các nhãn gói **Paper-Lab** và đường dẫn CLI **tradebot** được giữ để không làm gãy cách cài cũ.
- Tham khảo cách tách theo dõi thị trường khỏi điều khiển từ [FreqUI](https://www.freqtrade.io/en/latest/freq-ui/) và cách nhóm sổ/trạng thái của [TradingView Account Manager](https://www.tradingview.com/support/solutions/43000786138-what-is-the-account-manager/). Không dùng mã, logo, tài sản hoặc chức năng đặt lệnh của hai nền tảng.

### Tự cập nhật tin tức (tùy chọn riêng)
Bản Windows có `Vua Cờ Bạc - Tin tức.cmd` (hoặc `Start-Paper-Lab-with-News.cmd`) nếu chủ máy muốn đọc ba nguồn
RSS chính thức. Launcher thường không bật news. Cùng máy chủ, người dùng đã
ghép nối vào Cài đặt để xem, tạm dừng hoặc tiếp tục. Android là trình xem của
máy chủ, không tự thu thập ở điện thoại. Xem [cơ chế consent và giới hạn](PAIRED_NEWS_AUTO.md).
