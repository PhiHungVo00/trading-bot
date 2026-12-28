# Nhận dạng hợp đồng và kiểm tra bộ quy tắc công khai (mô phỏng)

`tradebot/instruments.py` đọc thông tin hợp đồng tuyến tính USDT perpetual từ
[Binance USDⓈ-M Exchange Information](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data).
Đây là API dữ liệu công khai; không phải kết nối tài khoản, môi trường khớp lệnh,
hay kiểm thử giao dịch thật. Module không có khóa API hoặc hàm đặt/hủy lệnh.

## Sử dụng

```python
from tradebot.instruments import fetch_instrument

btc = fetch_instrument("BTCUSDT")
assert btc.identity.venue == "binance-usdm"
assert btc.identity.contract_type == "PERPETUAL"
btc.identity.require_matches("binance-usdm", "BTCUSDT")

# Các giá trị minh họa để kiểm tra quy tắc tĩnh; không phải tín hiệu giao dịch.
btc.rules.check_limit("50000.00", "0.002")
btc.rules.check_market("0.002", "50000.0123")

# Ghi provenance và phiên bản vào nhật ký/cấu hình paper nếu cần.
observation = btc.to_dict()
print(observation["identity_version"], observation["rules_version"])

# Kiểm tra nhận dạng và thay đổi tập quy tắc đã được mô hình hóa.
# Nếu thay đổi: dừng, đối chiếu và quyết định có tạo ledger mới không.
btc.require_same_rules(fetch_instrument("BTCUSDT"))
```

- Hàm `fetch_instrument` chỉ gọi một lần GET tới URL cố định
  `https://fapi.binance.com/fapi/v1/exchangeInfo`; không nhận URL từ người dùng,
  không theo redirect, không đổi sàn hoặc thử lại tự động nếu lỗi.
- `parse_exchange_info(payload, symbol, observed_at_ms=...)` kiểm hợp đồng dữ
  liệu từ fixture/file đã có, gắn provenance `supplied_payload`,
  không khẳng định đã xác minh từ sàn. API fetch gắn `public_get`;
  `observed_at_ms` là giờ UTC máy nhận phản hồi (đồng bộ đồng hồ trước khi chạy),
  không phải timestamp hiệu lực mà sàn chứng nhận. Theo tài liệu,
  `exchangeInfo.serverTime` không được dùng làm giờ quan sát.
- `InstrumentIdentity` bất biến, yêu cầu venue `binance-usdm`, loại
  `PERPETUAL`, cặp trùng chính xác symbol viết hoa; quote/margin USDT, tên
  base khớp symbol, trạng thái `TRADING` tại lần quan sát và timestamp niêm
  yết hợp lệ. Timestamp onboard nằm trong identity để nhận ra trường hợp
  niêm yết lại dù tên symbol giống nhau. Không coi USDC, coin-margined,
  futures đáo hạn, TradFi perps hay dữ liệu Demo là cùng hợp đồng.
- `InstrumentRules` chứa Decimal bất biến gồm tick và biên giá, bước/số lượng
  min/max của LOT_SIZE, bước/số lượng min/max riêng của MARKET_LOT_SIZE và
  MIN_NOTIONAL theo USDT. Không dùng pricePrecision thay tick hoặc
  quantityPrecision thay step. Hàm kiểm tra nhận giá trị thập phân chính xác.
  Khi kiểm lệnh LIMIT, kiểm khoảng giá và lưới bước
  `(price - minPrice) % tickSize == 0`; LOT_SIZE tương tự với gốc minQty.
  Với lệnh giả định MARKET chỉ dùng MARKET_LOT_SIZE và mark cho min-notional.
  Mark không phải một giá đặt lệnh nên không bị ép theo tick.
- Từ chối metadata thiếu/nhân đôi filter, symbol mâu thuẫn, số âm/vô hạn/không
  hữu hạn, giới hạn ngược, bước 0 hoặc filter không hỗ trợ. Quy tắc bảo thủ:
  minPrice 0 được chấp nhận (giới hạn dưới tắt), nhưng không tự suy diễn
  ý nghĩa bước hoặc giới hạn trên bằng 0.
- `identity_version` và `rules_version` là SHA-256 của cấu trúc JSON canonical
  có schema v1. Digest quy tắc gồm identity, deliveryDate, trạng thái và **tập
  quy tắc tĩnh đang mô hình hóa** ở trên. Không chứa giờ quan sát hoặc thứ tự
  trường JSON; thay đổi niêm yết, dữ liệu contract hay quy tắc được mô hình hóa
  sẽ được phát hiện qua `require_same_instrument`/`require_same_rules`.
  Digest phát hiện thay đổi nội dung, **không xác thực chữ ký hoặc nguồn file**
  người dùng tự cung cấp. Metadata lưu ngoài tiến trình chỉ là dữ liệu báo cáo,
  không phải hồ sơ chống giả mạo.

## Đã kiểm thực tế và giới hạn

Ngày 28/12/2026, API công khai `exchangeInfo` trả HTTP 200 (không khóa).
`fetch_instrument()` của module nhận được:

| Hợp đồng | Tick | Bước LOT | Min LOT | Bước MARKET | Min MARKET | Min notional |
|---|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 0.1 | 0.001 | 0.001 | 0.001 | 0.001 | 50 USDT |
| ETHUSDT | 0.01 | 0.001 | 0.001 | 0.001 | 0.001 | 20 USDT |

Bảng này mô tả **quan sát tại thời điểm kiểm**, không phải thông số cố định.
Không thể lấy metadata hiện tại rồi suy ra quy tắc hiệu lực tại mọi nến
lịch sử. Việc hỗ trợ các trường trên không đủ để đảm bảo lệnh hợp lệ trong
thực tế: chưa bao phủ PERCENT_PRICE, price protection, kiểm soát vị thế,
maintenance-margin tiers, đòn bẩy tài khoản, dynamic restrictions, độ trễ,
khối lượng tại sổ lệnh và phí riêng. Có thể truyền snapshot vào [hàm ước tính
khớp lệnh từ sổ lệnh](ORDERBOOK.md#optional-usd-m-market-rules) để kiểm quy tắc
MARKET và bật làm tròn số lượng xuống. Engine paper theo nến vẫn chạy độc lập.
Không coi kiểm cú pháp/static filters là bằng chứng
khớp lệnh; không có bảo đảm lợi nhuận hay an toàn khi dùng tiền thật.

Nguồn: [Binance Exchange Information](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data),
[USDⓈ-M Public Endpoints/Filter Definitions](https://developers.binance.com/zh-CN/docs/products/derivatives-trading-usds-futures/common-definition).

Kiểm thử không cần mạng:

```console
python -m unittest discover -s tests -p test_instruments.py -v
```
