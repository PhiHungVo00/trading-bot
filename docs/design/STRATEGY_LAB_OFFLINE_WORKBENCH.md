# Thử kịch bản ngoại tuyến trong Strategy Lab

**Đề xuất thiết kế, chưa triển khai.** Người dùng muốn biết vì sao một giao dịch trông có lãi mà vẫn không nên thực hiện. Cho họ chạy hai ví dụ nhỏ ngay trong tab Lab, đổi góc nhìn và thấy khoản phí, lượng còn chờ hoặc rủi ro ở chặng kế tiếp. Không mở tài khoản, không tải dữ liệu thị trường, không bật chiến lược. Hai ví dụ **không đo tỷ lệ thắng**.

## Người dùng sẽ làm gì?

| Bước trong Lab | Thao tác → kết quả |
|---|---|
| 1. Mở **Thử kịch bản** / *Try a scenario* | Một mục sau phần chạy backtest hiện có, không thêm tab chính hay cửa sổ mới. Hai lựa chọn: “Xếp hàng chờ khớp” và “Đổi qua ba cặp spot”. Liền cạnh nút Chạy: **Dữ liệu giả lập · Không đặt lệnh**. Chưa bấm thì chưa chạy. |
| 2a. Chạy “Xếp hàng chờ khớp” | Lần lượt chọn “Cơ sở / Phí cao hơn / Hàng chờ dài hơn” trên **cùng** kết quả. Ví dụ gốc: khớp giả định 1,5/3 đơn vị, phần còn lại bị huỷ; định giá phần vị thế chưa đóng là −8,985 đơn vị tiền định giá, hoặc −9,075 khi tăng phí. Thêm hai đơn vị xếp trước thì khớp 0: hiện “Không khớp”, không tính là một lệnh thắng hay thua. |
| 2b. Chạy “Đổi qua ba cặp spot” | Xem 1.000 CASH → ALPHA → BETA → CASH. So sánh đồng thời chênh lệch **có điều kiện** +2,485511 CASH ở cơ sở và −6,479326288 CASH ở kịch bản bất lợi. Có thể mở từng chặng xem đồng còn cầm nếu dừng giữa chừng. Kết luận ví dụ này: “Không còn lãi khi tăng phí và làm xấu giá”. **Không có giao dịch nào được thực hiện**. |
| 3. Xem bằng chứng | Link nội bộ tới phần nghiên cứu hiện có. Tách “Kết quả ví dụ” khỏi “Bằng chứng thị trường”. Không tô màu thắng cho chênh lệch giả định, không tính số vòng thành số giao dịch. Không dùng nút “Bật bot” hay “Áp dụng”. |

## Tích hợp vào đâu?

