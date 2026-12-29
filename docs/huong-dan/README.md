# Vua Cờ Bạc · Sổ tay sử dụng và vận hành mô phỏng

**Phiên bản tài liệu 1.8.2, ngày 28/12/2026: 43 mục.** Tài liệu cho bản mô phỏng; chưa có bản phát hành hoặc xác nhận trên điện thoại thật.

- [Tải Word](So-tay-Trading-Bot.docx) · [PDF có hình](So-tay-Trading-Bot.pdf) · [Đọc trực tiếp](SO_TAY.md)
- **[Bảng bàn giao toàn bộ PR, tình trạng và bước tiếp](BAN_GIAO.md)**.
- **[Video hướng dẫn chính (đủ 5 tab)](https://github.com/PhiHungVo00/trading-bot/blob/cec949712cda104c619e1e4c29d549e5b4523be1/docs/qa/suong-mai-integrated-video/Suong-Mai-tich-hop-5-tab.mp4)** · [Video đối chiếu bản giao diện ban đầu #70](https://github.com/PhiHungVo00/trading-bot/blob/ed60fbacc1f177081274d6f4a3aa24ac8fdc3626/docs/qa/suong-mai-dashboard-control/Suong-Mai-xem-truoc.mp4) · [Video kiểm định 90% đợt 2 #63](https://github.com/PhiHungVo00/trading-bot/pull/63).

| Nội dung | Mục |
|---|---|
| Chạy miễn phí, nguyên lý, đọc kết quả, xử lý sự cố | 1–7 |
| Ví chung, cấu hình, worker, giao diện trước | 8–11 |
| Cài Windows/Android, ghép nối, điều khiển, mẫu offline | 12–15 |
| Cấu trúc thị trường, chiến lược, đòn bẩy, kiểm định | 16–20 |
| Strategy Lab và probe Binance Demo chỉ đọc | 21–23 |
| A Sương Mai đã chọn, ảnh sổ/màn nhỏ #70 preview | 24–26 |
| Nguồn RSS, trạng thái lỗi, bối cảnh, app 5 tab | 27–31 |
| Điểm ra/vào, win rate, chi phí và chuẩn bị dữ liệu độc lập | 32–34 |
| Gate native #54 bản trước | 35 |
| Độ tin cậy, regime/ensemble, tiêu chí 90% và audit 234 dòng | 36–37 |
| Sương Mai trước/sau, catalog và gate tích hợp/ảnh checkpoint | 38–41 |
| Hướng dẫn thao tác theo video và kiểm tra màn 320 px | 42 |
| Bảng bàn giao | 43 |

## Mốc kiểm chứng

- [Video thao tác đủ năm tab, 94,6 giây](https://github.com/PhiHungVo00/trading-bot/blob/cec949712cda104c619e1e4c29d549e5b4523be1/docs/qa/suong-mai-integrated-video/Suong-Mai-tich-hop-5-tab.mp4): ghép nối, bot và sổ, Lab, tám báo cáo, lỗi nguồn tin và thu hồi phiên. Đây là quay thử trình duyệt; không có giao dịch thật.
- [Ảnh 320 px trước/sau](https://github.com/PhiHungVo00/trading-bot/blob/e341d4dc35ff24ba35b89d00ed6054277d6b6cb6/docs/qa/suong-mai-dashboard-control/fallback-font-320-before-after.webp) ghi lại lỗi tràn và cách rút gọn nhãn mà không thu nhỏ nút. **Bản cục bộ 2c9db355**: 739 kiểm thử + 441 ca con; độc lập 56/56, ba độ rộng 3/3, so sánh main cũ 1/1. [QA dữ liệu nghiên cứu](https://github.com/PhiHungVo00/trading-bot/blob/7264023fb3f7c7baf89209726eeca0bae7b5fb90/docs/qa/SUONG_MAI_LAB_NEWS_REVIEW.md) đối chiếu 16 tệp nguồn của 8 báo cáo.
- **CI tích hợp:** Bản 78078c17 đạt cả 4 workflow: kiểm lõi, bảo mật, trình duyệt và paper-apps. Trình duyệt CI có 53 ca và 1 ca đối chiếu main. Kết quả này thay mốc đỏ c518010f, không phải bản phát hành.
- **Bản cài:** paper-apps đạt 4/4: web, Windows, build Android và cài APK trên giả lập Android 35. Kiểm PWA riêng #71 đạt: Chrome 159 cài và mở cửa sổ độc lập, ghép nối, chạy/tạm dừng, đăng xuất và gỡ ứng dụng; ảnh Sương Mai đọc đúng. News mặc định tắt. Chưa kiểm máy vật lý của bạn. [Bằng chứng phân phối](https://github.com/PhiHungVo00/trading-bot/tree/254c2d33916f1a3e019db27f46ac9a0948c81cfd/docs/qa/distribution-local). Bản cài/CI của #54 có giao diện cũ, không đại diện cho bản này.
- **Nghiên cứu:** 234/234 trường hợp bị chặn theo chuẩn thử tiến tới; không có ứng viên đạt 90%. Phiên tiền mặt không phát sinh giao dịch thì win rate là “—”, không phải 100%. Chưa có giao dịch thật hoặc chứng nhận máy vật lý.


- **Biên bản CI đúng bản:** [lõi](https://github.com/PhiHungVo00/trading-bot/actions/runs/52328677792) · [bảo mật](https://github.com/PhiHungVo00/trading-bot/actions/runs/52328677760) · [trình duyệt](https://github.com/PhiHungVo00/trading-bot/actions/runs/52328677559) · [kiểm độc lập PWA](https://github.com/PhiHungVo00/trading-bot/actions/runs/52331880309).

- **Tải bản kiểm thử của PR #67 (78078c17):** [Windows x64](https://github.com/PhiHungVo00/trading-bot/actions/runs/52328677821/artifacts/18064326181) · [Android debug](https://github.com/PhiHungVo00/trading-bot/actions/runs/52328677821/artifacts/18065025480) · [workflow xây dựng gói, checksum trong artifact](https://github.com/PhiHungVo00/trading-bot/actions/runs/52328677821). Hướng dẫn ở mục 12.

- **Gói QA đã đối chiếu:** [Windows portable + Android + SHA-256/manifest](https://github.com/PhiHungVo00/trading-bot/actions/runs/52331880309/artifacts/18064472799) · [ảnh và kết quả PWA cài/mở/gỡ](https://github.com/PhiHungVo00/trading-bot/actions/runs/52331880309/artifacts/18063334348). Bản QA chưa phát hành.

  Hai mã SHA-256 của tệp con (không phải ZIP artifact ngoài):
  - `Vua-Co-Bac-Windows-x64-qa-78078c1728bd.zip` (13.062.912 byte): `83b0b48b17dcc70e6ec243d9bc9a0c4910fa3eba981850ac274394152a5f8bb4`
  - `Vua-Co-Bac-Android-debug-qa-78078c1728bd.apk` (291.670 byte): `640e5bf231c20fbaa92d87b4bed3e732956f8751f9d5a463f04e303c84d13a47`
