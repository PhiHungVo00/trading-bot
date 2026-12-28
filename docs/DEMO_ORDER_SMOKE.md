# Kiểm thử vòng đời lệnh Binance Futures Demo (chỉ tài sản ảo)

Đây là công cụ smoke riêng, **không phải bot tự đặt lệnh**. Sàn Demo sử dụng token mô phỏng không có giá trị tiền thật. Công cụ chỉ dùng `https://demo-fapi.binance.com` và không có cấu hình chuyển sang sàn thật.

**Chưa xác minh bằng tài khoản Demo riêng.** Đã đọc được công khai quy tắc BTCUSDT và giá mua/bán Demo vào 28/12/2026; lần kiểm kế tiếp giá đánh dấu bị lỗi mạng. Hợp đồng các lệnh đọc/đặt/hủy, lỗi mạng và khôi phục được kiểm bằng HTTP giả. Chưa có lệnh nào được trợ lý gửi tới tài khoản, kể cả Demo. Sổ mô phỏng backtest vẫn độc lập.

## 1. Chuẩn bị trên máy riêng

- Đăng nhập [Binance Demo Trading](https://demo.binance.com/); đảm bảo giao diện ghi rõ Demo Trading, chọn Futures USDⓈ-M. Không nạp tài sản thật.
- Trong **API Management của Demo**, tạo một khóa HMAC dành riêng cho tài khoản **Demo** có quyền xem dữ liệu tài khoản. Để thử lệnh ảo, cần thêm quyền giao dịch trong chính môi trường Demo. Không cấp quyền rút/chuyển tài sản và tuyệt đối không dùng khóa thật.
- Cần tài khoản Demo dùng chế độ One-way, BTCUSDT không có vị thế và không có lệnh đang mở. Công cụ không đổi chế độ, đòn bẩy, margin hay cài đặt sàn. Công cụ dùng khóa cục bộ để tuần tự hóa các lần chạy lifecycle và khôi phục dưới cùng tài khoản hệ điều hành. Hãy dừng bot và thao tác BTCUSDT khác trên tài khoản Demo, kể cả từ thiết bị khác, trong lúc kiểm.
- Không gửi khóa qua chat, GitHub, CI, file cấu hình, tham số dòng lệnh, biến môi trường hay ảnh màn hình. Công cụ nhận hai khóa bằng lời nhắc ẩn trong terminal tương tác trên chính máy của chủ tài khoản. Đồng bộ đồng hồ hệ thống.

Có thể dùng bước chỉ đọc trong [DEMO_EXCHANGE.md](DEMO_EXCHANGE.md) trước, không cần quyền đặt lệnh.

## 2. Xác thực tham số lệnh, không đi qua bộ khớp lệnh

```console
python -m tradebot.demo_order --validate-only
```

Công cụ kiểm tài khoản và quy tắc hợp đồng BTCUSDT. Lập một lệnh BUY LIMIT post-only (GTX), giá thấp hơn giá mua/mark khoảng 3%, khối lượng nhỏ nhất tăng một bước nếu cần theo min-notional; làm tròn theo quy tắc sàn và từ chối nếu danh nghĩa quá 125 USDT **ảo**. Sau đó gọi `POST /fapi/v1/order/test`.

API chính thức mô tả endpoint test kiểm tra yêu cầu mà không gửi lệnh vào bộ khớp. Thành công nghĩa là test API chấp nhận yêu cầu; **không có lệnh khớp hay lợi nhuận đã được kiểm chứng**. Mọi lỗi, kể cả endpoint không hỗ trợ hoặc bị hạn chế khu vực, đều dừng; công cụ không lách hạn chế và không thay test bằng lệnh thật.

## 3. Thử một vòng đời lệnh ảo trên Demo

Chỉ khi chủ tài khoản muốn thử thêm lệnh thực tế trên matching engine **của môi trường Demo**:

```console
python -m tradebot.demo_order --lifecycle
```

Đầu tiên chạy lại bước test. Công cụ in thông số, đơn vị vốn ảo, ID ngẫu nhiên có tiền tố `tb_demo_`, rồi yêu cầu gõ đúng `CREATE DEMO` để đặt **một** lệnh Demo. Nếu chọn không tiếp tục, không có lệnh nào đi vào bộ khớp. Sau xác nhận, công cụ kiểm lại tài khoản và báo giá. Nếu có vị thế/lệnh mới, giá đã cũ hay quá gần giá mua, hoặc danh nghĩa vượt giới hạn, dừng.

Sau một lần gửi `POST /fapi/v1/order`:

1. Query lại chính xác lệnh đó bằng `orderId` từ phản hồi đặt lệnh đã xác minh, hoặc bằng `origClientOrderId` nếu chưa nhận được `orderId`.
2. Nếu chưa có trạng thái kết thúc, hủy riêng lệnh đó bằng `DELETE /fapi/v1/order` và truy vấn lại trạng thái. Khi có `orderId` do sàn cấp và đã được xác minh, dùng ID đó cho các thao tác tiếp theo.
3. Không gửi lại lệnh đặt khi timeout/response bất thường. Nếu cần hủy sau timeout, chỉ dùng client ID vừa tạo. Không hủy toàn bộ lệnh hay đóng vị thế của người khác.
4. Mong đợi `create_acknowledged: true`, `terminal_status: "CANCELED"`, `cleanup_confirmed: true`, `cancel_attempted: true`, `filled_qty: "0"`, và không cần xử lý thủ công. Mục đích kiểm kết nối và vòng đời lệnh, **không nhằm khớp lệnh**. Nếu sàn vô tình khớp một phần/toàn bộ lệnh ảo trong thời gian chờ, công cụ báo số lượng khớp, đánh dấu cần đối soát; không tự đặt thêm lệnh để đóng vị thế. Nếu truy vấn cuối xác nhận hủy nhưng bản thân phản hồi hủy bị mất, `cancel_acknowledged` là false; không nhầm với xác nhận hủy trực tiếp.

Lưu lại **client ID** (không phải khóa). Dừng kiểm và xem trực tiếp trang Demo nếu lỗi không rõ tình trạng hoặc bị gián đoạn quá trình.

## 4. Khôi phục sau gián đoạn, chỉ lệnh có ID công cụ đã in

```console
python -m tradebot.demo_order --recover tb_demo_<20-hex-da-in>
```

Chỉ cung cấp chính ID đã in ở bước trên. Lệnh khôi phục yêu cầu gõ `CANCEL DEMO`; truy vấn để xác nhận khớp symbol, ID, side, loại lệnh, GTX và positionSide, rồi mới được hủy nếu còn mở. Không tìm được ID hoặc lỗi mạng thì kiểm trực tiếp sàn Demo, không lặp thử lệnh đặt; không tự động đóng vị thế. Nếu quá trình bị kill, mất Internet, sàn lỗi hoặc đồng hồ lệch, không thể bảo đảm hủy thành công. Chủ tài khoản chịu trách nhiệm đối soát **tài sản ảo** trên Demo trước khi thử lại.

## Bảo vệ và kiểm tra

- Host HTTPS cố định, không kế thừa proxy hay cấu hình ghi khóa phiên TLS từ môi trường, không redirect, không URL đầu vào. Danh sách endpoint và HTTP method khép kín, không có nạp/rút, chuyển tiền, thị trường thật hay lệnh thay đổi cài đặt tài khoản.
- Không có chế độ gửi lệnh mặc định, không để khóa trong CI và không ghi request có chữ ký hoặc phản hồi tài khoản thô vào log. Không gửi lệnh MARKET. Không tự tạo khóa, không cần kết nối bot tự động.
- Không thể cam kết lời bằng demo, càng không thể cam kết sinh lời thực tế. Dữ liệu, mức phí và cơ chế khớp trong demo có thể khác thực tế.

```console
python -m unittest discover -s tests -p "test_demo_order.py" -v
```

Nguồn chính thức: [Binance Demo Trading](https://www.binance.com/en/support/faq/detail/9be58f73e5e14338809e3b705b9687dd), [USDⓈ-M Futures general info, demo host và chữ ký](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/general-info), [Trade API: Test Order, New Order, Query Order, Cancel Order và Position Information V3](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade), [Account API: vị thế One-way/Hedge](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/account), [Market Data API](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data).
