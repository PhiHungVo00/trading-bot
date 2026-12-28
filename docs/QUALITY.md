# Chất lượng và tái lập kiểm thử

## Mốc đo và cổng CI

Tại commit main `397445305806689a9cdf881d880427c935451bb0`, trên Python
3.12, 196 test và 212 subtest đạt. Coverage.py 7.18.1 đo được:

| Chỉ số | Đã chạy / tổng | Mốc ban đầu | Cổng hiện tại |
|---|---:|---:|---:|
| Dòng lệnh có thể chạy (statement) | 2272 / 2524 | 90.02% | Báo cáo |
| Nhánh thực thi (branch arc) | 705 / 876 | 80.48% | ≥ 80% |
| Tổng statement + branch | 2977 / 3400 | 87.56% | ≥ 87% |
| Dòng lệnh thay đổi trong PR | Theo diff / JSON | Không có mốc trước đây | ≥ 80% |
| Nhánh phát sinh từ dòng thay đổi | Theo diff / JSON | Không có mốc trước đây | ≥ 75% |

Cổng tính theo số đếm chưa làm tròn, không dựa vào màu biểu tượng hoặc phần
trăm đã làm tròn. Không bỏ test nào. Các mức bao phủ phần mã thay đổi là cổng
khởi đầu theo quy trình QA, không phải kết quả đo hiện có cho mọi PR. PR chỉ
đổi tài liệu hoặc CI sẽ báo **N/A**, không được coi là 100% thay đổi có test.
Một mô-đun Python thay đổi nhưng thiếu báo cáo hoặc dòng loại trừ coverage mới
là lỗi cổng. Ngưỡng không nên hạ để gộp PR.

Các vùng cần tăng test trước: nhánh của demo order 66.36%, sổ futures 78.57%;
feed futures 93.18%. Mức coverage không chứng minh logic nghiệp vụ đúng.
Nên thêm ca timeout, hỏng DB, process kill/restart, lỗi cùng lúc, phản hồi
không xác định, thay đổi nguồn dữ liệu, và khớp lệnh mô phỏng gần ranh giới
giờ. Tất cả ca phải chạy không có tài khoản/khóa sàn. Tính toán chiến lược
phải có kiểm tra prefix/đột biến dữ liệu tương lai và độ nhạy warmup.

`paper-trading-ci` giữ nguyên ma trận Python 3.11/3.12/3.13, tên các job,
kiểm thử wheel cài ngoài thư mục dự án và Docker bằng vốn ảo. Python 3.12 chạy
toàn bộ test kèm đo branch; JSON lưu 7 ngày. Kết quả mô phỏng hoặc kiểm thử
sàn demo không phải lợi nhuận thật và không phải xác nhận bot đã được triển
khai.

## Kiểm tra smoke trên Windows

Job `windows-smoke` của `paper-trading-ci` chạy trên runner GitHub-hosted tiêu
chuẩn `windows-2025` (x64, miễn phí cho repo công khai) với Python 3.12. Job
build wheel từ mã nguồn của lần chạy, cài wheel vào môi trường ảo mới ngoài thư
mục dự án, rồi gọi `tradebot.exe` để kiểm tra CLI và dữ liệu demo đi kèm.

- Dashboard chỉ đọc chạy qua HTTP trên `127.0.0.1`. Smoke kiểm tra HTML, JSON,
  phản hồi HEAD, từ chối POST và từ chối Host ngoài loopback.
- Các tiến trình độc lập mở lại sổ SQLite. Chạy lại cùng nến tổng hợp giữ
  nguyên số khớp và vốn cuối kỳ. Kiểm tra cũng xác nhận trạng thái dừng còn
  sau khi khởi động lại và `watch` không ghi trùng khớp khi phát lại nến.
- Smoke chỉ dùng dữ liệu tổng hợp và HTTP loopback. Không cần khóa sàn hay
  tài khoản. Phạm vi Windows là wheel Python x64 trên 3.12; kiểm thử trình
  duyệt, installer và ứng dụng Android nằm ngoài phạm vi job này.

Sau khi cài các công cụ từ `requirements/ci.lock.txt`, có thể lặp lại trên
Windows PowerShell từ bản checkout sạch:

```powershell
python -m build --wheel --no-isolation
$wheel = Get-ChildItem -LiteralPath dist -File -Filter '*.whl'
python scripts/smoke_operational.py $wheel.FullName
```

## Khóa các công cụ phát triển

Runtime hiện không yêu cầu thư viện Python bên thứ ba. CI, kiểm thử và build
dùng `requirements/ci.lock.txt`; công cụ quét dùng
`requirements/security.lock.txt`. Mỗi file khóa có phiên bản chính xác, điều
kiện môi trường và SHA-256 của các wheel; cài đặt bắt buộc chế độ hash và
wheel-only. Build không tách môi trường giải phụ thuộc (`--no-isolation`) để
dùng đúng setuptools đã khóa. `pip check` kiểm phụ thuộc cài đặt;
`--no-index` khi cài project/wheel đã có tại máy bảo đảm không tải thêm gói.
Workflow security vẫn kiểm mức phụ thuộc mới nhất theo `pyproject.toml` và
kiểm thêm cả hai lock thực tế với pip-audit, xuất SBOM CycloneDX.

