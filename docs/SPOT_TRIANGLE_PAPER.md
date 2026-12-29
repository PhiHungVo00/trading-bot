# Ba chặng spot: kiểm tra khả thi trên sổ lệnh giả lập

Phạm vi: một sàn, ba cặp spot, sổ lệnh đã đóng dấu thời gian, không tài khoản hay kết nối sàn. Khác thí nghiệm hai chân (pairs/basis) và phép đo từng sổ riêng: cùng một khoản vốn phải đi hết ba chặng theo đúng chiều mua/bán. Giá giữa sổ và lợi nhuận lý thuyết không chứng minh có thể khớp. Đây không phải tín hiệu giao dịch, cũng không đo tỷ lệ thắng.

## Tiêu chí nghiệm thu

- Không nhìn báo giá tương lai; tách thời điểm sàn ghi nhận, máy nhận, thời điểm quyết định và độ trễ dự kiến ở từng chặng.
- Bán vào bid, mua tại ask; phí trừ trên tài sản nhận. Làm tròn theo bước giá/khối lượng, kiểm giá trị tối thiểu và phần độ sâu được phép dùng. Không tự giảm vốn để làm kết quả đẹp hơn.
- Không quy đổi số dư lẻ ở hai tài sản trung gian thành lợi nhuận. Báo rủi ro dừng hoặc khớp một phần giữa chừng. Kiểm lại với giá và phí bất lợi.
- Chỉ dùng dữ liệu giả lập, không đọc giá thực, không gửi lệnh. Cấu trúc bước giá, bước khối lượng và giá trị tối thiểu tham khảo [Binance Spot filters](https://developers.binance.com/en/docs/products/spot/filters); ví dụ không sao chép cấu hình thực của sàn.
