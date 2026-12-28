# Thu thập tin công khai cho Vua Cờ Bạc

Công cụ chỉ đọc tiêu đề RSS chính thức, không đăng nhập, không thanh toán, không tải toàn văn và không đặt lệnh. Không hiểu tiêu đề là khuyến nghị mua/bán, tín hiệu chính xác hay bằng chứng có lãi. Chạy bằng Python 3.11+ trên máy có Internet được phép.

## Chạy và xem

```console
python -m tradebot.official_news --once --db run/market-news.sqlite --out run/market-news.json
python -m tradebot.official_news --every 300
```

Dùng một tiến trình thu thập; mặc định hỏi lại ít nhất 5 phút sau khi hoàn tất mỗi vòng. Ctrl+C dừng tiến trình. Để đọc cache không gọi mạng, chạy `python -m tradebot.official_news --offline`. Có thể lặp `--source fed --source kraken`; không thể nhập URL, proxy hoặc khóa tùy ý. Nếu nguồn từ chối truy cập, dừng/thử vào thời điểm khác theo giới hạn của nguồn; không chuyển sang mirror hoặc né hạn chế. Không quảng cáo cập nhật tức thời: nguồn quyết định thời gian công bố. Trạng thái khác `ok` không phải tin mới hoặc bằng chứng rủi ro thấp.

