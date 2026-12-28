# Cấu hình thí nghiệm offline

Để dùng cấu hình này chạy phát lại hoặc bot giấy futures, xem [hướng dẫn chạy theo manifest](EXPERIMENT_RUNNER.md).

Dùng Python 3.11 trở lên tại thư mục repo. CLI trả JSON ra stdout để có thể lưu cùng kết quả nghiên cứu.

```sh
python -m tradebot.experiment_config list
python -m tradebot.experiment_config validate examples/experiment_config.json
```

`list` liệt kê các chiến lược được đăng ký, phiên bản, ngữ nghĩa tín hiệu, tham số mặc định và số nến tối thiểu với các tham số đó. `validate` đọc một file JSON UTF-8 và trả cấu hình đã điền mặc định, `minimum_warmup_bars` và `fingerprint`. Dữ liệu sai định dạng hoặc sai schema làm CLI thoát với mã 2 và ghi lỗi ra stderr. Hai lệnh hoạt động offline. Các lệnh hiện hành vẫn dùng cú pháp `python -m tradebot`.

## Schema phiên bản 1

- Cấp gốc yêu cầu `schema_version` bằng số nguyên `1`, `signal_semantics` và đối tượng `strategy`. `warmup_bars` là số nguyên tùy chọn.
- `signal_semantics` phải là `spot-event` hoặc `futures-target` và khớp với chiến lược. Trong spot, `+1` đề nghị mua khi đang đứng ngoài, `-1` đề nghị thoát vị thế long và `0` giữ nguyên. Trong futures, `+1` đặt mục tiêu long, `-1` đặt mục tiêu short và `0` đặt mục tiêu đứng ngoài.
- `strategy` yêu cầu `name` và `version`. Registry hiện hỗ trợ phiên bản chiến lược `1` cho mỗi tên. `parameters` là đối tượng tùy chọn. Nếu thiếu một tham số thì dùng mặc định của phiên bản đó.
- `warmup_bars` là số nến đã đóng ít nhất cần có trước khi dùng tín hiệu. Mặc định là mức tối thiểu tính theo tham số đã chọn. Có thể đặt lớn hơn để dùng cùng một mốc bắt đầu giữa nhiều thí nghiệm.
- Schema từ chối trường lạ hoặc trùng ở mọi cấp, kể cả trường cấu hình giao dịch live và xác thực. Tên và phiên bản chỉ chọn được chiến lược trong registry cố định của repo.

| Ngữ nghĩa | Chiến lược | Tham số mặc định | Số nến tối thiểu |
| --- | --- | --- | --- |
| `spot-event` | `buy-and-hold` | — | 1 |
| `spot-event` | `sma` | `fast=5`, `slow=20` | `slow + 1` |
| `spot-event` | `rsi` | `period=14`, `oversold=30`, `overbought=70` | `period + 2` |
| `futures-target` | `trend` | `fast=8`, `slow=24` | `slow` |
| `futures-target` | `always-long`, `always-short`, `cash` | — | 1 |

Giá trị `fast`, `slow` và `period` là số nguyên dương. `sma` yêu cầu `fast < slow`. `trend` yêu cầu `fast < slow <= 10000`. Ngưỡng RSI là số hữu hạn thỏa `0 <= oversold < overbought <= 100`.

## Dùng từ Python

```python
from tradebot.experiment_config import load_config

config = load_config("examples/experiment_config.json")
strategy = config.build_spot_strategy()
print(config.fingerprint, config.warmup_bars)
```

Với cấu hình `futures-target`, dùng `build_futures_target()`. Trình chạy có trách nhiệm áp dụng `warmup_bars` khi chọn nến đầu tiên được phép phát tín hiệu. Nếu trì hoãn điểm kích hoạt `buy-and-hold`, có thể dùng `activation_signal(history)` của chiến lược tại đúng nến kích hoạt, rồi dùng `signal(history)` cho các nến tiếp theo.

Fingerprint là SHA-256 của JSON UTF-8 đã điền mặc định, sắp xếp khóa và bỏ khoảng trắng giữa các token. Cách xuống dòng, thứ tự khóa và cách viết số tương đương ở trường kiểu thực cho cùng fingerprint. Fingerprint chỉ định danh cấu hình chiến lược gồm phiên bản schema, kiểu tín hiệu, tên và phiên bản chiến lược, tham số và warmup. Khi lưu kết quả, hãy ghi riêng nguồn dữ liệu, giai đoạn và các giả định mô phỏng như vốn, phí và trượt giá.
