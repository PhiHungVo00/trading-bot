# Kiểm tra độc lập an toàn và độ tin cậy — 28/12/2026

**Phạm vi:** kiểm code và các tình huống có kiểm soát của ứng dụng mô phỏng. Không gọi API thị trường, không dùng tài khoản sàn, không thu thập khóa hoặc thực hiện lệnh thật, không mở listener ra ngoài loopback. Đây là kiểm tra hướng vào các lỗi quan trọng, không phải chứng nhận an toàn hay chứng minh sản phẩm sinh lợi.

## Phiên bản được xem

| PR | Phiên bản khi rà | Phạm vi |
|---|---|---|
| [#45](https://github.com/PhiHungVo00/trading-bot/pull/45) | `1989972caecb6726e2d9d4a7b70819f7f379d02e` | Controller ghép đôi, điều hướng, gọi API |
| [#48](https://github.com/PhiHungVo00/trading-bot/pull/48) | code cục bộ `b2c23c5b1e835fd86cce4b4900c36646daddaa11`; đối chiếu diff PR `e55cdcc225ac94a5f31410385961502afc2beec1` | News poller, trạng thái mới/cũ |
| [#44](https://github.com/PhiHungVo00/trading-bot/pull/44) | `b2620415011eba2a8d0d7aa21d02254666412993`, các hàm DNS/HTTP tương ứng trong checkout | Bộ thu RSS |
| [#39](https://github.com/PhiHungVo00/trading-bot/pull/39) | `2d357ed371b1f60712f95676c04d22a244330d62` | Adapter và bộ đánh giá bối cảnh |
| [#41](https://github.com/PhiHungVo00/trading-bot/pull/41) | trước vá `481baa70a282fe297d1b986a1e1210a34cc1f4b7` | Đọc snapshot và hiển thị bối cảnh |

Các PR còn mở/chờ duyệt tại thời điểm ghi; không coi đây là bản đã triển khai hoặc kiểm trên điện thoại vật lý. Đầu PR mới của chủ sở hữu có thể khác bản được rà.

## Kết quả chắc chắn quan sát được

- Controller: hơn 18 phép kiểm trực tiếp với HTTP cục bộ và một session giả lập mới. Không token → API riêng trả 401. Sau 6 mã ghép đôi sai trong 60 giây → 429; qua mốc thời gian cho phép, mã đúng dùng một lần xoay mã mới. Token hết hạn sau 8 giờ theo đồng hồ cấp phiên; logout thu hồi quyền đọc/đổi trạng thái ở các yêu cầu tiếp theo. Authorization lặp → 401; Host/Origin không hợp lệ → 403; Origin HTTPS riêng được cấu hình chính xác dùng được. POST thử route `/api/order` bị từ chối, phiên vẫn paused. Route sample công khai chỉ chứa dữ liệu synthetic, Cache-Control no-store.
- `paper_supervisor._cycle`: kiểm code xác nhận kiểm tra generation và commit sổ mô phỏng nằm trong khóa ghi DB điều khiển, tuần tự hóa pause với ghi sổ. Tạm dừng **quan sát** không đồng nghĩa đóng vị thế hoặc hủy intent đã lập; tài liệu cũng nêu giới hạn này. Không có cơ chế tự đặt lệnh tiền thật trong các API đã xem.
- Collector: endpoint HTTPS cố định, không theo redirect, kiểm TLS theo hostname nguồn, kết nối peer số đã kiểm, không dùng proxy/tài khoản/credential; cấm DTD/entity khai báo, có giới hạn byte XML/nút/cấp/số bản ghi. Dữ liệu nguồn được đưa vào UI bằng text nodes; không thực thi headline. Những kiểm tra này không loại trừ mọi sai lệch của dữ liệu do nguồn cung cấp.

## Vấn đề tái hiện và trạng thái sửa

### P1 — ảnh chụp cũ có thể được trình bày như lần thu vừa thành công

- Gốc: `tradebot/news_polling.py:NewsPolling.step` và `tradebot/paper_control.py:Handler.do_GET` route `/api/news` trước bản vá.
- Tái hiện bằng transport giả: tạo feed hợp lệ phát hành 301 giây trước; interval 300s, ngưỡng stale 600s; collector raise OSError trước atomic publish; gọi step. Qua HTTP paired hợp lệ: `/api/news/status` báo error tại 10:17:37 UTC nhưng `/api/news` trả ok cho ảnh chụp 10:12:36 UTC, age≈301s. Không đụng mạng ngoài.
- Hướng đúng: trạng thái từ lần thử mới hơn phải lấn trạng thái ảnh chụp cũ; giữ mốc cũ, hiển thị thất bại và đánh dấu stale/error; không gắn risk context thành công vào lần lỗi.
- Chủ sở hữu [#48](https://github.com/PhiHungVo00/trading-bot/pull/48) đã thêm `read_snapshot` và hồi quy HTTP overlay tại `d65015ba6755b61071a271559affaefd2815b112` (đối chiếu diff). Cần chạy lại trên tổ hợp release cuối, không coi việc có code sửa là kiểm chứng toàn hệ thống.

### P1 — ghép risk report từ phiên bản snapshot khác hoặc đã lỗi

- Gốc: `tradebot/market_news_ui.py:read_news/_risks` chỉ kiểm as_of tương đối với generated_at, thiếu binding chính xác và thiếu kiểm tra nguồn hiện tại.
- Tái hiện cục bộ: feed hiện tại source_status=error giữ item ID; report của snapshot 3 phút trước có as_of hiện tại, source_status=ok, input_sha256 sai và mức critical cho ID. Trước sửa trả feed error **nhưng** event_context ok và critical.
- Đã sửa trong [#41](https://github.com/PhiHungVo00/trading-bot/pull/41) head `3e6a1ef89547d4cccf312612229079af8565d7a8`: tính SHA-256 trực tiếp trên bytes đang đọc, khớp snapshot_generated_at của adapter #39, execution_authorized=false, nguồn effective ok, cutoff hợp lệ; stale/error/partial/mismatch không gắn risk; legacy không có binding là unverified. UI hiển thị lỗi lần poll mới hơn khi #48 cung cấp, badge synthetic không che lỗi.
- Đã kiểm 19 test mục tiêu, gồm HTTP thật với digest/mốc sai, nguồn degraded, JSON surrogate độc hại; Ruff/Bandit đạt. Chromium + axe-core VI/EN ở 320/390/1280 đạt các trạng thái đã thử. Đã đọc kết quả JSON thật từ adapter với collector fail và hai fixture synthetic, không gắn risk thật cho fixture. **Phải đưa head sửa này vào #45/#48 trước acceptance.** Digest là binding giữa hai file, không chứng thực publisher hoặc bảo vệ nếu tác nhân có quyền sửa cả hai file.

### P2 — địa chỉ DNS đặc biệt có thể lọt qua điều kiện is_global

- Gốc: `tradebot/official_news.py:public_address` trước hardening. Với getaddrinfo mock trả `64:ff9b::7f00:1` hoặc `64:ff9b::a00:1`, Python 3.12/3.13 cho is_global=True và is_reserved=True; hàm chấp nhận peer. Đây là prefix NAT64 có thể biểu diễn IPv4 loopback/private nếu mạng có tuyến phù hợp.
- Không truy cập địa chỉ này. TLS xác minh hostname nguồn vẫn chặn đọc phản hồi thông thường từ peer không tin cậy; **không chứng minh full SSRF**. Hướng đúng là chặn reserved, transition, mapped/scoped IPv6 theo chính sách.
- Diff [#44](https://github.com/PhiHungVo00/trading-bot/pull/44) head `6ce827415c9d60fa07021462058fe70be2b799f7` đã có điều kiện và kiểm thử DNS tương ứng; kiểm lại trong tổ hợp cuối.

### P1 độ tin cậy / P2 hardening — deadline đọc header/DNS không thật sự tổng thể

- Gốc: `official_news._read_response` trước hardening kiểm deadline sau khi getresponse hoàn thành; DNS getaddrinfo cũng có thể treo theo resolver.
- Tái hiện bằng **socketpair nội bộ**, không mạng: deadline 0,10s, socket timeout 0,13s, mảnh HTTP header đến mỗi 0,06s. getresponse không timeout riêng lẻ; hàm báo hết deadline sau 0,306s. Publisher chậm có thể giữ poller và transaction lâu hơn mức hứa.
- Diff [#44](https://github.com/PhiHungVo00/trading-bot/pull/44) head `6ce827415c9d60fa07021462058fe70be2b799f7` đã chuyển request nguồn cố định thành child process có deadline tổng và kill/reap. **Không coi #48 có bản sửa này cho tới khi đồng bộ collector head mới và kiểm lại.** Dùng nguồn cố định làm giảm khả năng khai thác; không suy diễn đã có tấn công thật.

### P2 — hai poller dùng chung news root có thể cùng vượt cooldown

- Gốc: `news_polling.NewsPolling` trước đây quản lý epoch/cooldown trong instance. Hai instance được khởi tạo trước snapshot đầu tiên, cùng root, cùng đồng hồ giả; cả hai step đều gọi transport giả ở cùng timestamp.
- Default port trùng sẽ ngăn trường hợp thường gặp, SQLite serialize archive nhưng không bảo đảm cooldown giữa các instance chạy port khác nhau hoặc CLI riêng. Không chứng minh có hành vi vi phạm rate-limit thật.
- Đã báo chủ sở hữu #48. Nên có lock sở hữu riêng cho news worker + thời điểm attempt persisted dưới lock hoặc tài liệu hóa chỉ cho một process chủ động. Chưa xác nhận hồi quy fix cho trường hợp nhiều process tại thời điểm viết.

## Điều kiện cần trước khi nói đã hoàn thiện

Đồng bộ các đầu PR đã sửa nêu trên vào controller cuối, chạy lại CI/E2E thật và các fixture của chủ sở hữu với chính cây code được bàn giao. Kiểm source unavailable, stale/mismatch, logout, pause, cùng news root, timeout và DNS mock. Không nới test để làm xanh. Không mở mạng/tài khoản thật để thay cho fixture. Lần thu công khai thực tế trước đó lỗi cả ba nguồn, 0 mục; đây không phải bằng chứng feed live đang hoạt động. UI art còn chờ duyệt riêng.