Khóa được tạo bằng uv 0.13.15. Để cập nhật có chủ đích, sửa direct
requirements trong `.in` nếu cần và cập nhật lock, xem diff và advisory trong
PR riêng; không tự nhận bản Dependabot chỉ vì số phiên bản lớn hơn:

```sh
uv pip compile --universal --python-version 3.11 --generate-hashes --only-binary=:all: requirements/ci.in -o requirements/ci.lock.txt
uv pip compile --universal --python-version 3.12 --generate-hashes --only-binary=:all: requirements/security.in -o requirements/security.lock.txt
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
python -m pip install --require-hashes --only-binary=:all: -r requirements/ci.lock.txt
python -m pip install --no-index --no-build-isolation '.[dev]'
python -m pip check
python -m pytest -q
python -m build --no-isolation
```

Để lặp lại kiểm tra coverage (chạy ở thư mục dự án; xóa file coverage tạm
sau khi dùng):

```sh
python -m coverage run --branch --source=tradebot -m pytest -q
python -m coverage report -m
python -m coverage json -o coverage.json
python scripts/coverage_gate.py coverage.json
# Nếu là PR: thêm --base SHA-của-commit-main-đích (40 ký tự hex).
```

Cài tool và build được kiểm soát, nhưng **chưa** cam kết mọi wheel giống từng
byte trên mọi máy: patch release Python, hệ điều hành, Docker base tag,
toolchain GitHub runner và pip bootstrap có thể thay đổi. CI đặt
`SOURCE_DATE_EPOCH` theo commit và `PYTHONHASHSEED=0` cho bước build. Docker
vẫn dùng tag 3.12; nếu pin digest, hãy dùng digest đã xác minh từ registry
chính thức, khóa minor 3.12, và kiểm lại trên máy thực. Không gộp đề xuất nhảy
lên Python 3.15 khi ma trận hiện chỉ tới 3.13. Các action mới trong workflow
được khóa bằng commit SHA đã xác minh; checkout không giữ Git credentials.
Không cần token có quyền ghi hay thông tin sàn.

## Học từ dự án trưởng thành

* [Freqtrade](https://github.com/freqtrade/freqtrade): kiểm tra
  [lookahead bias](https://www.freqtrade.io/en/stable/lookahead-analysis/),
  [warmup/recursive analysis](https://www.freqtrade.io/en/latest/recursive-analysis/)
  và [xuất kết quả backtest](https://www.freqtrade.io/en/stable/backtesting/).
  Nên lưu hash dữ liệu, commit, tham số, thời gian, kết quả chi tiết và các
  chi phí; giữ riêng backtest, paper và demo, không chọn lại tham số trên
  dữ liệu giữ lại ngoài mẫu.
* [Hummingbot](https://github.com/hummingbot/hummingbot) quy định
  [80% coverage phần thay đổi](https://github.com/hummingbot/hummingbot/blob/master/CONTRIBUTING.md),
  [mock kết nối](https://hummingbot.org/connectors/connectors/debug/) và theo
  dõi trạng thái lệnh qua
  [connector](https://hummingbot.org/connectors/connectors/build/).
  Giữ nguyên thiết kế không lưu API key của bot này, không thêm giao dịch
  tiền thật. Nâng cơ chế lưu dấu phục hồi không nhạy cảm trước một thao tác
  demo được duyệt để xử lý trường hợp tiến trình chết sau khi gửi.
* [NautilusTrader](https://github.com/nautechsystems/nautilus_trader):
  [reconciliation](https://nautilustrader.io/docs/latest/concepts/execution/reconciliation/),
  [thiết kế tái lập](https://nautilustrader.io/docs/latest/developer_guide/design_principles/)
  và [CI/supply chain](https://github.com/nautechsystems/nautilus_trader/blob/develop/.github/OVERVIEW.md).
  Hướng nên học: replay xác định, fail-closed khi chưa khớp trạng thái, test
  crash/restart, giới hạn bộ nhớ/đĩa và khóa/chứng thực toolchain. Không chép
  engine, không tăng hạ tầng/chi phí khi không cần.

Tác động tiềm ẩn: lộ key thật do người dùng nhầm; giả mạo feed; dữ liệu
thiếu/stale; khớp giả định không có thật; process chết giữa ghi dữ liệu;
sao dependency bị xâm nhập; kết quả nghiên cứu bị nhiễu hoặc chọn thiên lệch.
Biện pháp hiện tại ưu tiên không lưu key, endpoint demo cố định, không
chuyển hướng sang live, giao dịch demo giới hạn và xác nhận thủ công,
transaction/kiểm overlap, giới hạn đòn bẩy mô phỏng và fail-closed, kiểm
supply-chain. Những ca chưa kiểm không được ghi là đạt. Nên thẩm định độc
lập/phân tích các trạng thái bất thường trước bất kỳ chức năng mới nào.
