# Paper Lab — Rà nguyên lý và rủi ro (28/12/2026)

**[Tải clip MP4 có thuyết minh và phụ đề VI](Paper-Lab-risk-walkthrough.mp4?raw=1)**  
01:31, 1280×720 H.264, AAC mono 48 kHz. Đây là phát lại có nhịp đọc của **kết quả lệnh thực**, không phải clip khớp lệnh trên tài khoản sàn. Mọi lệnh kiểm thử được chạy với dữ liệu cục bộ; không kết nối sàn, không có API key và không gửi lệnh thật. Giọng nam tiếng Việt tổng hợp bằng Piper trên máy cục bộ; [nguồn mô hình giọng](https://huggingface.co/vnhellboy/vietnamese-piper-voices). Không dùng nhạc hoặc gửi văn bản lời dẫn cho dịch vụ TTS bên ngoài.  
SHA-256 video: `b60e9fc43775228dcb6fcf85a71b8af979a0e5cb5677310583ccd86977e8bc67`

- [Phụ đề SRT](risk-study-vi.srt)
- [Bản ghi các câu lệnh và stdout](evidence.json)
- [Script đọc kết quả đã ghi, không tính dữ liệu giả](read_result.py)

## Phạm vi và bản mã dùng khi quay

- [#21](https://github.com/PhiHungVo00/trading-bot/pull/21) — ví chung đa thị trường. Dùng nội dung cây mã của commit `37a3d4bfe647eef43b3d254cd77361bdd6745582`; đã gộp tại lúc quay.
- [#27](https://github.com/PhiHungVo00/trading-bot/pull/27) — bản mẫu ngoại tuyến. Dùng nội dung cây của commit `707dea878a16a81c238f7ec124135f854b766ecb`; còn mở khi quay.
- [#31](https://github.com/PhiHungVo00/trading-bot/pull/31) — ma trận độ nhạy BTC; đọc **CSV/JSON đã được tạo trước đó**, không chạy lại nghiên cứu trong clip. Còn mở khi quay.

Trạng thái trên ghi nhận lúc quay khoảng 16:18 giờ Việt Nam; xem trang PR để biết trạng thái hiện tại. Hai phần đầu là dữ liệu **tổng hợp**, dùng thử thao tác và kiểm sổ. Phần cuối dùng dữ liệu BTC lịch sử đã thu từ API công khai như ghi trong #31. Hai giai đoạn lịch sử chồng lấn, không phải kiểm định ngoài mẫu độc lập. Mô hình thanh lý đơn giản không thay thế cơ chế sàn. Không suy ra tỷ lệ thắng tương lai, không có bảo đảm lợi nhuận.

## Tái hiện từ bản mã có các tính năng tương ứng

Lệnh mẫu dưới đây chạy từ thư mục gốc repo. Chọn thư mục output **chưa tồn tại**. Nếu một PR chưa gộp, dùng nhánh đúng tương ứng thay vì giả định `main` đã có nó.

```sh
python -m tradebot.guided_sample --out run/qa-demo
python docs/qa/risk-study/read_result.py sample run/qa-demo/report.json

python -m tradebot.portfolio examples/portfolio_risk.json > portfolio-report.json
python docs/qa/risk-study/read_result.py portfolio portfolio-report.json

python docs/qa/risk-study/read_result.py summary docs/research/stability/btc-100d-1h-summary.json
python docs/qa/risk-study/read_result.py table docs/research/stability/btc-100d-1h-cases.csv
python docs/qa/risk-study/read_result.py summary docs/research/stability/btc-dec-4h-summary.json
python docs/qa/risk-study/read_result.py table docs/research/stability/btc-dec-4h-cases.csv
```

Lệnh có chuyển hướng stdout phải sử dụng một tệp kết quả mới để không ghi đè báo cáo khác. Video dùng một workspace kiểm thử dùng riêng. Các dòng "From … to …" trong clip là timestamp **mở nến** đầu và cuối; không phải dấu thời gian giao dịch thật.

## Tệp kết quả lịch sử được đối chiếu

| Tệp | SHA-256 |
|---|---|
| btc-100d-1h-cases.csv | `a494c618eaf84226d76f9f5183e8374b2e62335ef4cf4599955c06bc00dee989` |
| btc-100d-1h-summary.json | `e3f88905b613803735a54efcd1e21aec26c57635dbb39d5a6977161e735b4212` |
| btc-dec-4h-cases.csv | `3ab651db85831ade9fce3575755d5e878aa3aafb58ddff739c79da7d5e7a3770` |
| btc-dec-4h-summary.json | `e6e28142dd6c3f83488fa5999e1c1ca53790225c1b40b65dddd813dac7` |

Clip đọc cả các ca âm. Trong bảng cố định SMA 8/24, chi phí cơ sở, 100 ngày BTC khung 1 giờ cho lợi nhuận 1×/2×/3×/5×/10× lần lượt +1,14%, +2,17%, −8,39%, −7,72%, −4,76%. Tháng 12 khung 4 giờ lần lượt −1,40%, −2,78%, −4,17%, −10,78%, −10,00%. Ở tháng 12, 90/90 ca âm và 18 ca có thanh lý mô phỏng; gồm cả 9 ca 10× chi phí cơ sở và 9 ca 10× stress phí. Không chọn chiến lược từ bảng này.

Kiểm video bằng giải mã toàn bộ FFmpeg; không lỗi audio/video. Âm thanh trung bình −15,9 dBFS, đỉnh −1,2 dBFS; hình đã kiểm crop và phụ đề với frame giải mã. Script đọc là tiện ích minh họa trong docs, không thay đổi engine, không tạo mã thực hiện giao dịch.
