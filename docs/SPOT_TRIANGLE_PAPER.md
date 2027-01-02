# Ba chặng spot: kiểm tra khả thi trên sổ lệnh giả lập

Phạm vi: một sàn, ba cặp spot, sổ lệnh đã đóng dấu thời gian, không tài khoản hay kết nối sàn. Khác thí nghiệm hai chân (pairs/basis) và phép đo từng sổ riêng: cùng một khoản vốn phải đi hết ba chặng theo đúng chiều mua/bán. Giá giữa sổ và lợi nhuận lý thuyết không chứng minh có thể khớp. Đây không phải tín hiệu giao dịch, cũng không đo tỷ lệ thắng.

## Tiêu chí nghiệm thu

- Không nhìn báo giá tương lai; tách thời điểm sàn ghi nhận, máy nhận, thời điểm quyết định và độ trễ dự kiến ở từng chặng.
- Bán vào bid, mua tại ask; phí trừ trên tài sản nhận. Làm tròn theo bước giá/khối lượng, kiểm giá trị tối thiểu và phần độ sâu được phép dùng. Không tự giảm vốn để làm kết quả đẹp hơn.
- Không quy đổi số dư lẻ ở hai tài sản trung gian thành lợi nhuận. Báo rủi ro dừng hoặc khớp một phần giữa chừng. Kiểm lại với giá và phí bất lợi.
- Chỉ dùng dữ liệu giả lập, không đọc giá thực, không gửi lệnh. Cấu trúc bước giá, bước khối lượng và giá trị tối thiểu tham khảo [Binance Spot filters](https://developers.binance.com/en/docs/products/spot/filters); ví dụ không sao chép cấu hình thực của sàn.

## Chạy và đọc kết quả

Từ thư mục repo, chạy `python -m tradebot.spot_triangle_paper examples/spot_triangle_synthetic.json`. Không cần khóa API, gói ngoài hay kết nối mạng. Chỉ nhận một bộ dữ liệu giả lập nhỏ và một vòng quy đổi đã chọn. Có thể đổi chiều trong trường `route`. Không gắn vào dashboard, engine, thanh toán hoặc công tắc tự động.

Ví dụ ba tài sản hư cấu CASH → ALPHA → BETA → CASH: khởi đầu 1.000 CASH. Với 10 điểm cơ bản phí mỗi chặng và bảng giá ban đầu, phần tiền quay về tăng **2,485511 CASH**. Nếu giá bất lợi 10 điểm cơ bản và phí tăng 5 điểm cơ bản mỗi chặng, kết quả đổi thành **−6,479326288 CASH**. Vì kịch bản bất lợi lỗ, kết luận là `not_feasible_or_not_positive`. Hai số này **không phải lãi/lỗ đã thực hiện**: không có lệnh nào khớp, không có chuỗi giao dịch lịch sử, và không có tỷ lệ thắng.

- Mọi số tiền/số lượng/giá nhập dưới dạng chuỗi thập phân. `bid_size` và `ask_size` là **khối lượng tài sản cơ sở**. `participation` là phần độ sâu niêm yết được phép giả định còn dùng được (ví dụ 0,5). Thiếu khối lượng ở bất kỳ chặng nào thì từ chối, không tự co lệnh.
- `observed_ms` là lúc chụp sổ; `received_ms` là lúc nhận. Cả ba sổ phải đã nhận trước hoặc đúng `decision_ms`, chênh thời gian quan sát **và** thời gian nhận không quá `max_skew_ms`. Tuổi sổ phải còn hạn cả ở thời điểm giả định khớp chặng thứ 1, 2, 3, có cộng độ trễ từng chặng. Đây không phải dữ liệu tương lai hay cam kết giá sẽ còn tồn tại.
- Giá mua làm tròn lên, bán làm tròn xuống khi gây sốc; số lượng luôn làm tròn xuống theo bước. Phí trừ từ đồng nhận, mỗi chặng dùng phí riêng. Kết quả chỉ tính chênh lệch ở đồng khởi đầu; giữ nguyên số dư lẻ ở đồng khác, không lấy giá lý thuyết cộng vào lãi.
- `interruptions` cho thấy tài sản còn lại nếu chặng đó không khớp hoặc chỉ khớp khoảng một nửa rồi dừng. Ví dụ, nếu chặng 1 đã hoàn tất rồi chặng 2 mất thanh khoản, tài khoản giả định còn 99,9 ALPHA, **không còn 1.000 CASH**. Không giả định có thể đảo vị thế ngay hoặc gán xác suất khớp.
- Ngoài phạm vi: nhiều tầng sổ, xếp hàng, tái báo giá, thanh khoản thực, thuế, phí bằng đồng thứ ba, chuyển sàn, giao dịch thật. Các thông số và đồng trong ví dụ là giả lập. Muốn đánh giá tỷ lệ thắng cần tập quan sát độc lập theo thời gian; kết quả này không đủ để kích hoạt bất kỳ chiến lược nào.

Kiểm tra: `python -m pytest -q tests/test_spot_triangle_paper.py`.
