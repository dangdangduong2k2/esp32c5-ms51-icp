# MS51 STOP/START — SDCC R1

Firmware MS51 mới được biên dịch bằng SDCC miễn phí, không cần license Keil.
Đây là bản chuyển trình biên dịch để thử nghiệm; chưa nạp và đo trên mạch thật.

## Chức năng và dữ liệu

- STOP tắt cả hai màn hình TM1650, tắt ba relay và dừng các bộ đếm hoạt động,
  TRY và mật khẩu. UART, ADC và watchdog tiếp tục chạy để nhận START/lệnh từ app.
- START chạy lại từ đầu chu trình đang chọn; giữ thời gian TRY/PIN đã sử dụng.
- Giữ định dạng EEPROM 248 byte và gói cấu hình C5 217 byte, kể cả lịch sử,
  quyền chỉnh, mật khẩu, biên nhận gia hạn và phần thời gian lẻ khi STOP.
- Không đổi chân phần cứng C5. HEX này dành cho MS51 32 KB/2 KB XRAM của dự án.
- STOP từ app cần app và C5 có hỗ trợ lệnh STOP/START đã build trong đợt 3.7.19.
  File HEX riêng không tự cập nhật app, C5 hoặc máy chủ.

## Build

Công cụ đã dùng: SDCC 4.6.0 #16555, `mcs51`, model SMALL. Bộ chính thức:
<https://sourceforge.net/projects/sdcc/files/sdcc-win64/4.6.0/>

Ví dụ PowerShell từ gốc repository; thư mục output phải mới/rỗng:

```powershell
python tools/build_ms51_sdcc.py `
  --compiler 'D:/Codex/Documents/toolchains/sdcc-4.6.0/bin/sdcc.exe' `
  --output 'D:/Codex/Documents/ms51-build-new'
```

Kết quả `MS51-STOP.hex` chỉ được tạo sau khi biên dịch, liên kết và kiểm tra
HEX/assembly thành công. Script giữ log, map, memory report và SHA-256 source.
Không lấy HEX cũ trong `Objects/` của project Keil để thay thế.

Startup `ms51_crtxinit.asm` dùng hai DPTR của MS51 để chép dữ liệu khởi tạo vào
XRAM, tránh phụ thuộc cơ chế phân trang P2 của 8051 cổ điển. Không sử dụng PSEG.
Timer0 phục vụ delay, Timer1 là tick và Timer3 tạo baud UART như thiết kế cũ.
Mã runtime SDCC được giữ thông báo bản quyền và ngoại lệ liên kết trong source;
bản GPL kèm ở `COPYING-SDCC-runtime.txt`.

## Bộ nhớ và kiểm tra

R1 dùng phạm vi code 32.477/32.512 byte, XRAM 1.661/2.048 byte. Stack được dành
100 byte; phân tích tĩnh ước tính tối đa 60 byte gồm ngắt UART. Vùng EEPROM
`0x7F00..0x7FFF` không có trong HEX. Code chỉ còn 35 byte trống, nên mọi thay đổi
sau này bắt buộc build và kiểm tra lại giới hạn, không tăng giới hạn linker.

Các kiểm tra đã đạt:

- Bảy bộ kiểm thử host: STOP, lịch sử, quyền chọn mode, nhiệt/SIG, đếm giờ,
  gia hạn và dữ liệu EEPROM.
- Golden vectors cho toàn bộ 248 byte và 120 trường dữ liệu; chạy cả bằng
  SDCC trên mô phỏng 8051.
- Đối chiếu trước/sau tối ưu: 400.000 trạng thái chu trình/menu; 216.396 gói
  cấu hình; 32.768 trường hợp quyền; 64.000 lần áp dụng cấu hình offline;
  12.288 trường hợp xử lý lệnh UART.
- 65.536 bộ dữ liệu ghi TM1650, gồm STOP; hiển thị ST và giới hạn mật khẩu.
- 410 tình huống khởi tạo XRAM bằng mô phỏng lệnh, gồm kiểm tra mã thực trong HEX.
- Kiểm tra vector ngắt, timed-access, đọc tick nguyên vẹn và giới hạn bộ nhớ.

Xem `tools/MS51-TESTS.md` để chạy lại. Các phép mô phỏng/đối chiếu phần mềm
không thay thế đo timing và kiểm tra các chân relay trên mạch thật.

## Nạp thử

Chọn file `MS51-STOP-SDCC-R1.hex` cho MS51, có thể cấp qua luồng OTA MS51 hiện có
hoặc dùng programmer tương thích. Đây không phải file BIN của ESP32-C5.
Giữ cấu hình/EEPROM khi nạp; không chọn Erase All nếu muốn giữ dữ liệu hiện có.
Chưa tự nạp, cấp OTA hoặc triển khai máy chủ trong lần chuyển compiler này.

Nên thử trên một bo trước: khởi động lạnh, cả hai màn hình, đọc/lưu cấu hình,
STOP khi đang chạy, START, ngắt/kết nối lại app và tắt/bật nguồn khi STOP để
xác nhận relay và thời gian TRY/PIN đúng trên phần cứng thực tế.
