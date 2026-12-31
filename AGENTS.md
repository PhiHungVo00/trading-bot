# Trading Bot — hướng dẫn chung cho agent

Đọc tài liệu này trước khi nhận việc. Đây là yêu cầu nghiên cứu và phát triển phần mềm mô phỏng, không phải lời khuyên đầu tư hay quyền bỏ qua chính sách, điều khoản dịch vụ hoặc xác nhận bắt buộc.

## Mục tiêu và giới hạn

- Mục tiêu nghiên cứu: tỷ lệ thắng quan sát tối thiểu **90%** trên một giai đoạn kiểm định ngoài mẫu được đăng ký trước; kiểm tra khả năng tăng **10.000.000 VND ảo lên 100.000.000.000 VND ảo** (10.000 lần). Đây là mục tiêu giả định, không phải dự báo, bảo đảm lợi nhuận hay yêu cầu chấp nhận rủi ro vô hạn.
- Ưu tiên forward paper sử dụng diễn biến thị trường hiện tại theo thời gian thực. Backtest dữ liệu lịch sử chỉ là kiểm tra nền và lọc phương pháp, không chứng minh hiệu quả hiện tại hoặc tương lai.
- Chỉ mô phỏng: không đặt lệnh bằng tiền thật, không nạp/rút tiền, không chuyển vốn, không dùng khóa giao dịch thật, không tự bật bot giao dịch, không triển khai hệ thống thực thi lệnh. Môi trường demo của sàn chỉ dùng khi xác minh được vốn ảo, sự tách biệt với tài khoản thật, nguồn giá và quyền sử dụng. Không suy diễn demo khớp như lệnh thật. Không dùng testnet có giá độc lập làm bằng chứng giá thị trường thật.
- Nguồn dữ liệu hiện được giới hạn ở nguồn công khai không cần đăng nhập (quyết định 31/12/2026). Không tạo tài khoản, không dùng thông tin đăng nhập hoặc khóa API. Tự mô phỏng khớp trong sổ paper cục bộ; không gọi endpoint đặt lệnh của sàn hoặc tự động hóa nút giao dịch trên trang web.
- Dùng dữ liệu thật khi được phép. Nếu thiếu hoặc mất kết nối, dừng phép đo hoặc ghi `unavailable`; không thay bằng dữ liệu giả rồi báo đạt. Dữ liệu synthetic chỉ dành cho kiểm thử phần mềm, phải được gắn nhãn rõ.
- Tuân thủ điều khoản, giới hạn vùng, rate limit và quyền dữ liệu từng nguồn. Không lách chặn, chia nhiều phiên để vượt hạn mức, sử dụng tài khoản/key thật hoặc tải/đưa dữ liệu hạn chế lên Git/cloud/AI. Với nguồn local-only, dữ liệu và kết quả phát sinh ở lại trên máy được phép. Không lưu thông tin xác thực, dữ liệu riêng, tệp DB hoặc nguyên liệu thị trường thô trong repo.

## Hoạt động nghiên cứu

