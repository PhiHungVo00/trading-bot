# Chốt mục tiêu 90% tỷ lệ thắng quan sát — chỉ nghiên cứu giấy

Đây là **mục tiêu kiểm định thực nghiệm**, không hứa tỷ lệ thắng 90% tương
lai, lãi liên tục hoặc tăng tài khoản theo cấp số nhân. Không tự mở lệnh,
không lưu credential, không tự đổi cấu hình bot. Gate mới độc lập với
engine vận hành và gate cũ.

## Giao thức khóa trước khi mới có dữ liệu

1. Đăng ký đúng **một** quy tắc hiện có, khung, cặp, mốc bắt đầu và
   kết thúc UTC cố định, phí/trượt giá, vốn và allocation trước mốc mở
   giai đoạn quan sát. Không dò tham số trên tập này. Hỗ trợ prospective
   sau lúc đăng ký, chưa dùng dữ liệu lịch sử gắn nhãn unseen tự khai.
   Ít nhất 30 ngày, warmup 30 nến trước kỳ, không cắt phiên khi thắng/
   thua cho đẹp. Tất cả fills được giữ. Tập phải có trade + mark và funding
   theo quy định dataset; source venue chỉ là khai báo.
2. SQLite append-only theo CLI giữ hash manifest, gate protocol/engine,
   thời điểm đăng ký, cửa sổ, trạng thái đã dùng và evidence hash. Cửa sổ
   prospective không được chồng lấn cùng symbol trong sổ, kể cả khác
   timeframe. Mỗi plan chỉ được thực thi một lần; kiểm cú pháp và phạm vi
   input trước khi tiêu thụ lần chạy, rồi khóa trước mô phỏng. Nếu mô
   phỏng lỗi, bản ghi đã dùng không được thử lại với chính cửa sổ đó.
   Đồng hồ máy và SQLite có thể bị người quản lý thay đổi; hash không
   xác thực origin hay bằng chứng thời điểm công bố. Kết quả đẹp tối đa là
   **chờ người độc lập xác minh nguồn dữ liệu, thời điểm đăng ký và chưa dùng
   tập**; chương trình không tự đóng dấu xác thực hay duyệt cấu hình.
3. Chạy cùng quy tắc trên **cả phí cơ sở lẫn phí/trượt giá gấp đôi**, cùng
   market, warmup, timestamps, vốn, allocation và funding. Phí/trượt giá giả
   định mỗi chân tối thiểu 5 bps, phải khai rõ; stress 10 bps trở lên.
   Không coi đây là mức phí/spread/depth thực tế của venue. Khớp
   strictly-next-open sau quan sát nến đóng, không optimistic fill.
4. Mỗi mức chi phí phải có **≥100 vị thế đóng không phải đóng ép cuối kỳ**.
   Cuối kỳ buộc thanh toán vị thế còn mở với phí/trượt giá; tính cả vị
   thế terminal vào P&L và tỷ lệ thắng. Không bỏ lệnh lỗ, hòa, thanh lý,
   hoặc lệnh giữ chưa đóng. Win = net P&L > 0; mẫu số là mọi vị thế đóng
   kể cả hòa. Không giao dịch = null. Không đếm legs/fills thành lệnh thắng.
5. Cả hai mức chi phí cần **win rate quan sát ≥ 0,90**, total return > 0,
   net expectancy > 0. Wilson lower một phía 95% theo mô hình IID, chuẩn
   tham chiếu **≥ 0,85** (khác tỷ lệ thắng quan sát, không phải bảo đảm).
   Vì giao dịch phụ thuộc nối tiếp, lấy mẫu lại block 5 và 10 vị thế,
   1000 lần, seed 90; phân vị 5% win rate ≥ 0,80 và mean net P&L > 0 ở cả
   hai block. Đây là conditional scenario sensitivity, không phải
   confidence bound hợp lệ cho biến động thời gian, không dự báo xác suất
   tương lai. Không tính nếu không đạt 100 vị thế đóng không-terminal.
6. Mỗi mức chi phí phải max sampled drawdown ≤10%; không thanh lý, không
   halt. Chỉ một vị thế, leverage 1x, allocation mở vị thế ≤10% cash
   (gồm phí), không martingale/pyramiding/grid averaging, không nạp vốn
   giữa kỳ. Chặn sampled proxy gross mark/equity >20%; proxy dùng lượng
   vị thế mang qua hoặc mở trong bar, mark high chia min equity sampled
   trước/sau bar, không phải exposure chính xác trong bar hay cam kết
   trần lỗ. Nếu không xác định được exposure, không pass. Báo no-entry
   bars/flat bars và bar có phơi nhiễm; guard coverage ≥10% bar phơi nhiễm
   (ngưỡng thận trọng kỹ thuật, không phải yêu cầu tối ưu giao dịch).
7. Mọi báo cáo #55 (exit), #56 (entry), #58 (diagnostics) đã xem chỉ audit
   mô tả, không thử lại như một holdout. Báo cáo tổng hợp không chứng minh
   raw ledger, chi phí hay provenance. Dù summary thắng ≥90%, vẫn bị
   chặn vì lịch sử đã xem và thiếu prospective evidence. Không chọn ca
   tốt nhất, không chuyển từ gate giấy sang live.