| Nguồn | Nội dung | Nguồn gốc |
|---|---|---|
| `fed` | Công bố chính sách tiền tệ, loại macro; phạm vi broad_market | [Danh mục RSS chính thức](https://www.federalreserve.gov/feeds/feeds.htm) · [Feed tiền tệ](https://www.federalreserve.gov/feeds/press_monetary.xml) |
| `sec` | Công bố cơ quan, loại regulation | [SEC RSS](https://www.sec.gov/about/rss-feeds) · [Press releases RSS](https://www.sec.gov/news/pressreleases.rss) |
| `kraken` | Thông báo tình trạng/sự cố của sàn, loại exchange | [Trang Kraken Status có liên kết RSS](https://status.kraken.com/) · [History RSS](https://status.kraken.com/history.rss) |

SEC và Fed không chỉ đưa tin crypto. Không đoán các mã bị ảnh hưởng từ chữ viết tắt, hoặc thời điểm sự kiện từ tiêu đề. Không hiểu sự cố Kraken là sự cố của sàn khác. Đây là ba nguồn chính thức có thể truy cập miễn phí theo điều kiện của nhà cung cấp, không phải toàn bộ tin thế giới. Có thể mở rộng sau khi xác minh URL và phạm vi từng nguồn.

## Hợp đồng JSON cho màn Tin & thị trường và bộ đánh giá sự kiện

`schema_version=1` · `generated_at` UTC · `source_status` · `items` · `sources` (metadata tùy chọn gồm tình trạng riêng, last_success, accepted/rejected, mã lỗi tổng quát; không có raw response).
Mỗi dòng có id SHA-256, title, source, url HTTPS của đúng nhà xuất bản, category, symbols, published_at UTC hoặc null, observed_at UTC của lần quan sát đầu tiên, is_synthetic. Có scope broad_market đối với Fed; phần còn lại không đoán phạm vi. Không lấy updated của Atom làm thời điểm xuất bản; thiếu ngày thì null. Không suy ra event_at/expires_at/event_type. Bộ đánh giá rủi ro có quyền từ chối dòng thiếu bằng chứng. Không gửi headline cho AI hoặc thực thi chỉ dẫn từ nội dung nguồn.

- `ok`: tất cả nguồn đã chọn vừa trả feed hợp lệ, không đồng nghĩa có bài mới.
- `partial`: có nguồn lỗi hoặc dòng bị loại, còn ít nhất một nguồn có cấu trúc feed hợp lệ.
- `stale`: lần gọi nguồn đều lỗi, còn lịch sử được giữ; không thay observed_at để biến tin cũ thành tin mới.
- `error`: tất cả nguồn lỗi và không có lịch sử tương ứng. CLI --once trả 2.
- `offline`: chủ máy yêu cầu không kết nối, có thể xem cache cũ.
- Nếu không chạy collector, UI cần dùng generated_at để đánh dấu snapshot quá hạn độc lập với trạng thái lần thu cuối.

SQLite chỉ lưu tiêu đề/link/dấu thời gian và trạng thái nguồn. Dedupe theo publisher/link/title, giữ lần quan sát đầu của headline; đổi tiêu đề là phiên bản mới. Loại dữ liệu quá 14 ngày (cả thời điểm công bố có biết), cuối mỗi vòng giữ tối đa 1.000 headline; snapshot tối đa 160 dòng và 512 KiB. JSON được ghi tệp tạm cùng thư mục, fsync và thay nguyên tử. Không đọc toàn văn, không crawl article URL. Các file ghi vào máy, không tự đẩy lên GitHub.

## Bảo vệ và bằng chứng

Client chỉ cho phép endpoint nguồn cố định với chứng chỉ TLS chuẩn, DNS một lần, từ chối IP private/special/reserved và IPv6 có scope, IPv4-mapped, dải NAT64/6to4/Teredo hoặc site-local; khi có một địa chỉ rủi ro trong tập DNS thì từ chối cả tập, pin IP public native đã kiểm, không proxy/redirect, giới hạn phản hồi 2 MiB, giới hạn cấp XML/số nút, chặn DTD/entity khai báo. Mỗi nguồn chạy trong một tiến trình con cố định với deadline 12 giây cho DNS, kết nối, TLS, header và body; khi deadline hết, tiến trình cha kill/reap tiến trình con và ghi timeout. Không tạo thread thu thập có thể bị treo lâu; timeout socket/byte cap vẫn áp dụng trong tiến trình con. Thời gian tạo process còn do hệ điều hành điều phối. Chỉ child dùng khóa nguồn enum nội bộ, không nhận URL hoặc shell tùy ý. TLS dùng context client xác minh cert/hostname và không kế thừa SSLKEYLOGFILE. Phản hồi không đọc thêm mã nhúng. HTTP không nhận đường dẫn/tệp/URL từ UI. Fixture HTTP trong test được đánh dấu synthetic khi tiêm transport kiểm thử; CLI không có cờ nhập fixture tùy ý.

Mốc kiểm thật 28/12/2026 09:38:06 UTC: collector thử ba nguồn và báo **error, 0 bài**, ba nguồn chưa có last_success. Chưa xác định được lỗi DNS/TLS/HTTP từ lượt cũ; mã mới bổ sung mã lỗi tổng quát cho lần kiểm sau. Không dùng nguồn khác để né truy cập. Kiểm mock DNS xác nhận địa chỉ NAT64 có thể được Python phân loại is_global nhưng vẫn phải từ chối; đây là lớp phòng thủ, chưa chứng minh khai thác SSRF. Đây không phải bằng chứng có tin trực tiếp. Kiểm thử HTTP localhost có phân tích RSS thật, cơ sở dữ liệu SQLite và JSON thực; không phải giá/tin hiện tại.

```console
python -m pytest -q tests/test_official_news.py
```

Khi PR màn News đã gộp, có thể mở `python -m tradebot.market_news_ui --feed run/market-news.json --port 8769`. Đọc nguồn, dấu thời gian, cảnh báo thiếu dữ liệu trước kết quả. Tuyệt đối không công khai cổng local hoặc dùng tin để tự đặt vị thế.

Bằng chứng lưu repo: [JSON nguồn thực bị lỗi](qa/official-news/cloud-error-20261228.json) · [JSON từ HTTP fixture cục bộ, synthetic=true](qa/official-news/fixture-result.json). File thứ hai KHÔNG phải tin công bố chính thức.

Kiểm hồi quy thời gian bằng socketpair (header gửi mảnh chậm liên tục) và DNS mock bị treo: tiến trình cha phải dừng/thu hồi child theo deadline; không dùng kết nối Internet để tái hiện.
