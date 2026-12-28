# Studio Sương Mai — dashboard và controller

**Bản xem xét giao diện, chưa phát hành.** Mẫu nhân vật A đã được chủ dự án chọn trong PR #49; artwork gốc được giữ nguyên. Toàn bộ UI chưa được chủ dự án duyệt. Không gộp.

## Thiết kế và ảnh thật

| Khung nhìn | Ghép nối, Bot, sổ futures: trước / sau |
|---|---|
| 320 × 844 | [6 ảnh ghép cạnh nhau](compare-320.webp) |
| 390 × 844 | [6 ảnh ghép cạnh nhau](compare-390.webp) |
| 1280 × 900 | [6 ảnh ghép cạnh nhau](compare-1280.webp) |

Ảnh riêng: [Bot 390](after-bot-390.webp), [Bot desktop](after-bot-1280.webp), [biểu đồ 390](after-chart-390.webp), [lịch sử](after-history-390.webp), [rủi ro](after-risk-390.webp), [cài đặt EN nền tối](after-dark-settings-390.webp).

Ảnh lấy từ Chromium thật tại bản gốc #54 `8cd9512a` và bản thiết kế mới, cùng sổ tổng hợp DEMOUSDT: 240 nến, 17 khớp, 8 vị thế đã đóng, dữ liệu lịch sử **cũ**. Giá trị và lãi/lỗ là tiền mô phỏng, không phải lợi nhuận giao dịch thật. Ghép nối bằng mã dùng một lần không được quay/chụp. Chỉ đổi ý định Start/Pause qua host cục bộ không có worker, không nối sàn. Không có ảnh đã sửa nội dung ứng dụng. Tệp tích hợp palette thanh điều hướng của các tab Lab/News và native thuộc PR riêng; ảnh sổ gắn host ở PR này chưa áp dụng phần shell riêng đó.

## Art và tài nguyên

Nguồn: [ảnh master A, bản chọn](https://github.com/PhiHungVo00/trading-bot/blob/b1edb02dff2400932d87df78e9b678aa00e2fd5e/docs/qa/vcb-anime-art-direction/suong-mai-master.png). Chỉ cắt vùng trong suốt và resize bằng Lanczos, xuất WebP có alpha; không sửa nét, pose hay biểu cảm.

- `/art/suong-mai-hero.webp` : 447 × 720, ~98 KB.
- `/art/suong-mai-avatar.webp` : 192 × 192, ~23 KB.
- Màu kem #fffbf7, giấy #fffefc, mận #352d43, tím #7654a6, tím nhạt #f1eaf9, đào #fff4eb. Xanh #246b50 và đỏ #a33b52 chỉ dùng cho diễn giải tài chính; dấu +/− và text không phụ thuộc màu.
- Nếu ảnh không tải được: giữ wordmark, ẩn ảnh trang trí lỗi và vẫn truy cập đầy đủ chức năng. Chỉ hai path tĩnh được allowlist; không cho URL chọn tệp. CSP không đổi.
- Cả hai key theme canonical và legacy được cập nhật để các tab đồng nhất; mặc định sáng.

## Kiểm thử

- Toàn bộ pytest: **718 passed, 441 subtests**. Các test route ảnh mới kiểm MIME, WebP header, bytes, HEAD, Host xấu, đường dẫn không hợp lệ, host vẫn chạy nếu không còn tài nguyên.
- Gate browser gốc #54: 3/3 (320, 390, 1280). Ghép nối, cấu hình, Start/Pause, sổ, Lab, lọc News cũ, VI/EN, dark, thu hồi phiên.
- Capture QA chạy thực 3/3: ghép nối thật, trạng thái sổ thật, 30 nến, vốn, lịch sử/rủi ro, 5 tab, news chưa cấp quyền, đổi VI/EN + dark, logout về đầu form; không tràn ngang, không JS error, source ledger byte-identical. Không gọi mạng ngoài.
- Cần kiểm chính thức trên wheel tích hợp cuối và APK/Windows được đóng lại. Chưa kiểm thiết bị vật lý, không phát hành và không giao dịch thật.

## Video xem trước

[Suong-Mai-xem-truoc.mp4](Suong-Mai-xem-truoc.mp4) — 30,5 giây, 720 × 1280, H.264/AAC, tiếng Việt nam (Piper tramvang chạy offline) và phụ đề. Mở trước/sau, ghép nối ngoài khung quay, Start/Pause thật, sổ futures, đường vốn/lịch sử/rủi ro, đổi sang cửa sổ desktop. Đây là **bản #70 trước tích hợp đầy đủ**, không phải bản native đã phát hành. Không có nhạc, mã ghép nối, token, dữ liệu thật hoặc lệnh sàn. Giải mã toàn bộ video thành công, âm lượng trung bình −17,3 dB, đỉnh −1,1 dB. Chỉ đưa ảnh trước không có bí mật; các thao tác mới là Chromium thật.

## Kiểm lại điều hướng sổ

Test browser futures riêng phát hiện đợi sự kiện hashchange ở lần bấm Trades thứ hai có thể đo rect khi view còn ẩn; không thay test. Sửa xử lý click thường để đồng bộ đúng view ngay, giữ history và các thao tác click có modifier. Chạy lại nguyên bản browser test hai lần: **2/2 xanh, mỗi lần 320/390/1280 × VI/EN, stale/cash, chart, refresh, theme**. Kiểm thao tác Back/Forward và deep link ở cả spot lẫn futures: 2/2 đạt.

## Hồi quy font hệ thống 320px

[CI #67](https://github.com/PhiHungVo00/trading-bot/actions/runs/52292606757) báo 334px khi mở các màn controller ở viewport 320. Trên Chromium thật, ép fallback DejaVu Sans tái hiện **đúng 334px VI, 327px EN**, nút ngôn ngữ đi ra mép. OpenAI Sans/Liberation Sans/Noto Sans cục bộ không tái hiện; nguyên nhân là tổng độ rộng nội dung không co của wordmark, nhãn dài và hai nút 44px.

Sửa chỉ ở <=350px: nhãn thị giác “Mô phỏng”/“Paper”, văn bản đầy đủ vẫn trong cây trợ năng; hai nút 44×44 không bị co, wordmark giữ nguyên. Sau sửa 320px VI/EN đăng nhập, Bot và Settings đều scrollWidth=320. Nút ngôn ngữ ở 316,72px (VI) hoặc 313px (EN), chiều cao/rộng 44px. [Ảnh trước/sau DejaVu Sans](fallback-font-320-before-after.webp). Thêm ca WebDriver ép DejaVu Sans tại 320px ở cả ba màn, đủ VI/EN, giữ nguyên các kiểm tra trước. Không chỉnh logic/auth/worker, không dùng tiền thật.
