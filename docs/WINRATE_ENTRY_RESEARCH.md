# Nghiên cứu bộ lọc vào vị thế — chỉ mô phỏng

## Kết luận ngày 28/12/2026

**Chưa đủ căn cứ để đổi chiến lược hiện tại.** Bộ lọc giảm giao dịch
vào lúc xu hướng thiếu xác nhận hoặc biên độ nhỏ so với chi phí. Trong tập
BTC 100 ngày khung 1h đã xem trước đây, một số ca có lợi nhuận ròng tốt hơn
và drawdown thấp hơn. Tỷ lệ thắng chỉ nhích vài điểm phần trăm. Tập tháng
12 khung 4h cũng đã xem trước, chồng lấn thời gian, chỉ có 7–8 lệnh đóng
và toàn bộ ca lỗ. **Không có ứng viên nào qua toàn bộ tiêu chí đặt trước.**
Không đưa bộ lọc vào bot tự động, không gửi lệnh thật.

Giao thức được [khóa trước khi chạy](WINRATE_ENTRY_PROTOCOL.md) tại commit
[750b9c9](https://github.com/PhiHungVo00/trading-bot/commit/750b9c9cc913da57e006f4a85893617a390be164).
Hash giao thức của báo cáo: `60507efd68990b7dba1465d8cf5fb8c64b4f3a1273fc0c8fa8896892cdee8042`.

## Nguyên lý và cách dùng

Giữ định hướng SMA 8/24, bổ sung dấu động lượng log giá qua 8 nến đã đóng,
chuẩn hóa biên độ bằng mức biến động RMS, yêu cầu biên độ đủ lớn so với
2 lần chi phí mỗi bên vào/ra. Có 4 tổ hợp cố định của ngưỡng sức mạnh
(0,5; 1,0) và hệ số chi phí (1; 2). Chỉ một lần chấp nhận mục tiêu trong
mỗi giai đoạn cùng dấu SMA; sau khi đã chấp nhận, giữ luật thoát theo đổi
dấu như bản gốc. Không xem nến tương lai, không coi biên độ quá khứ là
dự báo lợi nhuận. Funding thực cung cấp trong tệp được tính vào kết quả.

Để chạy lại bằng dữ liệu futures JSON cục bộ đúng định dạng:

```sh
python -m tradebot.entry_filter_research --dataset run/btc-100d.json --dataset run/btc-dec.json > entry-report.json
```

Đường dẫn trên là ví dụ, không phải dữ liệu được đóng gói cùng repo.
Không cần khóa API, không có kết nối mạng. Danh sách ứng viên, vốn, đòn
bẩy và giới hạn rủi ro được khóa ở nghiên cứu này để tránh sửa theo
kết quả. Mọi đầu vào đều được đánh dấu phát triển/mô tả, không coi
tệp do người dùng khai báo là dữ liệu thị trường đã xác thực độc lập.

Quy mô thử: 10.000 đơn vị định giá giả lập, đòn bẩy 1×, 10% tiền mặt
dành cho ký quỹ và phí mở, drawdown halt 10% tại thời điểm đo; mỗi lượt
giữ 30 nến đầu làm warmup. Cơ sở 5 bps phí + 5 bps trượt giá mỗi bên,
stress gấp đôi. Chỉ khớp ở thời điểm mở nến nghiêm ngặt sau khi quan sát
nến đóng; không giả định khớp tại cùng mốc. Đóng cuối kỳ có phí.
Không so sánh trực tiếp lợi nhuận với vốn hoặc đòn bẩy khác.

## Kết quả thực tế (20 ca; không lọc bỏ ca xấu)

Bảng tỷ lệ thắng tính theo PnL ròng lệnh đã đóng, kể cả hòa trong mẫu.
Lãi TB là PnL ròng trung bình mỗi lệnh đã đóng, theo đơn vị định giá.
Phí, funding ròng (dương = nhận; âm = trả), trượt giá là cùng đơn vị;
trượt giá là điều chỉnh mô hình, không phải báo giá/khớp lệnh thực tế.
DD là drawdown tối đa.


### BTCUSDT 1h: 2400 nến; 300 funding
Nến mở đầu 2026-09-19T07:00:00+00:00, nến cuối 2026-12-28T06:00:00+00:00.
Canonical dataset SHA-256: `309de060cab3086c1e1bf5c430f5d4a35fdabe2e826d14414f93ef4b20d264d4`.

| Mẫu | Chi phí | Thắng/đóng | Thắng % | LN ròng % | Lãi TB | DD % | Phí | Funding | Trượt giá | Thanh lý | Dừng |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| trend8-24 | 1× | 35/115 | 30.43 | +1.14 | 0.99 | 4.11 | 113.48 | +1.05 | 113.48 | 0 | Không |
| momentum-z05-cost1 | 1× | 32/103 | 31.07 | +1.78 | 1.73 | 3.66 | 101.96 | +0.98 | 101.96 | 0 | Không |
| momentum-z05-cost2 | 1× | 32/100 | 32.00 | +1.94 | 1.94 | 3.51 | 99.06 | +1.10 | 99.06 | 0 | Không |
| momentum-z10-cost1 | 1× | 29/89 | 32.58 | +2.35 | 2.64 | 2.92 | 88.50 | +0.86 | 88.50 | 0 | Không |
| momentum-z10-cost2 | 1× | 29/88 | 32.95 | +2.38 | 2.70 | 2.89 | 87.53 | +0.90 | 87.53 | 0 | Không |
| trend8-24 | 2× | 29/115 | 25.22 | -1.15 | -1.00 | 5.76 | 224.30 | +1.04 | 224.30 | 0 | Không |
| momentum-z05-cost1 | 2× | 28/100 | 28.00 | -0.07 | -0.07 | 4.96 | 196.09 | +1.09 | 196.09 | 0 | Không |
| momentum-z05-cost2 | 2× | 24/86 | 27.91 | +0.52 | 0.60 | 4.50 | 169.12 | +1.42 | 169.12 | 0 | Không |
| momentum-z10-cost1 | 2× | 24/88 | 27.27 | +0.60 | 0.68 | 4.16 | 173.46 | +0.89 | 173.46 | 0 | Không |
| momentum-z10-cost2 | 2× | 23/79 | 29.11 | +1.36 | 1.73 | 3.43 | 156.55 | +1.36 | 156.55 | 0 | Không |

### BTCUSDT 4h: 156 nến; 78 funding
Nến mở đầu 2026-12-01T00:00:00+00:00, nến cuối 2026-12-26T20:00:00+00:00.
Canonical dataset SHA-256: `df77d5429242f5c24b4e300c5b2684b92529b34579c397d236b3dbaeb347faf6`.

| Mẫu | Chi phí | Thắng/đóng | Thắng % | LN ròng % | Lãi TB | DD % | Phí | Funding | Trượt giá | Thanh lý | Dừng |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| trend8-24 | 1× | 3/8 | 37.50 | -1.40 | -17.45 | 2.24 | 7.96 | -0.76 | 7.96 | 0 | Không |
| momentum-z05-cost1 | 1× | 2/7 | 28.57 | -1.48 | -21.18 | 2.24 | 6.98 | -0.35 | 6.98 | 0 | Không |
| momentum-z05-cost2 | 1× | 2/7 | 28.57 | -1.48 | -21.18 | 2.24 | 6.98 | -0.35 | 6.98 | 0 | Không |
| momentum-z10-cost1 | 1× | 1/7 | 14.29 | -1.90 | -27.09 | 2.18 | 6.95 | -0.04 | 6.95 | 0 | Không |
| momentum-z10-cost2 | 1× | 1/7 | 14.29 | -1.90 | -27.09 | 2.18 | 6.95 | -0.04 | 6.95 | 0 | Không |
| trend8-24 | 2× | 3/8 | 37.50 | -1.55 | -19.43 | 2.35 | 15.90 | -0.75 | 15.90 | 0 | Không |
| momentum-z05-cost1 | 2× | 2/7 | 28.57 | -1.62 | -23.17 | 2.33 | 13.94 | -0.35 | 13.94 | 0 | Không |
| momentum-z05-cost2 | 2× | 2/7 | 28.57 | -1.62 | -23.17 | 2.33 | 13.94 | -0.35 | 13.94 | 0 | Không |
| momentum-z10-cost1 | 2× | 1/7 | 14.29 | -2.03 | -29.05 | 2.27 | 13.89 | -0.04 | 13.89 | 0 | Không |
| momentum-z10-cost2 | 2× | 1/7 | 14.29 | -2.03 | -29.05 | 2.27 | 13.89 | -0.04 | 13.89 | 0 | Không |

### Đọc độ bất định

Trong 100 ngày 1h, incumbent 35/115 = 30,43% thắng, lợi nhuận +1,14%,
DD 4,11%. Ca z=1, cost band=2 có 29/88 = 32,95% thắng (+2,52 điểm
phần trăm), +2,38% lợi nhuận, DD 2,89%. Với chi phí stress, incumbent
29/115 = 25,22%, −1,15%; cùng ca 23/79 = 29,11%, +1,36%.

Khoảng bootstrap khối tròn 5 lệnh liên tiếp, 1.000 lần lấy mẫu, mức
danh nghĩa 95%, chỉ dùng mô tả: tỷ lệ thắng của incumbent 1h/cơ sở
21,74–39,13%, ca z=1/band=2 22,73–44,32%; PnL ròng trung bình tương
ứng [−4,37; 7,70] và [−3,71; 9,96]. Hai khoảng rất rộng và chồng lấn.
Không suy ra xác suất chiến thắng tương lai; không coi là kiểm định
ý nghĩa khác biệt. Tất cả khoảng đã tính nằm trong
[JSON kết quả đầy đủ](research/entry-filter-development-20261228.json).
Mẫu 4h thiếu 30 lệnh đóng nên không có khoảng bootstrap.
Thử nhiều ứng viên trên cùng lịch sử đã xem làm tăng sai lệch lựa chọn
(ngay cả khi giao thức mới được khóa trước khi chạy).

### Nguồn và khả năng lặp lại

Tập 1h và 4h là các tệp futures BTCUSDT từng dùng cho nghiên cứu nội bộ,
venue do tệp khai báo Binance USD-M. Raw file SHA-256 1h:
`2dc37da7262951d9e03c0a1da6ecd6da3cb6555aecc80c23ac8dbdbef7cc0a93`;
4h: `f0bba8dc051c6f57ab629579ee691ed6160f3c2f3ba50b02f4af58e2f58651d0`.
Không tải lại từ mạng hay vượt chặn truy cập. Repo lưu báo cáo phát
sinh, không lưu lại chuỗi giá. Bản lưu ngày 1/1/2024 chỉ spot 1 phút,
không có mark/funding, không phải mẫu futures độc lập phù hợp. Chưa có
dữ liệu ngoài mẫu độc lập cho nghiên cứu này; cần đăng ký trước giai
đoạn mới, kiểm định theo thời gian, như giao thức yêu cầu.

### Kiểm thử

Mô-đun chỉ dùng simulator futures đã có trong repo. Test tự động kiểm
vùng không giao dịch do chi phí/động lượng yếu, giữ mục tiêu đã nhận cho
đến khi SMA đổi hướng, lịch sử prefix không đọc dữ liệu tương lai, mọi
ca cố định đều báo, bảo toàn vốn/chi phí, khoảng bootstrap, mẫu thưa và
CLI với dữ liệu lỗi. Không sửa engine, registry đang chạy, UI, paper
ledger hoặc cơ chế chọn ứng viên. Không tích hợp tự động.
