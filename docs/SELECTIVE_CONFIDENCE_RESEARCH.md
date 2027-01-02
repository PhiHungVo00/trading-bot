# Nghiên cứu xác suất chọn lọc và mục tiêu thắng 90% (paper-only)

**Kết quả: chưa đạt. Không ứng viên nào đủ điều kiện mở vị thế.**
Bốn cấu hình đứng ngoài hết 43 cơ hội khung 1h và 4 cơ hội khung 4h
có thể khớp trong kỳ. Đứng ngoài không tính là thắng: 0 lệnh đóng,
tỷ lệ thắng không xác định, độ phủ 0%, lợi nhuận 0%. Không hạ ngưỡng
sau khi thấy kết quả, không dùng tiền thật, không tự động chuyển
chiến lược.

[Giao thức](SELECTIVE_CONFIDENCE_PROTOCOL.md) đã khóa trước chạy tại
[f9491e9](https://github.com/PhiHungVo00/trading-bot/commit/f9491e93667377e7d4baeddc234e6cf246d2d7e7).
Hash giao thức `af9ace404db68367f9ab6c6c6069cbe65d062326eef0399b661fdab7ae1c8586`.

## Nguyên lý

Tại mỗi giai đoạn cùng dấu SMA8/24, xem 8 log-return đã đóng để phân
nhóm động lượng (ngược, yếu, mạnh); họ thứ hai phân thêm biến động
thấp/cao với mốc 0,5%. Dùng dữ liệu lệnh đã đóng ở kỳ train để tính
tần suất thắng có làm trơn Beta(1,1), nhóm ít hơn 6 mẫu không hỗ trợ.
Trên kỳ hiệu chỉnh riêng, phân các xác suất train vào 4 khoảng cố định
và ước lượng tần suất thắng hiệu chỉnh: cần ít nhất 8 lệnh đã đóng
trong khoảng. Nếu không có căn cứ hoặc xác suất dưới 70%/90%, bỏ qua
cả giai đoạn đó. Không gán xác suất 100% cho mẫu ít hay mở lệnh vì
ngưỡng không đạt.

Chia hai fold đi tiến theo thời gian. Các kỳ train, hiệu chỉnh, test
không chồng thời điểm trong một fold; fold sau chỉ học từ lịch sử
đã xảy ra, không chỉnh ngưỡng. Loại lệnh đóng ép tại biên khỏi nhãn
train/hiệu chỉnh, nhưng **giữ mọi lệnh đóng tại biên trong kết quả test**.
Mỗi cửa sổ là ví giấy riêng 10.000 đơn vị, leverage 1×, ngân sách
10% tiền mặt, giữ cả phí, trượt giá, funding, drawdown và thanh lý.
Stress gấp đôi phí/trượt giá với **cùng dự đoán đã khóa**, không tái
fit dựa trên test stress. Gộp PnL theo tổng vốn 20.000 của hai fold;
không phải một đường vốn ghép liên tục.

## Cách chạy

```sh
python -m tradebot.selective_confidence_research --dataset run/btc-100d.json --dataset run/btc-dec.json > selective-report.json
```

Đường dẫn tệp là ví dụ. CLI offline chỉ đọc dữ liệu futures trade,
mark, funding đã kiểm cấu trúc, không có API key hoặc đường gửi lệnh.
Kết quả gắn vai trò phát triển/mô tả, không tự cho phép kích hoạt
chiến lược. Mọi ứng viên, model bins, thời điểm fold, số cơ hội không
thể khớp tại biên, số bị từ chối, số chấp nhận nhưng không khớp,
chi phí/độ bất định đều có trong
[JSON toàn bộ](research/selective-confidence-development-20261228.json).

## Bảng đầy đủ kết quả test gộp (2 fold / tập)


### BTCUSDT 1h · 2400 nến, canonical SHA-256 `309de060cab3086c1e1bf5c430f5d4a35fdabe2e826d14414f93ef4b20d264d4`.

| Mẫu | Chi phí | Cơ hội đủ thời gian | Thiếu bằng chứng | Dưới ngưỡng | Thắng/đóng | Tỷ lệ thắng | Độ phủ | LN ròng | DD | Phí | Funding | Trượt giá |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trend8-24 | 1× | 43 | 0 | 0 | 18/43 | 41.86% | 100.00% | 1.62% | 1.64% | 43.01 | +0.17 | 43.01 |
| momentum-70 | 1× | 43 | 1 | 42 | 0/0 | — | 0.00% | 0.00% | 0.00% | 0.00 | +0.00 | 0.00 |
| momentum-90 | 1× | 43 | 1 | 42 | 0/0 | — | 0.00% | 0.00% | 0.00% | 0.00 | +0.00 | 0.00 |
| momentum-volatility-70 | 1× | 43 | 21 | 22 | 0/0 | — | 0.00% | 0.00% | 0.00% | 0.00 | +0.00 | 0.00 |
| momentum-volatility-90 | 1× | 43 | 21 | 22 | 0/0 | — | 0.00% | 0.00% | 0.00% | 0.00 | +0.00 | 0.00 |
| trend8-24 | 2× | 43 | 0 | 0 | 16/43 | 37.21% | 100.00% | 1.19% | 1.88% | 85.81 | +0.18 | 85.81 |
| momentum-70 | 2× | 43 | 1 | 42 | 0/0 | — | 0.00% | 0.00% | 0.00% | 0.00 | +0.00 | 0.00 |
| momentum-90 | 2× | 43 | 1 | 42 | 0/0 | — | 0.00% | 0.00% | 0.00% | 0.00 | +0.00 | 0.00 |
| momentum-volatility-70 | 2× | 43 | 21 | 22 | 0/0 | — | 0.00% | 0.00% | 0.00% | 0.00 | +0.00 | 0.00 |
| momentum-volatility-90 | 2× | 43 | 21 | 22 | 0/0 | — | 0.00% | 0.00% | 0.00% | 0.00 | +0.00 | 0.00 |

### BTCUSDT 4h · 156 nến, canonical SHA-256 `df77d5429242f5c24b4e300c5b2684b92529b34579c397d236b3dbaeb347faf6`.

| Mẫu | Chi phí | Cơ hội đủ thời gian | Thiếu bằng chứng | Dưới ngưỡng | Thắng/đóng | Tỷ lệ thắng | Độ phủ | LN ròng | DD | Phí | Funding | Trượt giá |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trend8-24 | 1× | 4 | 0 | 0 | 2/4 | 50.00% | 100.00% | -0.10% | 0.73% | 4.07 | -0.77 | 4.07 |
| momentum-70 | 1× | 4 | 4 | 0 | 0/0 | — | 0.00% | 0.00% | 0.00% | 0.00 | +0.00 | 0.00 |
| momentum-90 | 1× | 4 | 4 | 0 | 0/0 | — | 0.00% | 0.00% | 0.00% | 0.00 | +0.00 | 0.00 |
| momentum-volatility-70 | 1× | 4 | 4 | 0 | 0/0 | — | 0.00% | 0.00% | 0.00% | 0.00 | +0.00 | 0.00 |
| momentum-volatility-90 | 1× | 4 | 4 | 0 | 0/0 | — | 0.00% | 0.00% | 0.00% | 0.00 | +0.00 | 0.00 |
| trend8-24 | 2× | 4 | 0 | 0 | 2/4 | 50.00% | 100.00% | -0.14% | 0.74% | 8.13 | -0.77 | 8.13 |
| momentum-70 | 2× | 4 | 4 | 0 | 0/0 | — | 0.00% | 0.00% | 0.00% | 0.00 | +0.00 | 0.00 |
| momentum-90 | 2× | 4 | 4 | 0 | 0/0 | — | 0.00% | 0.00% | 0.00% | 0.00 | +0.00 | 0.00 |
| momentum-volatility-70 | 2× | 4 | 4 | 0 | 0/0 | — | 0.00% | 0.00% | 0.00% | 0.00 | +0.00 | 0.00 |
| momentum-volatility-90 | 2× | 4 | 4 | 0 | 0/0 | — | 0.00% | 0.00% | 0.00% | 0.00 | +0.00 | 0.00 |

Không có thanh lý hoặc dừng ở các ca test này. Cột tỷ lệ thắng “—”
là không xác định (0 lệnh), không phải 0% hoặc 100%. Cơ hội biên
không thể khớp: 0 khung 1h, 1 khung 4h trên mỗi ca, được ghi đầy
đủ trong JSON ngoài mẫu số đủ thời gian. Baseline 1h có 43 lệnh đóng,
2 lệnh đóng tại biên; 4h 4 lệnh đóng gồm 2 lệnh biên. Không ứng viên
nào đạt số 100 lệnh test, kể cả baseline. Cổng nghiêm ngặt của
supervisor có thể loại cả lệnh biên, càng không đạt.

### Vì sao không chấp nhận lệnh?

| Tập/fold | Nhãn train tự nhiên | Nhãn hiệu chỉnh tự nhiên | Xác suất hiệu chỉnh có hỗ trợ của momentum | Họ có biến động |
|---|---:|---:|---:|---:|
| 1h / 1 | 50 | 23 | 24,0% | 37,5% |
| 1h / 2 | 73 | 19 | 35,0% | 28,6% |
| 4h / 1 | 1 | 2 | Không đủ | Không đủ |
| 4h / 2 | 4 | 1 | Không đủ | Không đủ |

Các xác suất trên chỉ là tần suất thực nghiệm có làm trơn trong
khoảng đủ mẫu, không phải độ tin cậy tương lai. Điều kiện 70% còn
không đạt; điều kiện 90% vì vậy không thể đạt theo mô hình khóa.
Không mở lại thử ngưỡng thấp hơn.

### Độ bất định và tiêu chí thất bại

Baseline 1h có 18/43 thắng (41,86%), Wilson danh nghĩa 95% theo giả
định IID là [28,38%; 56,67%], bootstrap khối 3 [25,58%; 58,14%],
khối 8 [30,23%; 55,81%]. Stress 16/43 (37,21%) có Wilson
[24,38%; 52,14%]. Baseline 4h 2/4 thắng có Wilson [15,00%; 85,00%],
quá ít mẫu; không bootstrap. Các ứng viên không có khoảng vì 0
lệnh. Các khoảng mô tả không là suy luận sau nhiều lần chọn, không
chứng minh xác suất tương lai; phụ thuộc theo thời gian, cỡ mẫu
nhỏ, sizing và regime drift chưa được xử lý đầy đủ.

Cổng cùng lúc yêu cầu ≥90% thắng, Wilson lower ≥90% (chỉ chẩn đoán),
≥100 lệnh đóng test, độ phủ khớp ≥10%, lợi nhuận và expectancy ròng
dương cả cơ sở/stress, DD ≤10%, không thanh lý/dừng/vị thế dư.
Mọi ứng viên thất bại. Báo cáo chứa toàn bộ 20 kết quả gộp và 40 ca
test từng fold; không chọn ứng viên tốt nhất.

### Giới hạn dữ liệu

Hai tệp BTCUSDT 1h 19/09–28/12/2026 và 4h 01–27/12/2026 do tệp
khai báo Binance USD-M, từng được xem, chồng lấn. Phân chia thời
gian giúp kiểm chống rò rỉ tương lai trong phép chạy, **không biến
chúng thành dữ liệu kiểm định độc lập mới**. Tệp 1h raw SHA-256
`2dc37da7262951d9e03c0a1da6ecd6da3cb6555aecc80c23ac8dbdbef7cc0a93`;
4h raw SHA-256 `f0bba8dc051c6f57ab629579ee691ed6160f3c2f3ba50b02f4af58e2f58651d0`.
Không tải thêm và không tìm đường vòng khi nguồn mạng bị từ chối.
Cần dữ liệu futures tương thích, chưa xem, kế hoạch và thời điểm
đăng ký trước, chi phí/thanh khoản thực tế, kiểm định ngoài mẫu.
Kết quả này không khuyến nghị giao dịch hay bảo đảm mức thắng.