Các ngưỡng trên là tiêu chí thận trọng chọn trước, không phải chứng minh
thống kê đủ mạnh. 90/100 thắng là đúng mục tiêu điểm nhưng Wilson
lower một phía khoảng 83,96%, dưới guard 85%; 9/10 không đủ mẫu. Kết
quả 90/100 còn có thể net âm nếu trung bình thua lớn. Tập đủ 100 lệnh
vẫn không bảo đảm độ độc lập, ổn định qua regime hoặc có lợi thế dài hạn.

Nguồn: [NIST: Wilson score, one-sided interval](https://itl.nist.gov/div898/handbook/prc/section2/prc241.htm)
mô tả thay z hai phía bằng z một phía; [Politis, block bootstrap thời gian](https://projecteuclid.org/journals/statistical-science/volume-18/issue-2/The-Impact-of-Bootstrap-Methods-on-Time-Series-Analysis/10.1214/ss/1063994977.full)
nhấn mạnh phụ thuộc; [Bailey et al., backtest overfitting](https://escholarship.org/uc/item/4w1110bb).
[CFTC: cảnh báo tuyên bố bot AI có tỷ lệ thắng hay lợi nhuận bảo đảm](https://www.cftc.gov/LearnAndProtect/AdvisoriesAndArticles/SITradingBots.html).
Các nguồn không chứng minh ngưỡng thực nghiệm cho crypto trên một venue.

## CLI sử dụng

Dùng một sổ nghiên cứu cục bộ duy nhất, lưu plan và output riêng. Chọn
khoảng UTC **trong tương lai** trước khi quan sát, ví dụ cấu trúc sau
(đổi ngày trước khi đăng ký nếu ví dụ đã qua; sau đăng ký không sửa):

```json
{
  "schema": 1, "strategy": "sma-8-24", "symbol": "BTCUSDT", "interval": "1h",
  "start": "2027-02-01T00:00:00Z", "end": "2027-03-03T00:00:00Z",
  "initial_cash": 10000, "allocation": 0.10, "fee_bps": 5, "slippage_bps": 5
}
```

```sh
python -m tradebot.winrate90_gate freeze --ledger run/research90.sqlite --manifest run/plan90.json
# Sau khi kỳ đã kết thúc: file tương thích exact horizon + 30 nến warmup.
python -m tradebot.winrate90_gate evaluate --ledger run/research90.sqlite \
  --plan-id PLAN_ID_TRONG_KET_QUA --dataset run/prospective.json
```

Chỉ các quy tắc đã định nghĩa cố định SMA 8/24, trend-8, trend-20,
reversal-5 được chạy; phiên bản classifier/exit mới phải được review và
bổ sung riêng trước đăng ký, không dùng code tự khai hay parameter grid.
Mã không thu thập dữ liệu. Khi xác thực provenance ngoài chương trình, một
người độc lập cần đối chiếu bản đăng ký (đã công bố trước kỳ, giờ xác thực,
hash mã/plan), nguồn và timestamps/funding, history của các lần thử kể cả
không đạt. Ứng viên pass kỹ thuật vẫn không được auto-accept; program không
cấp duyệt, không chứng minh đã kiểm independently. Không dùng synthetic/
custom hoặc dữ liệu tùy chỉnh để kết luận thị trường.

## Audit thực tế năm báo cáo lịch sử

Dùng CLI audit đọc các JSON đã sinh từ #55, #56, #58, bao gồm cả ca âm/hòa,
không rerun hoặc retune mô hình. Tổng **234/234 chặn, 0 pass**; 232/234
không đạt 90% quan sát, 189/234 có dưới 100 vị thế đóng ngay cả trước khi
kiểm nonterminal. Hai dòng đạt tỷ lệ điểm là cùng ca long-only tháng 12
với hai mức phí, mỗi dòng chỉ có **1/1 vị thế**, không phải 100 quan sát.
Không được dùng để chốt 90%, cả 234 thiếu prospective evidence.

| Nguồn | Số dòng đã audit | Pass | Bị chặn |
|---|---:|---:|---:|
| [#55 exit](https://github.com/PhiHungVo00/trading-bot/pull/55) | 16 | 0 | 16 |
| [#56 entry](https://github.com/PhiHungVo00/trading-bot/pull/56) | 20 | 0 | 20 |
| [#58 diagnostics](https://github.com/PhiHungVo00/trading-bot/pull/58), gồm 2 cash và 16 benchmark | 198 | 0 | 198 |

[Các dòng thực chứng + lý do chặn](research/winrate90/historical-audit.csv);
[tóm tắt từng báo cáo, raw SHA-256 và số lần từng lý do](research/winrate90/historical-audit-summary.json).
CSV không chứa dữ liệu nến gốc hoặc thông tin tài khoản; ô trống là null.
SHA-256 JSON gốc audit: `52412463b7b6533f1ce7515d3478aff41880302305bc440e317f3e4277ed98e9`.
CLI tái hiện:

```sh
python -m tradebot.winrate90_gate audit --report exit-1h.json --report exit-4h.json \
  --report entry.json --report diagnostics-1h.json --report diagnostics-4h.json
```

Số liệu kiểm tra chỉ là summary lịch sử. Không suy diễn raw ledger, horizon
độc lập, forced positions, block sensitivity hay cost replay proof từ
summary. Không có kết quả prospective đạt gate hiện nay.