Mốc đối chiếu: [main khi khảo sát](https://github.com/PhiHungVo00/trading-bot/tree/e3ca4a02fc8a11eababf4ba7f6b368d6d43bea6b). `tradebot/resources/strategy_lab.html` đã có backtest, mục tiêu và hồ sơ nghiên cứu; `tradebot/paper_control.py:create_control` ghép đường dẫn, kiểm Origin/Host và phiên ghép đôi, chia một suất chạy backtest. `tradebot/research_catalog.py` đã kiểm dữ liệu đóng gói trước khi trả báo cáo. **Không** sửa schema danh mục, ý nghĩa cổng đánh giá hay hành vi của tám báo cáo đang có chỉ để thêm hai ví dụ.

| Nguồn đã đọc (chưa phải tính năng GUI) | Cách dùng / điều kiện |
|---|---|
| [#76 maker](https://github.com/PhiHungVo00/trading-bot/pull/76) — `tradebot.maker_replay.replay(document)` | Dùng ba nhánh kết quả `base`, `cost_stress`, `queue_stress`; so khớp trường `filled_quantity`, `unfilled_quantity`, `marked_net_pnl` với hàm gốc. Không dùng OHLC làm bằng chứng khớp. |
| [#77 tam giác](https://github.com/PhiHungVo00/trading-bot/pull/77) — `tradebot.spot_triangle_paper.evaluate(packet)` | Dùng `nominal`, `adverse`, `verdict`, trạng thái từng chặng và `interruptions` nguyên nghĩa. Chặn ở chặng nào thì ghi chặng đó; không đổi phần tài sản còn lại ra CASH. |
| [#78 kiểm kê thử nghiệm](https://github.com/PhiHungVo00/trading-bot/pull/78) | Có thể thêm báo cáo **chỉ đọc**: bốn nhóm dùng lại hai bộ đầu vào; 76 ô, 20 ô không đóng giao dịch. Không cộng gộp ô hay tính tỷ lệ thắng đã hiệu chỉnh. Lấy từ `inventory()` hoặc bản kết quả kiểm digest, không hardcode số vào GUI. |
| [#75 tiếp nhận dữ liệu](https://github.com/PhiHungVo00/trading-bot/pull/75), [#74 chẩn đoán](https://github.com/PhiHungVo00/trading-bot/pull/74) | Giai đoạn riêng: chỉ hiển thị **bản tóm tắt chủ máy chủ động xuất**, lọc theo danh sách trường. Mặc định “Chưa có dữ liệu”; phân biệt ví dụ giả và đang chờ kiểm chứng độc lập. Không đọc sổ riêng, quét máy, chạy `doctor` hay nhận tệp trên trình duyệt. Không công bố tên người lưu giữ, ID tài liệu, thư mục, IP/cổng, phiên bản Python, mã ghép đôi hay token. |
| [#73 đối chiếu nguồn](https://github.com/PhiHungVo00/trading-bot/pull/73), [#80 CFTC](https://github.com/PhiHungVo00/trading-bot/pull/80) | Chưa cần cho hai kịch bản. CFTC là dữ liệu vị thế được công bố theo thời điểm, **không phải giá**. Không dùng ngày báo cáo làm giờ công bố, không bật lấy dữ liệu hay suy ra tín hiệu. |

## Hợp đồng v1 đề xuất

Chỉ bản Control đã ghép đôi công bố hai đường dẫn **mới**. Lab độc lập không tự mở API tương đương không xác thực; nếu không có khả năng này thì ẩn thao tác Chạy, vẫn cho dùng các chức năng cũ. Dùng cùng cơ chế ánh xạ URL và token của Lab. Không nhận URL, đường dẫn, tệp, bộ tham số tự do hay lệnh CLI.

- `GET /api/lab/scenarios`: trả `{schema:"paper.lab.scenarios.v1", scenarios:[{id, available, reason}]}`. Danh sách ID đóng: `maker_queue_v1`, `spot_triangle_v1`. `reason` chỉ là mã đã dịch, không phải lỗi hệ thống. Thiếu engine/tệp đúng phiên bản thì ghi không khả dụng; không thế bằng kết quả dựng sẵn.
- `POST /api/lab/scenarios/run`: toàn bộ body là `{"schema":"paper.lab.scenario-run.v1","id":"maker_queue_v1"}` hoặc ID tam giác. Mỗi hàm tính tất cả biến thể; đổi chế độ xem không chạy lại. Không thay đổi cài đặt bot. Fixture đóng gói chung trong wheel (hai tệp hiện ở `examples/` trên nhánh nghiên cứu, **không** có trong quy tắc package-data hiện tại). Khi build, so byte với bản duyệt; khi chạy, tra đúng ID trong manifest cố định, kiểm digest và schema, không tra từ tên đường dẫn trong request.
- Kết quả có `schema:"paper.lab.scenario-result.v1"`, `id`, `evidence:"synthetic"`, `fixtureSha256`, `winRate:null`, `actualFills:0` và `result` phân biệt theo ID. Số tiền/số lượng là chuỗi thập phân hữu hạn, giữ dấu và đơn vị; chỉ nội địa hóa khi hiển thị.
  - Maker: `result` gồm đúng ba ca; mỗi ca có trạng thái, khối lượng mô phỏng đã/chưa khớp và lãi/lỗ đang định giá bằng đồng định giá. Không trình bày như lãi đã chốt.
  - Tam giác: `result` gồm vốn, đơn vị, ba chặng, danh sách chặng đã qua, tình huống gián đoạn và verdict. Mỗi ca `conditional_completion|blocked`: chỉ hiện chênh lệch khi có; chặn thì hiện nguyên nhân đã dịch, **không thay giá trị thiếu bằng 0**.
  - Không dùng endpoint này làm nguồn cho sổ lệnh, bảng xếp hạng, mục tiêu 90% hay bot nền. Không lưu lịch sử chạy. Refresh xóa kết quả; mất phiên thì xóa cả số liệu cũ.
- Bảo vệ: giữ bind loopback, Host/Origin và bearer của Control (Android chỉ qua kênh ghép đôi đã hỗ trợ; không tự mở LAN/proxy). Kiểm từ chối truy cập trái phiên; không CORS mở. API không cache. POST đúng một JSON ≤512 byte; từ chối trường thừa/trùng, ID lạ, kiểu sai, dữ liệu lồng, token trong URL. Lỗi an toàn: 400 dữ liệu sai, 401 hết phiên, 403 sai nguồn, 413 quá lớn, 415 sai kiểu, 429 đang chạy, 503 ví dụ không sẵn sàng.
- Giới hạn thực thi: không shell/tiến trình tải dữ liệu; fixture từ gói ≤32 KiB/ID, maker ≤64 khung và ≤16 mức mỗi phía mỗi khung, tam giác đúng ba sổ. Dùng một suất chạy chung với backtest, không hàng đợi; phản hồi ≤32 KiB, không trả tape/log. Đặt hạn xử lý 2 giây, dựa trên đồng hồ đơn điệu và giới hạn vòng lặp đã kiểm trước, không dựa vào timeout HTTP ở client. Kiểm luôn việc trả suất chạy khi lỗi/hết hạn. Khi chưa chứng minh được giới hạn thì chưa mở endpoint.
- Phần trạng thái chỉ đọc về sau có schema riêng: trạng thái bằng chứng `unavailable|synthetic_fixture_only|development_only|pending_external_custody_review`; chẩn đoán `unknown|available|unavailable` chỉ cho trạng thái ứng dụng cần hiển thị. Không có trạng thái “đã xác thực độc lập” suy từ biên nhận. Không gắn dữ liệu mới vào #62, không chạy đánh giá holdout từ UI.

## Nghiệm thu và thứ tự giao việc

1. **Engine và dữ liệu mẫu:** duyệt riêng #76 và #77 bằng CI của đúng đầu nhánh. Adapter nào chưa có nguồn đã duyệt thì giữ ngoài main; có thể xếp chồng một PR/adapter để review, ghi rõ base, không sao chép code engine. Kiểm fixture từ wheel trong thư mục trống không có checkout, tắt truy cập mạng.
2. **Adapter + API:** so từng con số với Python gốc trên fixture. Kiểm gói thiếu/sai digest, maker không khớp, tam giác lỗ khi stress, thiếu thanh khoản và giờ báo giá không hợp lệ. Kiểm body sai, hết phiên, hai lượt chạy đồng thời, lỗi trả suất, giới hạn tài nguyên; không request ra ngoài, không đụng SQLite, supervisor, polling tin hay lịch sử. Giữ nguyên kiểm thử hiện tại.
3. **Giao diện, có thể làm song song trên hợp đồng:** dùng token màu, font, nút của Sương Mai; không thêm ảnh. Web/Windows và Android: 320/390/1280 px, VI/EN, sáng/tối, reduced motion, bàn phím/đọc màn hình. Chọn ví dụ → chạy → so trạng thái → xem nguyên nhân → đóng → hết phiên. Vùng bấm ≥44 px, thông báo trạng thái bằng chữ, focus giữ nguyên khi đổi ca, không tràn ngang, không có tab thứ sáu. Kiểm E2E trên wheel + portable + APK/emulator, phân biệt máy thật và mô phỏng.
4. **Sau hai kịch bản:** #78 độc lập; #74/#75 chỉ sau khi có bản tóm tắt bỏ dữ liệu nhận dạng và bài kiểm quyền riêng tư riêng. #73/#80 không chặn bản đầu và không được tự kích hoạt. Ghi sổ tay và quay luồng chạy thật VI sau khi có ứng dụng kiểm thử; không dùng ảnh dựng để báo đã giao.

Đây là tiêu chí cho các PR triển khai tiếp theo, không phải kết quả nghiệm thu phần mềm hay bằng chứng lợi nhuận.
