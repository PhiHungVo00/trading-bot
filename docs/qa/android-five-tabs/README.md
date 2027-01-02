# QA Android: đủ năm tab từ APK đã kiểm

[Xem clip 41 giây có thuyết minh nam tiếng Việt và phụ đề](./vua-co-bac-android-5-tab-e2e-vi.mp4) · [Phụ đề SRT](./subtitles.vi.srt)

**Mốc kiểm thử giao diện cũ đang thiết kế lại; không phải bản phát hành.**

[PR #50](https://github.com/PhiHungVo00/trading-bot/pull/50) tại `4159f514e5f45fd61a85b83f814d03aa355cc29b`: [paper-apps 4/4 xanh](https://github.com/PhiHungVo00/trading-bot/actions/runs/52274314811), [core CI 5/5](https://github.com/PhiHungVo00/trading-bot/actions/runs/52274314748), [product-browser E2E xanh](https://github.com/PhiHungVo00/trading-bot/actions/runs/52274314772). Job [Android API35](https://github.com/PhiHungVo00/trading-bot/actions/runs/52274314811/job/161658926208) dùng đúng [APK](https://github.com/PhiHungVo00/trading-bot/actions/runs/52274314811/artifacts/18041971276) từ build, đối chiếu SHA-256 và chữ ký. Máy chủ chạy từ wheel sạch. Gói [Windows portable](https://github.com/PhiHungVo00/trading-bot/actions/runs/52274314811/artifacts/18040572678) cũng qua runner Windows và luồng Chrome từ Python nhúng.

| Thời điểm | Nguồn thật và kết quả |
|---|---|
| 0–5s | Ảnh thật trước khi nhập mã. Không đưa thao tác nhập mã vào clip. |
| 5–17s | Video quay Android thật được phát chậm: bấm Bắt đầu quan sát, Tạm dừng; CI đọc lại SQLite đúng từng yêu cầu. |
| 17–22s | Ảnh thật tab Thị trường: mở sổ synthetic, có giá/vốn, cảnh báo cũ. |
| 22–27s | Ảnh thật kết quả Lab sau khi bấm Chạy thử ngay: hai chiến lược so sánh cùng dữ liệu giả lập. |
| 27–32s | Ảnh thật Tin tức: bản tin QA mẫu, không tin thật, quá hạn. |
| 32–37s | Ảnh thật Cài đặt sau khi chạy; cấu hình bị khóa. CI quay về Bot, giữ tạm dừng, ngắt ghép nối thành công. |
| 37–41s | Nhắc kết quả kiểm tra, ảnh Bot thật. |

Tất cả màn lấy nguyên từ [artifact máy giả lập đã qua](https://github.com/PhiHungVo00/trading-bot/actions/runs/52274314811/artifacts/18040258616), SHA-256 ZIP `25fecf52f6ef0c639019f64a9b6fce7f4e3a3b8107e36067bb54b08fc9da16de`. Đoạn Bot là video, các tab sau là ảnh chụp thực tế có ghi nhãn (không tái tạo thao tác). Không có thiết bị vật lý, VPN, lợi nhuận thật hay gửi lệnh sàn trong kiểm thử. Lời dẫn nam tổng hợp ngoại tuyến Piper, [giọng Trầm Vàng](https://huggingface.co/vnhellboy/vietnamese-piper-voices); không nhạc. H.264/AAC 720×1280, 41 giây. SHA-256 clip: `00dfac5624779e426818b144a255afc8876dd714de85f16d86c5f50eafa87c5f`.
