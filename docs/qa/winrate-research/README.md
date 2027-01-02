# Báo cáo video tổng hợp nghiên cứu tỷ lệ thắng

[MP4 80,7 giây, tiếng Việt có phụ đề](./Vua-Co-Bac-winrate-nghien-cuu.mp4) • [SRT](./winrate-research.vi.srt).

**Tiền ảo — dữ liệu đã xem — KHÔNG phải holdout mới — không giao dịch thật.**
Đây là phát lại kết quả thực của ba CLI nghiên cứu độc lập qua ảnh chụp
terminal theo từng bước, không phải biểu đồ dựng số giả hoặc phiên giao dịch.
Mọi trường hợp entry và exit được hiển thị theo thứ tự định trước; các
ma trận calibration/sensitivity giữ toàn bộ kết quả trong báo cáo nguồn.

## Nguồn bằng chứng (commit cố định)
- [#55 exit report](https://github.com/PhiHungVo00/trading-bot/blob/e08069601a15ce0f2ab9839d0666b76dcf52fbce/docs/WINRATE_EXIT_RESEARCH.md) và [CSV/JSON toàn bộ 16 ca](https://github.com/PhiHungVo00/trading-bot/tree/e08069601a15ce0f2ab9839d0666b76dcf52fbce/docs/research/exit-policy). Head sau sửa duy nhất import Ruff: `d9b02f979caafb2dd3296493495dc71173f5ba76`; dữ liệu kết quả không đổi.
- [#56 entry report](https://github.com/PhiHungVo00/trading-bot/blob/26f68150006c679520d5a87d22f24288bedf0c32/docs/WINRATE_ENTRY_RESEARCH.md), [JSON các trường hợp](https://github.com/PhiHungVo00/trading-bot/blob/26f68150006c679520d5a87d22f24288bedf0c32/docs/research/entry-filter-development-20261228.json).
- [#58 validation](https://github.com/PhiHungVo00/trading-bot/blob/42396c1714af3a3011632f6c9b4ec92758cdb314/docs/WINRATE_VALIDATION.md), [198 diagnostic CSV rows](https://github.com/PhiHungVo00/trading-bot/tree/42396c1714af3a3011632f6c9b4ec92758cdb314/docs/research/winrate).

[report_view.py](./report_view.py) đọc trực tiếp kết quả JSON đã chạy, kiểm
cùng dataset hash giữa ba phần, không đoán, chọn hay tính lại chiến lược.
[captured-stdout.json](./captured-stdout.json) ghi từng lệnh thực đã chạy,
exit code 0, stdout và SHA-256 của cả 5 report. Các khung hình video render
nguyên văn stdout có làm nổi dòng đang được thuyết minh, không sửa số liệu.
Tập local BTC 1h 2.400 thanh và 4h 156 thanh đã được kiểm trước đó, không
tuyên bố là tập holdout mới. Không gửi/tải giá thị trường trong lần này.

Để đọc lại: đặt các JSON của #56 và #55 vào thư mục `sources/` với tên
`entry.json`, `exit-1h.json`, `exit-4h.json`. Hai báo cáo calibration
`calibration-1h.json`, `calibration-4h.json` là output thật của
`python -m tradebot.winrate_validation --dataset <tệp đã lưu>` từ đúng
commit #58. Kiểm SHA-256 trong captured-stdout.json trước phát lại. Không
ship dữ liệu nến gốc hoặc tập kiểm định mới. Lệnh `python report_view.py
--sources sources --scene exit1` hiển thị đúng bảng exit 1h. Các scene
khác: scope, baseline, entry1, entry4, exit4, stress, benchmarks, decision.

## Kết quả cần nhớ
- Mốc BTC 1h 35/115 thắng (30,43%) và +1,14% net. Bộ lọc entry có ca
  32,95%, +2,38%, nhưng 0/4 ứng viên qua màn hình đông đủ mọi cell.
- Target gần giúp 41,74% thắng, lại −2,09% net, PF 0,620. Mẫu tháng 12
  nhỏ, 56% thắng của reversal-5 vẫn −1,75% net. Tăng win rate không đồng
  nghĩa tăng kỳ vọng P&L. Chưa có lựa chọn đủ căn cứ.
- Không chọn chiến lược dựa trên kết quả đã xem, không tự đưa vào runtime
  paper/live, không khẳng định tỷ lệ thắng hay lời liên tục.

Video H.264 1280×720 + AAC 48 kHz, 1.499.632 byte, giọng nam tổng hợp
VI cục bộ via [Piper](https://huggingface.co/vnhellboy/vietnamese-piper-voices),
không nhạc và không gửi nội dung lời dẫn ngoài. FFmpeg decode sạch,
mean −15,9 dB, peak −1,3 dB. SHA-256 MP4 
`8068233ed370e5aff45aeb58b4258864e1fb29151965f9886d9226438052bc55`.
Không thay code/UI/runtime trong QA PR này, không merge chiến lược.
