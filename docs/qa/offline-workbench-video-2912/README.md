# Duyệt giao diện Lab: hai kịch bản ngoại tuyến

[▶ Xem video 76 giây, thuyết minh tiếng Việt](./Suong-Mai-thu-kich-ban-Lab.mp4) · [Phụ đề SRT](./thuyet-minh-vi.srt)

**Bản thử, chưa phát hành**: giao diện trong PR [#85](https://github.com/PhiHungVo00/trading-bot/pull/85), chạy thật trên web local (khung 390×844 và 1280×900), không phải mockup. Mã đóng gói được đối chiếu từng byte giữa wheel và 81 tệp ở commit `ddd7b565b5ff2f3c6d4c4483a6a7280b431e9570`; đầu PR `837cff0b7bb7a36e38787737ed09379aa40e9027` chỉ bổ sung QA/CI, hình minh chứng và kiểm tra Android, không đổi mã giao diện/API đã quay.

| Video | Thao tác thực trên giao diện |
| --- | --- |
| 0:00 | Đã ghép nối Điều khiển thật trên loopback; vào tab Chiến lược (Lab). Không ghi lại mã ghép nối hoặc token. |
| 0:08 | Mở Thử kịch bản, chọn Xếp hàng chờ khớp, Chạy kịch bản. Giả lập cơ sở: 1,5 đơn vị khớp; 1,5 không khớp; chênh lệch đánh dấu −8,985. |
| 0:19 | Phí cao hơn: −9,075. |
| 0:27 | Hàng chờ dài hơn: không khớp đơn vị nào. Không có tỷ lệ thắng. |
| 0:35 | Chọn Đổi qua ba cặp spot, Chạy kịch bản; +2,485511 CASH danh nghĩa, −6,479326288 CASH bất lợi. |
| 0:47 | Mở chi tiết chặng 2 của giả định danh nghĩa, thấy ALPHA còn lại trong trường hợp không khớp và số dư khi chỉ khớp một phần. |
| 0:56 | Kiểm tra 5 tab và hai thẻ kết quả trên browser viewport 1280. Phần phóng to là crop của ảnh quay thật. |
| 1:08 | Tuyên bố trạng thái kiểm thử local: chưa phát hành; chưa chứng minh tỷ lệ thắng 90%. |

## Cách kiểm lại
- Cài wheel được xây từ commit có nêu trên, không tải phụ thuộc mạng. Tạo thư mục dữ liệu mới của bản mô phỏng; đưa dịch vụ Điều khiển lên localhost với cổng trống. Giữ bot và cập nhật tin ở trạng thái chưa chạy.
- Ghép nối theo hướng dẫn trong repo; không đưa token hay mã ghép nối vào log/ảnh. Mở Lab, chọn và chạy mỗi kịch bản một lần.
- Xác nhận hai HTTP POST tới `/api/lab/scenarios/run` trả 200; id lần lượt `maker_queue_v1` và `spot_triangle_v1`. Hai phản hồi thực có `evidence: synthetic`, `actualFills: 0`, `winRate: null`. Các nút đổi giả định không gửi POST thêm.
- Không có yêu cầu browser tới bên ngoài localhost. SQLite không thay đổi byte trong phiên chạy kịch bản. Không lệnh thật, không dữ liệu thị trường thật. 5 tab vẫn còn. Tiêu chí E2E của PR #85 là ngoài phạm vi video ngắn này; clip **không** xác nhận đã phát hành Windows/Android hoặc test trên điện thoại vật lý.

## Kiểm tra video
H.264 720×1440, AAC mono 44,1 kHz, 76,0 giây; đã giải mã toàn bộ và kiểm tra khung từng cảnh. Nguồn hình là màn hình thực của trình duyệt, phát lại các thao tác chọn/bấm/cuộn với thời gian dừng để xem kết quả. Giọng nam tổng hợp bằng Piper cục bộ; không dùng nhạc, không gửi lời dẫn cho dịch vụ ngoài. SHA-256 MP4: `0af397d462137684e4fdef68664f25ff25592874335628682c844214c32d58f9`.
