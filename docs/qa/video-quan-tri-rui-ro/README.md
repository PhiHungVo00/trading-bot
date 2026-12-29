# Sương Mai - Kiểm quản trị rủi ro (video 75,5 giây)

[Xem video](./Suong-Mai-kiem-quan-tri-rui-ro.mp4) · [Phụ đề tiếng Việt](./phu-de.vi.srt).

Video dùng đầu vào/đầu ra terminal thật của hai CLI trên hai checkout rút gọn độc lập, đối chiếu từng blob với commit gốc. Wrapper chỉ chạy đúng module CLI qua runpy, trích dòng tóm tắt từ JSON thật, làm phản chứng trên bản sao fixture trong tệp tạm, và chặn kết nối socket/DNS qua audit hook. Không hề gọi sàn, không lệnh thật, không có thông tin nhận dạng hoặc sổ lệnh thô. Hai thẻ đầu tiên là **ghi chú từ bằng chứng đã ghi nhận**, không phải quay trực tiếp lại sàn.

| Mốc | Nội dung | Nguồn kiểm chứng |
| --- | --- | --- |
| 00:00 | Binance Spot BTCUSDT đọc lần đầu hết thời gian chờ, không có mẫu. Kraken XBT/USD nhận một nến 1 phút thật để làm nóng, mốc 15:33 ICT; lần kế tiếp hết thời gian chờ và dừng, không gửi lệnh hoặc có giao dịch ảo. | [#97](https://github.com/PhiHungVo00/trading-bot/pull/97), [#98](https://github.com/PhiHungVo00/trading-bot/pull/98) |
| 00:14 | Quản trị rủi ro thích nghi đối chiếu trần 2× cố định, phí x1/x2. Cả bốn ca tổng hợp có 2/5 thắng, 4 lượt đứng ngoài. Cấu hình trần thử 1–10×; biến động tăng làm quy mô giảm. | [#99 f215cc89](https://github.com/PhiHungVo00/trading-bot/tree/f215cc8926aa3bcff2ea4856174aa6bfd651a3b0) |
| 00:28 | Phản chứng tổng hợp: khi tín hiệu mạnh sai, cả hai cách lỗ. Adaptive lỗ hơn. Đây không phải một mẫu thị trường mới. | [#99 test phản chứng](https://github.com/PhiHungVo00/trading-bot/blob/f215cc8926aa3bcff2ea4856174aa6bfd651a3b0/tests/test_adaptive_risk_study.py) |
| 00:41 | Sổ futures tổng hợp, lot, phí, trượt, funding, mark khác giá khớp. Tham chiếu 10 triệu VNĐ theo tỷ suất, không quy đổi tỷ giá. Cả ba ca kiểm 2× đều lỗ, trường hợp mark stress có một lần thanh lý. Không đưa số liệu thành khuyến nghị leverage. | [#100 a645a7d9](https://github.com/PhiHungVo00/trading-bot/tree/a645a7d94207220c327e4ac832951b0080eb7337) |
| 00:59 | 29/29 bài kiểm bộ nghiên cứu #99 đạt. | Mã kiểm của #99 |
| 01:06 | 6/6 bài kiểm bổ sung bộ sổ #100 đạt. | Mã kiểm của #100 |

**Cách tái hiện ngoại tuyến.** Không chạy trực tiếp trên sàn. Chép [offline_report.py](./offline_report.py) ra ngoài checkout. Từ thư mục gốc của #99 f215cc89 chạy:

```sh
PYTHONPATH=. python /path/to/offline_report.py risk
PYTHONPATH=. python /path/to/offline_report.py counterexample
python -m pytest -q -p no:cacheprovider tests/test_adaptive_risk_study.py
```

Từ thư mục gốc của #100 a645a7d9:

```sh
PYTHONPATH=. python /path/to/offline_report.py futures
python -m unittest discover -s tests -p test_futures_fixture.py
```

Trong clip sử dụng checkout thu gọn chỉ có đúng các ca kiểm nói trên, do đó lệnh discover/pytest không nhận thêm test ngoài phạm vi. Đây không phải kết quả toàn repo CI, cũng không thể dự báo tỷ lệ thắng/lãi lỗ trên thị trường. Số liệu trên đều giữ trạng thái bản nháp.

**Kiểm file MP4**: 720×1280 H.264/AAC 75,5 giây; 11 dòng lời theo cảnh. Âm giải mã −17,0 LUFS, đỉnh −2,0 dBTP; từng lời khớp nguồn (độ trễ <1 ms). Đã kiểm sáu khung kết quả và việc không tràn nội dung. SHA-256: `b25ac8fa20e2a351a654b3a195bd5fc9387631b2200866ddfe5b6b352c5bd7f3`.
