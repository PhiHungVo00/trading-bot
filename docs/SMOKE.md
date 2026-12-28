# Kiểm thử vận hành

## Chạy lại với wheel

Dùng Python 3.11 trở lên có mô-đun `venv` và `ensurepip`, cùng công cụ build đã khai báo trong `.[dev]`. Chạy từ thư mục gốc của repo và truyền đường dẫn tới đúng wheel vừa build.

~~~sh
python -m build
python scripts/smoke_operational.py dist/paper_spot_tradebot-0.1.0-py3-none-any.whl
~~~

Script cài wheel trong môi trường tạm ngoài checkout với `--no-index --no-deps`. CLI dùng nến giả lập, ghi SQLite trong thư mục tạm và mở dashboard tại `127.0.0.1` trong thời gian kiểm thử. Kiểm thử watch thay nguồn nến và đồng hồ bằng fixture trong từng tiến trình. Script tự dừng dashboard và dọn môi trường tạm khi kết thúc.

| Hạng mục | Điều kiện đạt |
| --- | --- |
| Wheel và CLI | `demo` trả JSON có giao dịch mô phỏng và nhãn `synthetic_demo`. |
| Sổ paper | Chạy lại cùng dữ liệu ghi thêm 0 nến, giữ số giao dịch và vốn cuối. `halt` lưu qua lần khởi động lại và `resume` gỡ dừng. |
| Dashboard HTTP | HTML và JSON trả 200, HEAD có thân rỗng, đường dẫn lạ trả 404, POST trả 405 và Host ngoài loopback trả 403. Kiểm tra chính sách CSP và `Cache-Control`. |
| Watch qua lần khởi động lại | Bốn tiến trình dùng cùng SQLite. Nến lịch sử và nến mở trước thời điểm kích hoạt sinh 0 giao dịch. Nến mở hợp lệ tiếp theo tạo đúng một giao dịch ảo. Phát lại dữ liệu giữ nguyên thời điểm kích hoạt và số giao dịch. |

## Kết quả đã xác nhận

- Commit `a334be021773ff7b0f542f2b63b93a9dd569ae3c` qua 74 bài kiểm thử và 108 bài kiểm thử con trên Python 3.12.16. Bản nguồn, wheel và script smoke đều đạt.
- Commit `c0e64c6` qua 96 bài kiểm thử và 157 bài kiểm thử con trên Python 3.12.16. Bản nguồn, wheel và script smoke đều đạt.
- GitHub Actions báo thành công cho cả ba job Python 3.11, 3.12, 3.13 và job Docker. Job Docker đã build image và xác nhận demo chạy với mạng tắt, filesystem chỉ đọc và sổ SQLite còn dữ liệu qua hai container. Máy Dot Cloud không có Docker CLI để chạy lại tại chỗ. [Workflow PR #1](https://github.com/PhiHungVo00/trading-bot/actions/runs/52248018742), [workflow sau khi merge](https://github.com/PhiHungVo00/trading-bot/actions/runs/52248402914).
- Rà 54 blob Git truy cập được từ các ref cục bộ tại thời điểm kiểm tra. Kết quả không có mẫu khớp khóa riêng, token phổ biến, URL chứa thông tin đăng nhập, file dữ liệu tài khoản hoặc đường dẫn máy cá nhân. Địa chỉ email trong metadata commit đều dùng GitHub noreply. Đây là lượt rà theo mẫu, áp dụng cho các ref đã kiểm ở thời điểm đó.

Phạm vi thực thi là mô phỏng cục bộ. Các bước trên chưa xác minh API của sàn demo/testnet, trình duyệt thực thi JavaScript hay việc khớp lệnh trên sàn.
