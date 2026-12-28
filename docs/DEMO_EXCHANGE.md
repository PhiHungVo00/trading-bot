# Kiểm tra Binance Futures Demo bằng tiền ảo

Đây là **cổng kiểm tra chỉ đọc**, không phải bộ đặt lệnh và không thay sổ mô phỏng cục bộ của bot. Binance cung cấp một môi trường thử hợp đồng USDⓈ-M riêng; tài sản tại đó không có giá trị tiền thật. Sổ lệnh, độ trễ và cách khớp ở demo có thể khác sàn thật. Kết quả demo không chứng minh lợi nhuận.

## Thử ngay, không tài khoản, không khóa

Từ thư mục dự án (Python 3.11+), chạy:

```console
python -m tradebot.demo_exchange
```

Lệnh gọi hai API công khai trên **duy nhất** `https://demo-fapi.binance.com`: đồng hồ sàn và giá đánh dấu BTCUSDT. Kết quả in thời điểm sàn, thời điểm báo giá, giá, cờ giá còn trong 2 phút so với đồng hồ máy, `account_checked: false` và `orders_submitted: 0`. Cờ thời gian bằng false nghĩa là không nên coi đây là giá hiện tại. Lỗi mạng, hạn chế khu vực, bảo trì hay lỗi dữ liệu đều không chuyển sang sàn thật.

## Kiểm tra ví demo có tài sản ảo (tùy chọn; chủ tài khoản thực hiện)

1. Trên [Binance Demo Trading](https://demo.binance.com/), đăng nhập bằng tài khoản Binance đủ điều kiện sử dụng dịch vụ. Chỉ dùng khu vực **Demo Trading → Futures**; không nạp tiền, không mở vị thế thật. Không dùng cách đổi mạng để né giới hạn khu vực.
2. Nếu muốn kết nối API, vào **API Management trong Demo Trading** và tạo khóa **HMAC dành riêng cho demo**. Chỉ cần quyền đọc dữ liệu tài khoản, không cấp quyền chuyển/rút hoặc đặt lệnh. Không dán khóa lên chat, GitHub, CI, ảnh chụp, file cấu hình hay dòng lệnh.
3. Trên máy riêng, trong terminal tương tác với đồng hồ hệ thống đã đồng bộ, chạy:

   ```console
   python -m tradebot.demo_exchange --account
   ```

   Nhập cặp khóa **demo** khi hai lời nhắc ẩn xuất hiện. Lệnh không chấp nhận khóa qua đối số hay biến môi trường; không đọc các file bí mật, không ghi bất kỳ khóa hay phản hồi nào xuống đĩa. Client xác nhận đồng hồ sàn, gửi một yêu cầu GET đã ký tới `/fapi/v3/balance`, rồi chỉ in số dư USDT ảo cùng trạng thái. `wallet_balance: null` nghĩa là không có hàng USDT, **khác với số dư bằng 0**. Không nhập khóa thật vào công cụ này, dù endpoint đã khóa cứng.
4. Khi kiểm xong, thu hồi khóa demo nếu không còn dùng. Nếu sàn trả 401/403, kiểm quyền đọc, nguồn gốc khóa và điều kiện truy cập ngay trên sàn. Không đăng nội dung nhạy cảm vào báo lỗi.

**Giới hạn kiểm thử:** đọc số dư thành công chỉ xác nhận kết nối tài khoản ảo; không chứng minh đã đặt hay khớp lệnh. Tại lần kiểm 28/12/2026 07:30 UTC, máy phát triển đọc được đồng hồ và giá đánh dấu BTCUSDT từ endpoint demo công khai, giá có dấu thời gian trong 2 phút; không đọc ví riêng và không gửi bất kỳ lệnh nào. Hợp đồng yêu cầu có chữ ký được kiểm offline bằng phản hồi giả, không thay thế kiểm thử thực tế của chủ tài khoản. Mọi kết quả lãi/lỗ của engine vẫn là **mô phỏng**.

## Phạm vi mạng và kiểm thử

- Host demo cố định; chỉ ba đường dẫn GET được cho phép. Không tự theo chuyển hướng và không gửi khóa qua proxy cấu hình môi trường. Không nhận URL từ CLI, không có đường dẫn đặt/hủy lệnh, nạp/rút, chuyển tài sản hoặc endpoint chính thức của sàn thật.
- Chỉ gọi endpoint tài khoản khi người dùng tự chọn `--account`; không giữ raw JSON ví hoặc log request có chữ ký. Đóng terminal sau khi dùng.
- Kiểm hợp đồng HTTP, dữ liệu không hợp lệ, đồng hồ lệch, từ chối redirect/đường dẫn ngoài danh sách, khóa không xuất hiện ở đầu ra lỗi và số dư chưa biết:

  ```console
  python -m unittest discover -s tests -p "test_demo_exchange.py" -v
  ```

Nguồn chính thức: [Demo Trading và tài sản ảo](https://www.binance.com/en/support/faq/detail/9be58f73e5e14338809e3b705b9687dd), [testnet USDⓈ-M: địa chỉ, chữ ký và giới hạn](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/general-info), [API dữ liệu thị trường](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data), [Futures Account Balance V3](https://developers.binance.com/docs/derivatives/usds-margined-futures/account/rest-api/Futures-Account-Balance-V3).
