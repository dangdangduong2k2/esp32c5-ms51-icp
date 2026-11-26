# Sửa ghi đè lịch sử L00–L29

Ngày 26/11/2026. Chỉ thay đổi firmware MS51 cho hệ thống phần cứng chuẩn.

## Lỗi và cách sửa

Lịch sử có **30 ô**, đánh số L00 đến L29, mỗi ô lưu thời lượng với đơn vị
100 ms. L00 là lần mới nhất. Code cũ tăng `sig_index`, quay về 0 khi vượt
29, rồi chỉ dịch những ô đến chỉ số đó. Vì vậy lần thứ 30 ghi vào L00 mà
không dịch lần trước xuống L01; các lần sau chỉ dịch một phần và làm sai thứ tự.

Code mới luôn dịch toàn bộ L28 xuống L29, L27 xuống L28… L00 xuống L01,
rồi ghi lần mới vào L00. Khi đã đầy, chỉ bỏ lần cũ nhất. `sig_index` được
giới hạn tại 29, không quay về 0. Việc dịch không phụ thuộc giá trị chỉ số
cũ, kể cả dữ liệu từ firmware cũ đã quay vòng.

Không đổi cấu trúc EEPROM, vị trí 217 byte cấu hình, giao thức, bộ đếm TRY,
mật khẩu hoặc các nguồn cảm biến. App và server đang đọc đúng thứ tự mảng;
không cần sửa APK/C5 để xử lý lỗi này. Những bản ghi đã bị firmware cũ làm
mất không thể dựng lại; bản sửa giữ và dịch các bản ghi còn tồn tại.

## Kiểm chứng và trạng thái phát hành

- `python tools/test_history.py` chạy chính nhánh ghi lịch sử trong `main.c`:
  tái hiện lỗi trên mã cũ, đạt trên mã mới.
- Kiểm tra 320 lần ghi, khởi động lại bằng tiến trình mới với ảnh lưu ở
  lần 29/30/31, toàn bộ 256 giá trị chỉ số đã lưu, thời lượng 0 và uint32 lớn
  nhất, ghi EEPROM một lần khi kết thúc sự kiện và giữ nguyên cấu hình khác.
- `python tools/test_trigger.py` đạt: SIG vật lý, OP1/CL/OP2, HCF, ngưỡng
  nhiệt độ, relay 3 và mất cảm biến/kết nối.
- Đây là kiểm thử trên máy tính; **chưa biên dịch Keil, chưa có HEX mới,
  chưa nạp hoặc kiểm thử trên bo thật**. Bộ Keil C51 từng dùng ở
  `C:/Keil_v5` hiện không còn trên máy. Cần khôi phục bộ biên dịch có giấy
  phép phù hợp trước khi xuất HEX cho bản firmware lớn hơn 2 KB.

Project để build: `MS51_code/260502 add PIN/V2_Mini.uvproj`, target `V2_Mini`,
chip MS51FC0AE. Cần build đầy đủ, xác minh HEX không ghi vùng EEPROM từ
0x7F00, rồi mới phát hành để cập nhật qua cơ chế có bảo toàn cấu hình.
Không dùng HEX 3.7.6 cũ làm bản sửa lỗi này.
