# Vua Cờ Bạc — bàn giao dự án ngày 28/12/2026

**Mốc kiểm:** 17:37, 28/12/2026 ICT. **Nhánh gốc:** [main](https://github.com/PhiHungVo00/trading-bot/tree/a9c6cf63e72df6ef74e437a287b467f876c72ad5). Các đầu việc đã bàn giao tại mốc này có nhánh/PR phía dưới; không xem công việc chưa có bằng chứng là xong. Không tính giao diện chưa duyệt, bản build nháp hoặc ảnh minh họa là đã phát hành.

## 1. Có thể chạy và nghiên cứu bằng mã nguồn hiện tại

- Python 3.11+; terminal đứng tại repo. [Sổ tay Word](So-tay-Trading-Bot.docx) · [PDF](So-tay-Trading-Bot.pdf) · [Đọc trên GitHub](SO_TAY.md).
- `python -m tradebot demo`: mô phỏng spot ngoại tuyến. `python -m tradebot futures demo`: mô phỏng futures ngoại tuyến. Tạo ví dụ bằng `python -m tradebot.guided_sample --out run/guided-sample` (đường dẫn thư mục mới). [#27 hướng dẫn và proof](https://github.com/PhiHungVo00/trading-bot/pull/27).
- Mô phỏng cục bộ dùng tiền ảo; không có bot gửi lệnh thật, không nạp/rút. Probe Binance Demo chỉ đọc [#9](https://github.com/PhiHungVo00/trading-bot/pull/9), kiểm vòng đời Demo riêng [#11](https://github.com/PhiHungVo00/trading-bot/pull/11) đã kiểm offline, chưa xác minh tài khoản Demo riêng và không có lệnh nào được trợ lý gửi. Không tự kích hoạt.
- Vốn chung, sổ riêng nhiều thị trường và bộ quy tắc kiểm định nằm ở main, không đồng nhất với màn điều khiển hợp nhất chưa phát hành. Tệp mẫu có giá dựng sẵn; không coi đó là khả năng sinh lời.

## 2. Những gì đã gộp

| PR | Tính năng đã vào main |
|---|---|
| [#1](https://github.com/PhiHungVo00/trading-bot/pull/1), [#2](https://github.com/PhiHungVo00/trading-bot/pull/2), [#3](https://github.com/PhiHungVo00/trading-bot/pull/3) | Mô phỏng spot/futures, risk model và cổng CI/security ban đầu |
| [#8](https://github.com/PhiHungVo00/trading-bot/pull/8), [#9](https://github.com/PhiHungVo00/trading-bot/pull/9), [#10](https://github.com/PhiHungVo00/trading-bot/pull/10), [#11](https://github.com/PhiHungVo00/trading-bot/pull/11), [#12](https://github.com/PhiHungVo00/trading-bot/pull/12) | Smoke cài đặt, demo probe/vòng đời Demo opt-in riêng, holdout futures, paper watch |
| [#13](https://github.com/PhiHungVo00/trading-bot/pull/13), [#14](https://github.com/PhiHungVo00/trading-bot/pull/14), [#15](https://github.com/PhiHungVo00/trading-bot/pull/15), [#16](https://github.com/PhiHungVo00/trading-bot/pull/16), [#17](https://github.com/PhiHungVo00/trading-bot/pull/17), [#18](https://github.com/PhiHungVo00/trading-bot/pull/18), [#19](https://github.com/PhiHungVo00/trading-bot/pull/19), [#20](https://github.com/PhiHungVo00/trading-bot/pull/20) | Funding/mark/margin, quy tắc công cụ, L2, registry, chất lượng, provenance, bootstrap và dashboard chỉ đọc |
| [#21](https://github.com/PhiHungVo00/trading-bot/pull/21), [#22](https://github.com/PhiHungVo00/trading-bot/pull/22), [#23](https://github.com/PhiHungVo00/trading-bot/pull/23), [#25](https://github.com/PhiHungVo00/trading-bot/pull/25), [#27](https://github.com/PhiHungVo00/trading-bot/pull/27), [#28](https://github.com/PhiHungVo00/trading-bot/pull/28) | Danh mục, runner, supervisor, Windows CI, sample offline, instrument rule estimator |
| [#29](https://github.com/PhiHungVo00/trading-bot/pull/29), [#30](https://github.com/PhiHungVo00/trading-bot/pull/30), [#31](https://github.com/PhiHungVo00/trading-bot/pull/31), [#32](https://github.com/PhiHungVo00/trading-bot/pull/32), [#34](https://github.com/PhiHungVo00/trading-bot/pull/34), [#35](https://github.com/PhiHungVo00/trading-bot/pull/35), [#43](https://github.com/PhiHungVo00/trading-bot/pull/43) | Cặp/spot strategy, 180 ca leverage, chẩn đoán, regime, candidate gate; tích hợp #43 đã kiểm |

Nghiên cứu lõi #43 đã gộp sau **558 test + 441 subtest** và E2E sáu phần. Thử nhạy đòn bẩy 180 ca BTCUSDT đã lưu cả khoản lỗ và thanh lý; không có 100% thắng hoặc bằng chứng x10.000 vốn. Gate chọn chiến lược chỉ ghi đề xuất sau dữ liệu đủ điều kiện, không tự đổi bot.

## 3. Những việc đang mở và đường tiếp tục

| PR | Mốc / việc còn lại |
|---|---|
| [#24](https://github.com/PhiHungVo00/trading-bot/pull/24) | Đã có bản cũ; #40 thay hướng UI. Không phát triển lại trùng. |
| [#26](https://github.com/PhiHungVo00/trading-bot/pull/26) | Bản tài liệu/handoff 1.5 đang ở chính PR này; giữ mở cho đợt cập nhật tiếp. |
| [#33](https://github.com/PhiHungVo00/trading-bot/pull/33) | V3 controller/Windows/APK đã kiểm exact d7159ed3; UI cũ chưa duyệt. #50 gate tích hợp riêng. |
| [#36](https://github.com/PhiHungVo00/trading-bot/pull/36) | Video thao tác Paper Lab trước đổi nhận diện; bằng chứng QA, không release. |
| [#37](https://github.com/PhiHungVo00/trading-bot/pull/37) | Strategy Lab browser/VI/EN và CI component xanh; đã stack vào #45, chưa gộp main. |
| [#38](https://github.com/PhiHungVo00/trading-bot/pull/38) | Video kết quả nghiên cứu 180 ca, không cam kết thắng. |
| [#39](https://github.com/PhiHungVo00/trading-bot/pull/39) | Evaluator event context dùng metadata chính thức có mốc/phạm vi; không đoán từ headline, chờ integration. |
| [#40](https://github.com/PhiHungVo00/trading-bot/pull/40) | Dashboard V3 nến/biểu đồ/mobile; UI yêu cầu thay, giữ bằng chứng cũ. |
| [#41](https://github.com/PhiHungVo00/trading-bot/pull/41) | News UI VI/EN, nguồn lỗi thật hiện lỗi, không giả tin; đã stack #45; binding tiếp tục #48. |
| [#42](https://github.com/PhiHungVo00/trading-bot/pull/42) | Harness độc lập 41 ca, workflow repo; exact tích hợp browser đã xanh, giữ nháp. |
| [#44](https://github.com/PhiHungVo00/trading-bot/pull/44) | Bộ thu #44 hardening head 6ce8274 kiểm 75 ca riêng, 633 test +441 subtest trên main kết hợp; hosted CI và security xanh. Chặn NAT64/IPv6 special và deadline child 12s. Không có lần đọc nguồn chính thức thành công từ cloud. |
| [#45](https://github.com/PhiHungVo00/trading-bot/pull/45) | Head 1989972c đã qua E2E trình duyệt độc lập 41/41, CI và security GitHub. Workflow app của #45 còn đỏ ở native; gate thiết bị riêng #50 đã sửa và qua trên commit riêng, không dùng thay kết quả #45. |
| [#46](https://github.com/PhiHungVo00/trading-bot/pull/46) | SVG anime SD bị từ chối; giữ hồ sơ, không gộp/không coi đã duyệt. |
| [#47](https://github.com/PhiHungVo00/trading-bot/pull/47) | Video E2E Android giả lập trước (V3) có lời VI, chức năng đã kiểm. |
| [#48](https://github.com/PhiHungVo00/trading-bot/pull/48) | Head 38744d4 đã đồng bộ P1 snapshot, #44 hardening, ràng buộc nguồn và khóa host. Local đúng tree 715 test +441 subtest, coverage 92,02%/87,59% branch; browser 320/390/1280 qua fixture synthetic. Hosted unit và browser E2E xanh. Paper-apps 3/4 (Windows, APK build, web) xanh; Android giả lập đỏ vì smoke chưa thấy nhãn Bắt đầu. Chưa xác nhận native bản auto-news; #50 là gate offline riêng. |
| [#49](https://github.com/PhiHungVo00/trading-bot/pull/49) | Brief A/B anime 2026, bố cục chạy thật, chưa có raster mới. Chờ công cụ tạo hình; chưa duyệt. |
| [#50](https://github.com/PhiHungVo00/trading-bot/pull/50) | Gate #50 exact 4159f514 đã qua 4/4 app jobs, browser và code: cài đúng APK trên Android API35 giả lập, đi đủ 5 tab rồi logout; Windows portable và web từ wheel sạch. Đây là gate offline riêng với hình V3 cũ, chưa duyệt và không phải máy vật lý/VPN. #48 optional news bên ngoài phạm vi đó. |
| [#51](https://github.com/PhiHungVo00/trading-bot/pull/51) | Review độc lập security/reliability và các vấn đề P1 được ghi lại; giới hạn không chứng nhận production. |
| [#52](https://github.com/PhiHungVo00/trading-bot/pull/52) | Video 41s Android đủ năm tab từ run #50, giữ nhãn dữ liệu synthetic và nhận diện cũ. |
| [#53](https://github.com/PhiHungVo00/trading-bot/pull/53) | Video QA đủ năm tab trên #48 exact 38744d4, lời/phụ đề VI; phân biệt nguồn thật lỗi và fixture. Không xác nhận native #48 hay duyệt UI. |

Các PR cập nhật phụ thuộc tự động không liên quan mục tiêu giao diện/kiểm định (#4–#7); không tự gộp khi chưa qua kiểm riêng. PR cũ #24 đã được #40 thay hướng giao diện, #46 là concept SVG bị từ chối, không làm lại các thay đổi trùng trên nhánh mới. Nhận diện Vua Cờ Bạc **chưa được duyệt**. [#49](https://github.com/PhiHungVo00/trading-bot/pull/49) là brief hai hướng A/B, nghiên cứu nguồn anime/chibi chính thức và bố cục bằng dữ liệu mẫu; chưa có raster, chưa có nhân vật được duyệt. Chờ khả năng tạo hình trở lại, không mua hoặc lách quota. Không đưa concept bị từ chối vào bản phát hành.

## 4. Gói Windows/Android đã có bằng chứng

- PR #33 head d7159ed3: [run 4/4 xanh](https://github.com/PhiHungVo00/trading-bot/actions/runs/52268836264). [ZIP portable Windows x64](https://github.com/PhiHungVo00/trading-bot/actions/runs/52268836264/artifacts/18038583075), [APK Android 8+ debug](https://github.com/PhiHungVo00/trading-bot/actions/runs/52268836264/artifacts/18037769379), [bằng chứng máy giả lập](https://github.com/PhiHungVo00/trading-bot/actions/runs/52268836264/artifacts/18038362814). GitHub có thể yêu cầu đăng nhập; thời hạn artifact theo workflow. Đây là **V3 đã kiểm chức năng, không phải giao diện cuối được duyệt**.
- Máy Android **giả lập API 35** kiểm đúng APK tải về (SHA/chữ ký), thật sự cài app, mở WebView, ghép cặp, chạm Bắt đầu/Tạm dừng và đọc trạng thái SQLite. [Video có lời tiếng Việt #47](https://github.com/PhiHungVo00/trading-bot/pull/47). Chưa kiểm điện thoại vật lý, VPN riêng hoặc bản ký phát hành. Android dùng host Windows; không có hosting 24/7, không có iOS bản này.
- [#50](https://github.com/PhiHungVo00/trading-bot/pull/50) head **4159f514**, [run 4/4 xanh](https://github.com/PhiHungVo00/trading-bot/actions/runs/52274314811): cài đúng APK của bản tích hợp, thao tác cả năm tab và logout trên Android giả lập; Windows portable và web từ wheel sạch đạt, browser/CI xanh. Tải [Windows](https://github.com/PhiHungVo00/trading-bot/actions/runs/52274314811/artifacts/18040572678), [APK](https://github.com/PhiHungVo00/trading-bot/actions/runs/52274314811/artifacts/18041971276), [ảnh/video emulator](https://github.com/PhiHungVo00/trading-bot/actions/runs/52274314811/artifacts/18040258616). [Video Android đủ năm tab #52](https://github.com/PhiHungVo00/trading-bot/pull/52). Gói trên là **bản kiểm thử chức năng trên nhận diện cũ**. #50 là gate offline, không tích hợp mặc định optional news của #48; không dùng gate này xác nhận live-feed hay bản cuối.

## 5. Tình trạng nguồn tin và điều kiện tự cập nhật

- [Collector #44](https://github.com/PhiHungVo00/trading-bot/pull/44): Bộ thu #44 hardening head 6ce8274 kiểm 75 ca riêng, 633 test +441 subtest trên main kết hợp; hosted CI và security xanh. Chặn NAT64/IPv6 special và deadline child 12s. Không có lần đọc nguồn chính thức thành công từ cloud. E2E HTTP localhost → parser → SQLite → JSON. Chặn NAT64/IPv6 reserved và private/mapped, deadline child process 12s bao gồm DNS/TLS/headers/body; test không truy cập nguồn ngoài. [Snapshot cloud thật](https://github.com/PhiHungVo00/trading-bot/blob/dbd598fb764c4c64ae54bd91cbc86e54cbbb316f/docs/qa/official-news/cloud-error-20261228.json) lúc 09:38 UTC **3/3 nguồn lỗi và 0 headline**. [Fixture synthetic](https://github.com/PhiHungVo00/trading-bot/blob/dbd598fb764c4c64ae54bd91cbc86e54cbbb316f/docs/qa/official-news/fixture-result.json) không phải tin thật.
- [#48](https://github.com/PhiHungVo00/trading-bot/pull/48): chỉ bật tự cập nhật khi chủ host provision, chu kỳ tối thiểu 300 giây, tạm dừng/tiếp tục không bỏ cooldown, không dùng hai host mỗi root và không mở URL tùy ý. Lượt lỗi/crash giữ dấu chưa hoàn tất để tin cũ không bị trình bày là mới; đã có trên 38744d4, local và hosted browser/unit xanh; job native Android riêng chưa đạt, không gộp. Kết quả thực tế nguồn ngoài bị lỗi phải giữ nguyên, không tạo tin giả hay lách hạn chế. Không có cam kết tin trực tiếp. [Video QA exact #48, năm tab và luồng tin](https://github.com/PhiHungVo00/trading-bot/pull/53); chỉ kết quả fixture/mô phỏng, không release.
- [Rà soát độc lập bảo mật/độ tin cậy #51](https://github.com/PhiHungVo00/trading-bot/pull/51) ghi cả vấn đề từng phát hiện và giới hạn xác nhận. Bộ đánh giá sự kiện không suy ra loại sự kiện, hướng giao dịch hoặc thời điểm từ headline. Báo cáo phải đủ nguồn, phạm vi, mốc thời gian; thiếu thì từ chối đánh giá. Mọi thứ chưa tự đặt lệnh.

## 6. Điều kiện gộp/chuyển giao tiếp

1. Duyệt nhận diện thật sự (không phải concept SVG cũ), rà bố cục mobile/desktop, VI/EN, điều hướng và 44px. 
2. Giữ từng đầu việc trên PR đang có. Đồng bộ từ main bằng merge, giữ đủ thay đổi, không force-push. Sau khi tạo integration tree, ghi SHA và chạy lại **E2E chính xác** trên cùng tree, không chỉ lấy test xanh của từng nhánh. 
3. Kiểm độc lập qua CLI, server, ghép nối/logout, điều khiển, sổ sample, Lab, News lỗi/offline, cài đặt auto-poll, giới hạn, Bắt đầu/Tạm dừng, Windows portable, Android APK ký; kiểm từng lỗi bằng chứng trước/sau. Mốc thiết bị thật vẫn riêng.
4. Nguồn công khai thất bại thì báo rõ, chỉ thử từ máy chủ được phép khi cần. Không đăng khóa tài khoản, không mua thêm quota, không dùng tài sản thật.
5. Cập nhật DOCX/PDF/Markdown và bảng này theo đúng PR, SHA và run; lưu video/ảnh QA tại GitHub, để người tiếp theo biết trạng thái. Sau phê duyệt thiết kế và E2E/CI thành công mới chuyển nháp thành sẵn sàng hoặc gộp theo quy tắc dự án.
