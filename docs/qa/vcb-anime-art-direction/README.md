# Vua Cờ Bạc — bản định hướng mỹ thuật, 28/12/2026

**Chưa có nhân vật được duyệt.** #46 (SVG nhân vật) đã bị chủ dự án từ chối; không tiếp tục vẽ thêm hình vector giá rẻ, không gộp bản cũ. Đây là tài liệu nghiên cứu, hai phương án raster nguyên bản để tạo khi phương tiện tạo ảnh khả dụng lại, và bố cục thật chờ ảnh. Không đính kèm, tải vào repo hay dùng lại hình nhân vật có bản quyền.

## 1. Nghiên cứu hình đang phát hành tại thời điểm 28/12/2026

| Nguồn | Điều học từ thị giác, không lấy nhân dạng |
|---|---|
| [Cygames — Umayuru: Full Gate! thông báo phát hành](https://dmg.umamusume.jp/news/detail/?id=3479) · [trang tác phẩm](https://umamusume.jp/contents/anime/umayuru-fullgate/) · [thông tin và key visual được công bố lại](https://www.animatetimes.com/tag/details.php?id=29127) | Chính thức công bố khởi chiếu 27/9/2026, 26 tập phát định kỳ; [kênh chính thức](https://pakatube.umamusume.jp/) đang có các tập mới gần cuối tháng 12. Trang động Cygames không render đầy đủ tại máy kiểm; visual chính thức đã quan sát qua bản công bố lại của Animate Times. Đầu khoảng 40–50% chiều cao cơ thể, động tác lệch vai/tay, dáng rất rõ; mắt hạnh nhân có hàng mi trên và highlight nhỏ thay vì hai vòng tròn nặng; tóc chia vài khối mềm có bẹt sáng và 1–2 tầng bóng. |
| [Disney — đợt merchandise anime Savanaclaw](https://www.disney.co.jp/shopping/itemnews/20260820_01) · [thông báo phát từ 23/12/2026](https://www.disneyplus.com/ja-jp/explore/articles/twisted-wonderland-the-animation-savanaclaw) | Anime bắt đầu 23/12/2026; merchandise kiểu chibi cũng ghi ngày phát hành 23/12. Đã xem trực tiếp ảnh badge/sticker ở trang hàng hóa: tỉ lệ thân dài hơn khoảng 2,5–3 đầu, mắt có biểu cảm hẹp/dịu hơn, tóc và outfit tạo silhouette dễ phân biệt. Những chi tiết áo có vai trò nhận diện chứ không lấp đầy nhân vật bằng viền/bóng. |
| [Good Smile — Nendoroid](https://www.goodsmile.com/en/aboutnendoroids) | Nguyên tắc hình SD tổng quát: đầu lớn, thân nhỏ, khuôn mặt dễ đọc và pose có tính cách. Không lấy bất kỳ mẫu figure hoặc trang phục cụ thể. |

Các thông tin trên là **quan sát/tham khảo**, không phải giấy phép sao chép fanart. Không dùng tên nhân vật, áo đồng phục, logo, tai/đuôi hoặc ngôn ngữ hình đặc trưng riêng của các tác phẩm. Không tái tạo key visual. Chỉ dùng diễn giải kỹ thuật mỹ thuật chung cho hình nguyên bản mới.

## 2. Vì sao bản trước không đạt

- V3 robot giống icon chức năng hơn nhân vật anime. SVG hoàng gia #46 vẫn có mắt tròn lớn và viền đồng độ dày, khối tóc nhọn cứng, ánh sáng/phẳng giống clip-art; tablet và cape chiếm thân. Màu lilac không đủ biến app thành anime.
- Không chữa bằng thêm viền, trang trí sao, hiệu ứng hoặc nhiều khối UI. Nhân vật **phải** có tỉ lệ giải phẫu SD rõ, mắt có cảm xúc, mái tóc mảng mềm, đường viền giảm độ dày theo ánh sáng, pose thả lỏng và chất raster minh họa.
- Số liệu tài chính vẫn là phần chính. Linh vật không được biểu lộ sung sướng khi lãi hay khuyến khích “thắng/cược”, không che số, không dùng màu lãi/lỗ làm phần thưởng.

## 3. Hai hướng thế giới và token

| | A • Studio Sương Mai (khuyến nghị thử đầu tiên) | B • Royal Archive |
|---|---|---|
| Tính cách | Người đồng hành phân tích điềm tĩnh, tinh nghịch nhẹ | Thủ thư/phân tích gia hoàng gia, thanh lịch, tự tin nhưng hiền |
| Silhouette | Tóc ngắn nâu cacao có ánh hoa tử đằng, mái cong lệch; áo cardigan ivory, vest lavender; chốt cài áo vương miện rất nhỏ; sổ khiêm tốn | Tóc bob indigo bạc nhạt, mái xõa lệch; cổ áo cao và cape ngắn một vai màu midnight; pin kim cương champagne; quyền trượng không có, chỉ sổ |
| Tỉ lệ | 2,6–2,8 đầu; mắt almond hơi nâng đuôi, hổ phách pha hạt dẻ, mí trên thanh; má nhỏ | 2,9–3,1 đầu; mắt almond mềm, xám tím có ánh vàng, hơi sắc nhưng thân thiện. Không mắt búp bê tròn hay mặt quá trẻ con |
| Màu nền | `#fffbf7` / mặt `#fffefc`, lavender `#f1eaf9`, peach haze `#fff4eb` | `#f8f6ee` / mặt `#fffef9`, indigo nhạt `#eae8f3`, champagne `#fcf5e4` |
| Chữ / CTA | ink `#352d43`, phụ `#62576e`, accent `#7654a6` | ink `#212b43`, phụ `#5e6374`, accent `#4c5484`, gold `#a87430` |
| Ý đồ | Một studio minh họa hiện đại, ánh sáng buổi sáng, pastel tiết chế | Sổ ghi chép của cung điện hư cấu, chất vải, chi tiết vàng rất ít, nền sáng |

Xanh `#246b50` và đỏ `#a33b52` dành riêng ngữ nghĩa tăng/giảm, không làm màu chủ đạo. Contrast WCAG tính bằng công thức luminance (không thay cho kiểm trực quan): A ink 12,96:1, muted 6,70:1, accent 5,80:1 trên giấy; B ink 13,95:1, muted 5,92:1, accent 7,15:1; tab active A 4,98:1 / B 5,96:1. Lãi/lỗ có dấu và nhãn ngoài màu. Không kéo font ngoài vào sản phẩm chỉ để thử: Segoe UI trên Windows, Roboto/system trên Android, system-stack trên web, tabular numerals; title 24–34px, số vốn 26–48px, body 14–15px, meta 12px, vùng chạm ≥44px. Giữ reduced motion.

## 4. Prompt tạo raster (sẵn để chạy khi có quyền/khả dụng ảnh bình thường)

### A / Studio Sương Mai
> Original high-quality Japanese contemporary super-deformed anime character illustration, hand-painted/cel-shaded commercial game mascot, for a gentle **paper-only** data analysis app. An adult male fictional analyst, 2.7 heads tall, three-quarter view facing slightly left, full body, relaxed asymmetrical pose (one hand holding a slim closed notebook at hip; other hand resting open at chest). Round but not circular head, softly tapered cheek and tiny nose; expressive almond amber-hazel eyes, defined upper eyelashes only, restrained multi-tone iris with two tiny reflections, warm pale blush. Chocolate-cocoa short fluffy hair, airy curved layered locks, muted lavender light reflections, subtle two-level cel shadow; strand ends tapered, never rigid spikes. Ivory long-sleeved cardigan, warm lavender vest, charcoal-purple cropped trousers, softly rounded loafers; tiny champagne crown-shaped lapel pin, not a large crown. Refined colored pencil-like ink line, dark plum outer contour tapered and fine, interior line softer and thin, anime key-visual finish with delicate gradients only at cheeks, eyes, and rim highlights; warm pastel natural light, readable silhouette, slightly asymmetrical smile. Original design, no recognizable franchise characters or clothing. Single centered character on transparent background, generous transparent margin, no typography, no text, no backdrop, no coins, no casino imagery, no robot, no thick uniform vector outline, no stock-chart text, no confetti, no exaggerated round doll eye, no large props. Raster 1024×1536 or square if output requires, crisp details and pleasing in a 120px thumbnail.

### B / Royal Archive
> Original modern Japanese anime SD illustration with premium fantasy tailoring, full-body adult young male royal archivist/data analyst, 2.9 heads tall, dynamic but relaxed asymmetrical three-quarter stance. Soft ash-indigo hair with silver-blue highlights, refined curved bangs framing one brow; almond muted violet-grey irises with small champagne-gold inner ring and subtle reflection, fine expressive lashes, gentle composed smile, tapered jaw and light warm blush. Short one-shoulder midnight-indigo cape draped with one embroidered abstract star seam, cream high collar, tailored dark shorts/trousers, polished dark ankle boots; restrained decorative metalwork (one tiny coronet or crown brooch), slim unmarked journal held below face, open hand naturally simplified. Distinct elegant silhouette, refined anime cel shadows, delicate colored/tapered linework, warm side lighting and narrow rim light, material cues in fabric and hair, no heavy outline, no flat vector/robot/emoji aesthetic, no doll-like enormous circular eyes or geometric hair blades. Entirely original human character: no franchise names/marks, no animal ears/tails, no existing costume motifs. Transparent background, single figure, generous negative space, no typography, no casino imagery, no cash, no wagering cues, no trophy or guarantee, no visual promises of profit. Premium raster output, readable at 120px thumbnail, designed to fit an ivory/ink/champagne financial research interface.

### Pipeline và tiêu chí chọn

1. Dùng **công cụ tạo ảnh được phép khi khả dụng trở lại**, không mua thêm hoặc chuyển nhà cung cấp để vòng hạn mức. Tạo đúng 2 ảnh mới độc lập, không đầu vào là hình có bản quyền, không ép sao chép.
2. Đặt ảnh nền trong suốt cạnh nhau và resize thumbnail hero 125×145, avatar crop 40×40: mắt/face phải còn nhận ra, không nền cứng, bóng bẩn, ngón tay méo, sổ lấn diện tích.
3. Chọn cùng chủ dự án **nét nhân vật + màu** trước; chưa chọn thì không thay nhận diện qua chức năng khác. Art gốc sinh riêng, chỉ tài sản được duyệt và hợp lệ đưa vào repo. Tạo WebP/PNG alpha gọn, logo favicon/launcher riêng, không dùng ảnh thumbnail nguồn.
4. Các pose tiếp theo chỉ sau khi chốt: neutral quan sát, checking, caution/paused. Biểu cảm phản ánh trạng thái hệ thống, không khen lãi/cổ vũ đòn bẩy. Cùng nhận diện tóc/mắt/trang phục, không tự thay.
5. Tối ưu ảnh: 1 master đủ nét, hero desktop 240–320px, mobile 105–135px; avatar crop đầu/mái, 40px không crop mắt; dùng object-fit contain, hạ tối đa thời gian tải; fallback không ảnh tự co lại **không giữ khoảng trống**. Không autoplay motion, tôn trọng prefers-reduced-motion.

## 5. Bố cục code thật đã giữ chỗ

| Hướng | 320px | 390px | 1280px |
|---|---|---|---|
| A Studio | [320](atelier-320.webp) | [390](atelier-390.webp) | [1280](atelier-1280.webp) |
| B Royal | [320](court-320.webp) | [390](court-390.webp) | [1280](court-1280.webp) |

Bản chạy thật là dashboard trên sổ DEMOUSDT tổng hợp lịch sử, **không tiền thật**: 240 nến, 17 lượt khớp, 10.049,64 USDT ảo. Khu “Tranh chưa được duyệt” chủ ý đánh dấu vùng ảnh tương lai, không phải nhân vật hoàn chỉnh. Nút A/B chỉ để duyệt demo và phải bỏ khi chốt. Ảnh/clip phát hành không được coi là final trước khi có tranh. Bảng vốn/lãi lỗ, chart OHLC Giá/Vốn, 30/60/tất cả, Giao dịch/Rủi ro, cảnh báo dữ liệu cũ/mẫu nhỏ giữ nguyên.

Định hướng UI: một hero sổ luyện tập nhỏ, không xếp nhiều thẻ chỉ để trang trí. Mobile dùng bottom navigation nhãn, desktop rail trái + chart/vị thế 2 cột (tham khảo [Material 3 Adaptive](https://developer.android.com/codelabs/adaptive-material-guidance), [Fluent 2 Layout](https://fluent2.microsoft.design/layout), [NN/g progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/)); chart và số không được lùi sau tranh. Lịch sử thẻ nhỏ, risk/fee mở khi cần. Vùng ảnh minh họa giới hạn, chiều thấp không che biểu đồ, cùng ngôn ngữ VI/EN.

**Đã kiểm** Chromium 320/390/1280, chọn A/B, không tràn ngang/JS lỗi, vốn từ sổ, range 30, chart vốn, lịch sử 17 lượt, mẫu nhỏ, EN/dark, byte SQLite không đổi. Chưa đổi các màn khác, chưa kiểm native, chưa đồng bộ giao diện hoặc gộp. Không kết nối tài khoản sàn, không đặt tiền thật.
