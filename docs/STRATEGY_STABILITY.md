# Độ nhạy tham số và đòn bẩy của futures giấy

## Giao thức khóa trước khi chạy ma trận mới

Đây là **khảo sát mô tả có giao thức đặt trước**, không phải tối ưu hóa, không
phải dữ liệu ngoài mẫu mới; lịch sử tháng 9–12/2026 đã có trong công việc trước.
Không được chọn kết quả tốt nhất trên bảng để đem giao dịch. Không gửi lệnh thật.

Chỉ kiểm hai tập dữ liệu đã lưu trước đây, không lấy thêm từ mạng, không đổi
giai đoạn/khung nếu kết quả xấu:

| Cặp, nguồn | Khung | Phạm vi UTC (nến mở đầu, kết thúc loại trừ) | Nến | Funding |
|---|---|---|---:|---:|
| BTCUSDT, Binance USD-M (khai báo) | 1h | 19/09/2026 07:00 – 28/12/2026 07:00 | 2.400 | 300 |
| BTCUSDT, Binance USD-M (khai báo) | 4h | 01/12/2026 00:00 – 27/12/2026 00:00 | 156 | 78 |

Hai mẫu chồng lấn thời gian, không được coi là hai phép lặp thống kê độc lập.
Không lấy giá công khai đã lưu làm bằng chứng giao dịch thật.

### Ma trận (90 ca mỗi tập)

- Cùng luật trend SMA nhanh/chậm đã có trong repo. Mỗi luật chỉ nhận nến đóng.
  Nhanh: 6, 8, 10; chậm: 18, 24, 30. Toàn bộ 3×3 cặp, thứ tự từ nhỏ đến lớn.
- Đòn bẩy: 1, 2, 3, 5, 10. Chi phí cơ sở 5 bps phí và 5 bps trượt giá bất lợi
  mỗi bên; stress gấp đôi cả hai, **không** thay đổi funding. Một phép đối chiếu
  mô tả đặt trước: trend 8/24, 1x, chi phí cơ sở; không xếp hạng.
- Vốn đầu 10.000 đơn vị định giá; mỗi lần vào lệnh giữ 10% số dư tiền mặt làm
  ngân sách **ký quỹ cộng phí vào**, không bơm vốn, không tăng allocation sau
  thua. Các ca dùng cùng tỷ lệ ngân sách này, **không** phải cùng notional; đòn
  bẩy lớn làm tăng cả phơi nhiễm, phí/funding và nguy cơ thanh lý. Ký quỹ duy trì
  đơn giản 0,5%; dừng theo drawdown 10% quan sát tại lúc đóng nến. Không phải
  giá thanh lý chính xác của sàn hay mức lỗ tối đa được bảo đảm.
- 30 nến đầu chỉ startup; chạy một tài khoản giấy riêng biệt liên tục cho từng
  ca, không tái cấp vốn, không bỏ các lần bị dừng. Nến ở thời điểm đánh giá đầu
  chỉ được dùng làm thị trường sau startup. Giả lập nhận nến với độ trễ 0 giây,
  khớp sớm nhất tại mốc mở *sau hẳn* lúc nhận; không cho khớp ngay tại mốc đóng
  vừa quan sát. Thanh toán vị thế cuối kỳ theo giá đóng, tính chi phí. Dùng
  mark và funding trong tập; không suy diễn funding tương lai.
- Cùng số nến và cùng chuỗi **tín hiệu định hướng** cho một cặp tham số tại cả
  5 mức leverage và 2 mức chi phí. Có thể khác số lệnh do giới hạn rủi ro.
- Báo mọi ca, kể cả âm, tài khoản dừng, hay không có lệnh. Báo lời/lỗ ròng,
  phí, funding, drawdown, số thanh lý, số lệnh đóng/thắng/thua/hòa, tỷ lệ thắng
  (null nếu 0 lệnh), số nến tăng/giảm/không đổi vốn. Tách ba phần liên tục
  của đường vốn đã chạy, không reset tài khoản. Tỷ lệ thắng không phải tỷ lệ
  thời gian vốn tăng; ngay cả 100% trong mẫu cũng không đảm bảo không lỗ.

### Rào chắn thử nhiều giả thuyết

Có 90 ca trên mỗi tập; 89 ca ngoài phép đối chiếu mô tả. Các ca phụ thuộc nhau
và không phải mẫu IID. Báo cả miền và trung vị kết quả ở mỗi nhóm đòn bẩy/chi
phí, số ca âm/dương/hòa và số ca thanh lý; không công bố một ca thắng làm
khuyến nghị. Để hiển thị trạng thái đủ mẫu mô tả, dùng tối thiểu 90 nến đánh
giá và 30 giao dịch đã đóng. Ngưỡng này không phải phép tính power thống kê.
Không tính p-value, khoảng tin cậy hoặc xác suất tương lai; không áp dụng
Bonferroni/điều chỉnh tùy tiện lên một thống kê không có giả định hợp lệ.
Mọi ca đều **không được dùng để chọn chiến lược**. Muốn kiểm định độc lập phải
khóa kế hoạch khác trước khi thu thập giai đoạn mới và kiểm rủi ro ngoài mẫu.

## Cách chạy

```sh
python -m tradebot.strategy_stability --dataset run/btc-100d.json > report.json
```

CLI đọc một tập futures JSON cục bộ đã kiểm cấu trúc; không truy cập mạng.
Cần ít nhất 31 nến, tối đa 5.000 nến mỗi lần đánh giá để giữ chi phí chạy có
giới hạn. Mọi tập input đều ghi rõ nguồn do file khai báo, phạm vi nến,
canonical SHA-256 và raw file SHA-256. Không tự đổi dữ liệu hoặc hạ ngưỡng.
Giao thức (phiên bản, roster, vốn, chi phí, cách khớp, giới hạn) có hash
riêng. Sử dụng từ Python: `study(dataset)` của cùng module.

Lưu báo cáo JSON riêng với từng tập dữ liệu/version code. Có thể dùng trên
tập đã thấy để kiểm độ nhạy kỹ thuật, nhưng dù bảng có đẹp cũng không phải
bằng chứng lợi thế giao dịch thực tế. Kết quả tổng hợp bên dưới chỉ được viết
sau khi đã khóa giao thức nói trên.
