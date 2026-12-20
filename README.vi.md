# Puzzle 71 — Tìm kiếm Cộng tác Minh bạch

> 🌍 [English — tất cả ngôn ngữ](README.md) · **Tiếng Việt**

Bản ghi **công khai và trung thực** về nỗ lực cộng tác tìm khóa riêng của
**Bitcoin Puzzle #71** — một thử thách công khai và hợp pháp, do tác giả câu đố cố ý công
khai, với phần thưởng BTC cho ai tìm ra. Chúng tôi công bố những gì đã kiểm tra, mã nguồn và
quy tắc. Không giấu giếm điều gì.

## ⚠️ Cảnh báo trung thực
Khả năng tìm thấy khóa là **cực kỳ nhỏ**. Đây không phải đầu tư, không phải thu nhập. Không
gian của #71 có **2⁷⁰ ≈ 1,18 × 10²¹** khóa; ngay cả với 200 triệu khóa/giây cũng mất
**~187.000 năm** để quét hết. **Đừng tiêu tiền** với kỳ vọng sinh lời. Nếu ai đó hứa lợi
nhuận bảo đảm, trả tiền theo giờ tính toán, hoặc yêu cầu bạn "giao" khóa cho một người —
**đó là lừa đảo**.

## Chương trình (`minerador/`)
Tìm kiếm "kiểu torrent": quét các khối và **không bao giờ lặp lại khối đã kiểm tra**. Ở chế độ
pool (dải 28%–29%) nó luân phiên 3 pha khoảng 1 tỷ khóa mỗi pha: **base** (từ dưới lên),
**center** (từ giữa, 28,5%, mở ra hai phía) và **random**. Ở chế độ tự do bạn chọn vùng bất
kỳ (vd. `89-90`).

Mỗi lần khởi động, chương trình kiểm chứng động cơ với **7 câu đố đã giải** (`--verify`) và
lưu vào `keyminer.json`. Nó hỏi sự đồng ý của bạn trước khi bắt đầu.

```
python minerador/puzzle71_torrent.py --lang vi
python minerador/puzzle71_torrent.py --verify --lang vi
```

## 20 ngôn ngữ
Chương trình **mặc định tiếng Anh** và còn nói tiếng Việt, Bồ Đào Nha, Tây Ban Nha, Trung,
Nhật, Đức, Pháp, Nga, Hindi, Ả Rập, Bengali, Indonesia, Ý, Hàn, Thổ Nhĩ Kỳ, Ba Lan, Ukraina,
Ba Tư và Thái. Dùng `--lang <mã>`.

## Minh bạch và phần thưởng
Chỉ công bố các **khoảng** đã kiểm tra (không bao giờ từng khóa riêng lẻ), chỉ giới hạn số —
không thu thập dữ liệu nào của bạn. **Ai tìm ra khóa giữ toàn bộ phần thưởng**, không chia
cũng không giữ hộ. Quy tắc: [RULES.md](RULES.md) · đồng ý: [CONSENT.md](CONSENT.md) · khoảng:
[RANGES.md](RANGES.md).

> Chi tiết kỹ thuật đầy đủ trong [README tiếng Anh](README.md).