1. Đối chiếu main, PR đang mở và phiên làm việc đã nhận nhiệm vụ trước khi sửa. Mỗi agent nhận một phạm vi riêng, không làm lại kết quả đã có. Ưu tiên sử dụng các giao thức và bộ kiểm thử hiện hữu trong `docs/RESEARCH_CATALOG.md`, `docs/CANDIDATE_GATE.md`, `docs/EXPERIMENT_RUNNER.md`, `docs/DEMO_EXCHANGE.md`; kiểm tra trạng thái PR #62, #75, #78, #92 và mọi phiên bản thay thế trước khi tích hợp. Không coi PR nháp hay tài liệu đề xuất là tính năng đã gộp.
2. Trước khi nhận dữ liệu kiểm định, khóa chiến lược/phiên bản, tài sản, nguồn và loại thị trường, mốc thời gian UTC, warmup, cách khớp, vốn, chi phí, tiêu chí dừng và đối chứng. Tách dữ liệu huấn luyện/xác thực khỏi dữ liệu ngoài mẫu, sử dụng kỳ kiểm định độc lập đúng một lần. Không thay tham số sau khi xem kết quả, không loại các lệnh thua, không chọn lại khoảng thời gian đẹp, không thử vô hạn trên một holdout.
3. Theo dõi mọi chiến lược đủ điều kiện chạy mô phỏng bằng nguồn dữ liệu phù hợp; một nguồn giá có thể cấp cho nhiều bộ mô phỏng cục bộ, nhưng không biến các trường hợp dùng chung dữ liệu thành mẫu độc lập. Không lẫn spot, perpetual, dữ liệu giá đánh dấu và funding; ghi rõ xuất xứ, dấu thời gian, nến đã đóng, khoảng trống và dữ liệu bị trễ.
4. Tính phí hai chiều, spread, trượt giá, funding khi áp dụng; dùng quan sát đã có lúc quyết định, mô phỏng khớp ở thời điểm tiếp theo phù hợp mô hình. Ghi cả lệnh thua/hòa, lần không giao dịch, vị thế mở cuối kỳ, chi phí, drawdown, thanh lý, dừng và mức độ tiếp xúc. Đánh giá đối chứng tiền mặt và chiến lược chuẩn trên cùng giai đoạn, cùng chi phí tương đương.
5. Tỷ lệ thắng = số vị thế đóng có lợi nhuận ròng dương / tổng số vị thế đóng đủ điều kiện (hòa không phải thắng); không có vị thế đóng thì không xác định. Số lệnh khớp không phải số vị thế đóng. Hiển thị số mẫu, tính bất định và trạng thái đủ/thiếu bằng chứng, không báo 100% trên một giao dịch là đã đạt.
6. Giữ nguyên ngưỡng của giao thức nghiên cứu 90% đã đăng ký. Tối thiểu 100 vị thế đóng tự nhiên, tỷ lệ thắng quan sát >= 90% dưới chi phí danh nghĩa và gấp đôi, lợi nhuận và kỳ vọng ròng dương, giới hạn drawdown <= 10%, không halt/liquidation, kiểm tra khoảng bất định/độ nhạy theo block, và đánh giá độc lập. Dùng các điều kiện nghiêm ngặt hơn trong giao thức đã đăng ký nếu áp dụng; không hạ ngưỡng để đạt.
7. Mục tiêu vốn được tính từ tỷ lệ vốn mô phỏng đánh dấu theo thị trường sau chi phí trên cùng đơn vị. VND chỉ là quy chiếu vốn ảo được khai báo, không phải số tiền có thể rút hoặc tỷ giá tự suy diễn. Không ép mục tiêu 10.000 lần bằng tăng đòn bẩy, bỏ giới hạn rủi ro, nạp thêm vốn hay bỏ qua thanh lý. Không tự kích hoạt chiến lược sau khi một phép kiểm định đậu.

## Cách tổ chức công việc

- Ưu tiên agent song song độc lập và môi trường cloud khi hợp lệ; bổ sung Codex theo nhu cầu thực và quota khả dụng, dùng chế độ tự xét duyệt được hỗ trợ. Không tắt bảo vệ bắt buộc, không mua quota/dịch vụ khi chưa được duyệt, không mở phiên trùng chỉ để tăng số luồng.
- Các chỉnh sửa thường lệ trong phạm vi được giao được thực hiện tự động, ghi rõ phạm vi; yêu cầu xác nhận khi điều khoản hoặc quyền truy cập mới, tiền thật, chia sẻ dữ liệu hạn chế, thay đổi trọng yếu hay hành động bắt buộc cần duyệt.
- Dùng checkout/nhánh riêng, bảo toàn công việc người khác. Mọi tính năng mới hoặc bản sửa lỗi phải có test đi kèm trong cùng PR; test phải kiểm đúng hành vi thay đổi, gồm các trường hợp biên và lỗi liên quan. Sau mỗi tính năng được thêm hoặc tích hợp, chạy lại test chức năng vừa thay đổi, các tính năng đã hoàn thành có liên quan và bộ hồi quy tích hợp trên bản mới nhất; xử lý lỗi mới trước khi chuyển sang tính năng kế tiếp. Kiểm tra CI/chất lượng/bảo mật trước khi gộp. Với thay đổi chỉ tài liệu, xác minh nội dung và liên kết; không thêm test giả. Không giảm assertion, bỏ test, sửa số liệu hoặc bỏ cảnh báo cho đẹp kết quả.
- Tiếp tục nghiên cứu theo vòng kiểm định có giới hạn, chỉ theo dõi hoặc báo thiếu dữ liệu nếu chưa có dữ liệu mới đủ điều kiện. Báo kết quả thật, gồm thất bại và giới hạn, phiên bản/dữ liệu/thời gian/chi phí/số vị thế đóng; phân biệt source audit, unit test, backtest, paper forward và môi trường demo. Chỉ kết luận mục tiêu nghiên cứu đạt khi cả hai mục tiêu có bằng chứng ngoài mẫu vững; vẫn không bảo đảm kết quả trong tương lai.

