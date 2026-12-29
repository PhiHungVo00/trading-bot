# Ba lượt quan sát không phải ba giao dịch

[Xem clip 65 giây](./Suong-Mai-ba-luot-quan-sat.mp4) · [Phụ đề tiếng Việt](./phu-de.vi.srt)

Ghi trực tiếp đầu vào/đầu ra của phiên terminal rồi dàn lại theo khung dọc. Hai thẻ “Một lần thử trên sàn” và “Đọc tiếp trên GitHub” là **ghi chú bằng chứng**, không phải quay lại web sàn hoặc máy người dùng. Không dùng nhạc; lời thuyết minh giọng nam và phụ đề được ghi trong hình.

| Thời gian | Nội dung | Kiểm chứng |
|---|---|---|
| 00:00 | Chạy trình thu thập khi chưa bật quyền đọc | CLI dừng trước khi tạo sổ hay kết nối. |
| 00:09 | Đối chiếu hai phép thử khác nhau | [Giao dịch ảo *thủ công* qua giao diện khách](https://github.com/PhiHungVo00/trading-bot/pull/87): lỗ ròng 0,01484203 USDT ảo, cuối phiên không còn vị thế/lệnh chờ. [Một lượt đọc công khai](https://github.com/PhiHungVo00/trading-bot/pull/88): HTTP 200 nhưng tuổi mẫu −169 ms; **đã loại**. |
| 00:21 | Phát lại ngoại tuyến lỗi dấu giờ | Bộ thử đưa vào CLI một phản hồi tổng hợp, cấm socket và DNS. Trình đọc trả trạng thái không khả dụng và mã thoát 2. |
| 00:34 | Quan sát ba ô thời gian bằng phản hồi tổng hợp | CLI thật ghi tệp SQLite tạm có đủ dấu giờ sự kiện/nhận cho 3/3 ô. Không có lệnh sàn hoặc giao dịch mô phỏng đóng; tỷ lệ thắng chưa xác định. |
| 00:49 | Chạy bốn tệp kiểm thử liên quan | 38/38 ca qua. Không coi kết quả phần mềm là hiệu suất giao dịch. |
| 00:57 | Mở rộng | [Bộ kiểm báo cáo #92](https://github.com/PhiHungVo00/trading-bot/pull/92) đã qua ba workflow; [sổ tay nháp #84](https://github.com/PhiHungVo00/trading-bot/pull/84) có 51 trang. |

**Tái hiện mà không kết nối sàn.** Yêu cầu Python 3.11+; từ thư mục gốc của bản [#95 tại 67a47561](https://github.com/PhiHungVo00/trading-bot/tree/67a47561da92c603477282f8912727715b484d52), chép [replay.py](./replay.py) vào một thư mục tạm rồi chạy trên POSIX:

```sh
PYTHONPATH=. python /duong/dan/tam/replay.py clock
PYTHONPATH=. python /duong/dan/tam/replay.py journal
python -m unittest discover -s tests -p 'test_toobit*.py'
python -m unittest discover -s tests -p 'test_forward_l1.py'
```

Trong video, lệnh discovery gộp chạy trong checkout thu gọn chứa đúng bốn tệp test này và các module ứng dụng tương ứng, từng blob được đối chiếu với commit #95. Công cụ phát lại chỉ thay dữ liệu truyền vào và đồng hồ kiểm thử, không thay bộ chấm thời gian, trình đọc, cách ghi sổ hay logic CLI. Dữ liệu thử chỉ ở tệp tạm; không xuất giá/trọng lượng sổ lệnh, thông tin máy, tài khoản hoặc phiên đăng nhập. Đây không phải một đợt đo win rate trên thị trường.

**Kiểm bản xuất:** H.264/AAC, 720 × 1280, 65,17 giây; 10 đoạn phụ đề. Âm sau giải mã −17,2 LUFS, đỉnh −2,0 dBTP. Chênh lệch thời điểm 10 đoạn lời giải mã so với nguồn dưới 1 ms. SHA-256 của MP4: `10c0b559ee5bb2f5c3e801f1d50d7208bec1b61e282c415dab6fca149624799e`.
