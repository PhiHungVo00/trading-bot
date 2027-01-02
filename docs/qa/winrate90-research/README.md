# Video kiểm định mục tiêu 90% — Vua Cờ Bạc

[Xem MP4 có giọng Việt và phụ đề](./Vua-Co-Bac-kiem-dinh-90.mp4) • [Phụ đề SRT](./winrate90-research.vi.srt).

**90% là mục tiêu, không phải cam kết.** Dữ liệu trước đây đã xem, nghiên
cứu mô phỏng, không holdout mới, không giao dịch tiền thật. Không chọn
ứng viên hoặc bật bot. Video là phát lại 7 màn output CLI thực từ các
report đã chạy, không phải số liệu/bảng giá giả hay quay giao dịch thật.

## Nguồn chính xác
- [#60 selective confidence](https://github.com/PhiHungVo00/trading-bot/blob/c2da0f9d529bba66caf0e15e6bea95f708f1c58c/docs/research/selective-confidence-development-20261228.json) head c2da0f9: bốn bộ lọc, cả hai tập và hai mức chi phí, 16/16 cell không mở lệnh. Tỷ lệ thắng null; baseline 18/43 trên 1h (có 2 terminal, không phải đạt min100 nonterminal).
- [#61 regime/ensemble report](https://github.com/PhiHungVo00/trading-bot/blob/2902e83e52fea98efeae5d4e9bec1ba2b667cd5b/docs/WINRATE_REGIME_ENSEMBLE.md) head 2902e83; [CSV/JSON](https://github.com/PhiHungVo00/trading-bot/tree/2902e83e52fea98efeae5d4e9bec1ba2b667cd5b/docs/research/regime-ensemble). Tất cả 20 ca thất bại bộ tiêu chí định lượng. 4h hai policy có 1/1 thắng (cùng quan sát), coverage 1,19%, Wilson lower chỉ 26,99%, PF chưa xác định; không chứng minh 100%. 1h regime-switch 533 nonterminal, thắng 34,52% và net −6,391%, stress drawdown halt. Full execution gate thiếu thanh khoản thực đều abstain.
- [#62 strict historical audit](https://github.com/PhiHungVo00/trading-bot/blob/b7dbf58268f60e92a372750c94a718135654c5b0/docs/WINRATE_90_GATE.md) head b7dbf582, [CSV + summary](https://github.com/PhiHungVo00/trading-bot/tree/b7dbf58268f60e92a372750c94a718135654c5b0/docs/research/winrate90): 234/234 prior rows blocked, 232 below90% or undefined, 189 below100 positions, only two reaching apparent target each 1/1 same long-only control cost variants. Các trường hợp không phải thử nghiệm độc lập.

[report_view.py](./report_view.py) đọc actual JSON, không tải thị trường,
không tính lại tín hiệu hay chọn tham số. [captured-stdout.json](./captured-stdout.json)
chứa stdout thật của 7 lệnh có exit code 0 và hash ba input. Script kiểm
hai nghiên cứu dùng cùng dataset hashes và exchange_orders false.
Ảnh chụp terminal được dàn trang, làm nổi đúng dòng đang thuyết minh,
không sửa số hoặc đổi thứ tự dòng. Để chạy lại, đặt JSON của #60 và #61
vào `sources/selective.json` và `sources/regime.json`; dùng CLI audit
đã ghi trong #62 trên năm báo cáo lịch sử để tạo `sources/audit.json`.
Các hash thật:
- audit.json `52412463b7b6533f1ce7515d3478aff41880302305bc440e317f3e4277ed98e9`
- regime.json `d1465707e8357358bad16b704711900eb4f977523bd6cb97cda5bd20a4b72b50`
- selective.json `f1aca967ab3d0e3d9f10dc13b2a34530d122718bb193b88695612197676d40b4`

Ví dụ `python report_view.py --sources sources --scene regime4`. Các scene
còn lại gate, audit, selective1, selective4, regime1, decision. Không
kèm dữ liệu nến/holdout gốc hay khóa/token. Kết quả 0-trade không phải
100% win. Bước tiếp theo phải đăng ký dữ liệu chưa từng xem và kiểm
độc lập, không retune theo tập kiểm.

## QA video
72,2 giây; H.264 1280×720, AAC 48 kHz; 1.443.592 byte.
Giọng nam VI tổng hợp cục bộ [Piper](https://huggingface.co/vnhellboy/vietnamese-piper-voices),
không nhạc và không đưa nội dung lời dẫn ra ngoài; phụ đề cháy trong video.
FFmpeg giải mã sạch, mean −15,9 dB, peak −1,5 dB.
SHA-256 MP4 `d91a0069385eb7b4757431301241a4b3d847ea7232d39b5c84e9e6c965d21bed`.
Chỉ QA docs/video, không chỉnh UI, code runtime hoặc merge chiến lược.
