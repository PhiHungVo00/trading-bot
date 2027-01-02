# Toobit: có thể dùng khối lượng sổ lệnh để khớp lệnh mô phỏng chưa?

**Chưa.** Đối với `BTC-SWAP-USDT`, tài liệu chính thức ghi rõ đơn vị **lệnh đặt** nhưng không nêu đơn vị **khối lượng ở từng mức giá** của REST depth. Hai con số này không đương nhiên cùng đơn vị. Báo cáo này không xác nhận phí, thông số hợp đồng hay tính thanh khoản hiện tại; không kết nối sàn, không gửi lệnh, không sửa bộ khớp.

## Bảng chứng cứ (29/12/2026)

| Trường / nguồn | Điều xác định được | Hệ quả cho mô phỏng |
|---|---|---|
| [USDT-M, Exchange Information](https://api-docs.toobit.com/api/usdt-m-market-data.html#exchange-information), `GET /api/v1/exchangeInfo` | Metadata công khai, chọn đúng bản ghi trong `contracts`, không lấy cặp spot trong `symbols`. Tài liệu đưa ví dụ cả hợp đồng thuận và nghịch. | Chỉ xem xét mã khớp chính xác, `inverse=false`, có tài sản cơ sở xác định, quote/margin là USDT và trạng thái cho phép. Không dùng thông số ví dụ làm cấu hình. |
| [Opening order validation](https://api-docs.toobit.com/api/usdt-m-market-data.html#usdt-m-perpetual-opening-order-validation) | Với **số hợp đồng đặt** `C` và hệ số `M` (đơn vị cơ sở mỗi hợp đồng), lượng cơ sở là `B=C×M`. Với giá `P` (USDT/đơn vị cơ sở), giá trị danh nghĩa là `B×P` USDT. | Đúng cho trường đã xác định là hợp đồng thuận, không tự áp cho độ sâu, vị thế của endpoint khác hay cho hợp đồng nghịch. |
| Bộ lọc trong cùng thông tin hợp đồng | `LOT_SIZE.minQty/maxQty/stepSize` thuộc lượng cơ sở. `minTradePrecision` mô tả độ chính xác số hợp đồng. `PRICE_FILTER` quy định phạm vi và bước giá; `MIN_NOTIONAL.minNotional` là ngưỡng USDT trong cách đặt theo giá trị. | Kiểm bằng số thập phân chính xác, không dùng số chữ số hiển thị để đoán bước. Ngưỡng notional bằng 0 không loại bỏ kiểm tra lot. Không mượn bộ lọc của spot. |
| [REST Order Book, bản Anh](https://api-docs.toobit.com/api/usdt-m-market-data.html#order-book) và [bản Trung](https://api-docs.toobit.com/zh/api/usdt-m-market-data.html#%E6%B7%B1%E5%BA%A6%E4%BF%A1%E6%81%AF) | Trong hai mảng `b` và `a`, phần tử thứ hai chỉ là “quantity” / “数量”. Không ghi hợp đồng, coin hay giá trị quote; không có trường chỉ đơn vị trong ví dụ. | Giữ `native_quantity` chưa rõ đơn vị. Không đổi thành BTC hoặc USDT; không dùng làm độ sâu khả dụng để khớp; cũng không suy đơn vị từ vị trí dấu phẩy hay độ tròn của số. |
| [Cách tính phí của sàn](https://www.toobit.com/support/beginner-s-guide-how-are-futures-order-costs-calculated), [bảng phí](https://www.toobit.com/en-US/support/fee-rate) | Phí giao dịch theo giá trị thực khớp và mức maker/taker áp dụng; funding là một dòng tiền riêng tại thời điểm thanh toán. Tỷ lệ phần trăm phải đổi thành tỷ số trước khi nhân. | Không áp phí ví dụ hay bậc VIP của một tài khoản thật cho người dùng ẩn danh. Gắn nhãn giả định phí mô phỏng, ghi cả hai chiều; không coi mức phí giả định là số liệu thực khớp của sàn. |
| [Funding Rate và lịch sử](https://api-docs.toobit.com/api/usdt-m-market-data.html#funding-rate) | Dữ liệu phân biệt funding hiện hành, kỳ và thời gian thanh toán tiếp theo (ms) với lịch sử thanh toán. Các bản ghi lịch sử có ID; các loại sự kiện có thể trùng thời gian. | Không cố định chu kỳ 8 giờ, không dùng mức dự kiến thay thanh toán đã xảy ra, không đếm sự kiện hai lần. Phải biết hướng vị thế, giá trị tại thời điểm thanh toán và phân loại sự kiện; chưa có các đầu vào thì chưa thể chứng minh P&L ròng của perpetual. |

### Vì sao hệ số đúng vẫn không đủ?

Ví dụ số học **tự đặt**, không phải giá/metadata của Toobit: một mức có khối lượng thô 20, giá 100 USDT và hệ số 0,01. Nếu 20 là **hợp đồng**, giá trị là 20 USDT; nếu 20 là **đơn vị cơ sở**, giá trị là 2.000 USDT. Không lựa chọn cách nào chỉ vì một kết quả trông hợp lý. Cả trường `volume` trong nến lẫn đơn vị người dùng chọn trên giao diện đều không chứng minh đơn vị của REST depth.

### Điều kiện để xem xét gỡ chặn

1. Có tài liệu hoặc xác nhận chính thức có thể đối chiếu, nêu **đúng** endpoint REST, loại hợp đồng, cả hai trường khối lượng theo mức giá và đơn vị của chúng. Ví dụ SDK hoặc ảnh màn hình không thay thế được định nghĩa này.
2. Có metadata công khai thực của đúng mã, ghi nguồn, thời điểm nhận (UTC), bản chụp nguyên gốc và định danh nội dung. Lưu riêng phiên bản định nghĩa đơn vị và phiên bản thông số hợp đồng. Không dùng bản chụp mới để diễn giải lại lịch sử.
3. Khóa quy tắc về độ mới trước khi chạy. Thiếu hoặc trùng record/bộ lọc, sai tài sản, số không hữu hạn, hệ số/bước không hợp lệ, dữ liệu quá hạn, không biết thời điểm hiệu lực hay metadata đổi giữa chừng: ngừng khớp, ghi khoảng thiếu; chỉ bắt đầu phân đoạn mới khi đã xác minh lại. Không âm thầm nối hai phiên bản.
4. Khi đó mới xét bộ kiểm thử offline: hợp đồng thuận, đơn vị cơ sở đã quy đổi (không nhân hai lần), bước giá/bước lot, chạm min/max, số hợp đồng phân số, metadata thay đổi và inverse bị từ chối. Phí, funding và nguyên tắc khớp từng phần là điều kiện độc lập. Không nối sổ perpetual vào bộ tính P&L spot.

**Bàn giao:** [#88](https://github.com/PhiHungVo00/trading-bot/pull/88) tiếp tục trả lượng thô. [#90](https://github.com/PhiHungVo00/trading-bot/pull/90) chỉ ghi quan sát khi chưa đủ chứng cứ; không ước khối lượng khớp hay tỷ lệ thắng từ những quan sát đó. Bản ghi này không tạo thị trường mẫu, không gọi API để thử lại, không thêm tham số bỏ qua điều kiện và không mở giao dịch tiền thật.