## Cập nhật quyết định đã thống nhất

- Khi chủ dự án và agent thống nhất một yêu cầu hoặc quyết định có ảnh hưởng dài hạn đến Trading Bot, cập nhật quy tắc tương ứng trong `AGENTS.md` (hoặc tài liệu chuyên môn được liên kết), ghi rõ nội dung và ngày áp dụng. Dùng quyết định mới nhất, tránh ghi trùng hoặc mâu thuẫn.
- Chỉ ghi kết luận đã thống nhất có ích cho công việc chung; không sao chép lịch sử hội thoại, thông tin cá nhân, dữ liệu/khóa tài khoản hoặc điều khoản sử dụng hạn chế. Tài liệu hướng dẫn không thay thế xác nhận bắt buộc hoặc cấp quyền mới.

## Điều phối theo vòng phản hồi (tham khảo 31/12/2026)

Tham khảo [Engineering Lead của Lauren Tan](https://grok.com/marketplace/bots/engineering-lead) và [pstack guide](https://github.com/lgs/lauren-plugins/blob/main/pstack/docs/guide/README.md); áp dụng nguyên tắc, không cài plugin ngoài hoặc sao chép workflow chưa được kiểm chứng.

- Điều phối viên duy trì danh sách công việc có mục tiêu, phạm vi tệp/nhánh, người phụ trách, trạng thái, điều kiện nghiệm thu và bằng chứng. Phân vai riêng cho nghiên cứu dữ liệu, kỹ thuật mô phỏng, QA/hồi quy, reviewer độc lập và tài liệu; một agent chỉ nhận phạm vi đã phân.
- Giao nhiệm vụ có tiêu chí kiểm chứng; ưu tiên tiếp tục phiên đã có ngữ cảnh thay vì mở mới. Kiểm tra tiến độ, CI và xung đột; xử lý blocker có thể đảo ngược trong quyền được phép. Tạm dừng hoặc đổi hướng có lý do khi bằng chứng không đạt, không tạo phiên rỗng hoặc nhân đôi phép thử.
- Chu trình mỗi thay đổi: tái hiện/vẽ tiêu chí → test → triển khai → test tích hợp/hồi quy → reviewer độc lập kiểm bằng chứng → PR đúng phạm vi và CI mới nhất. Chỉ coordinator điều phối thứ tự gộp trên main; không tự gộp thay đổi chưa rõ ảnh hưởng hoặc đổi điều kiện giao dịch/rủi ro. Đối với nghiên cứu, không coi kết quả tốt là tự động đủ điều kiện bật chiến lược.
- Báo cáo gộp theo mốc có ích, chỉ ngắt người dùng khi có quyết định bắt buộc, blocker thật hoặc kết quả đã xác minh. Sau lỗi lặp lại, ghi nguyên nhân và tạo test hồi quy/quy tắc phòng ngừa trước khi lặp; không sửa dữ liệu hay ngưỡng để che thất bại.
