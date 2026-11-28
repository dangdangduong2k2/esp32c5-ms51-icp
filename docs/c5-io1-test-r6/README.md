# C5 IO1 TEST R6 — gói thử riêng, 28/11/2026

Gói này được tạo theo yêu cầu riêng cho phần cứng **DAT IO2 / CLK IO3 /
RS IO4 / NTC 10k IO1**. Không phải gói nạp cho bo chuẩn DAT1/CLK0/RS3.
Mặc định phần cứng chuẩn trong repository không thay đổi.

## Cảm biến và app

- Chỉ bật ADC1 channel 0 (GPIO1), NTC 10k B3950 xuống GND, điện trở kéo lên
  10k tới 3,3 V. GPIO4 là reset MS51, tuyệt đối không dùng làm ADC 50k.
- Giữ phân vai mới: **động cơ/an toàn dùng 50k; giám sát/xả đá dùng 10k/20k**.
  Trên bo IO1, chỉ 10k có thật, vì vậy chỉ có giám sát/xả đá theo nhiệt độ.
  Thiếu 50k: không có số nhiệt độ động cơ, không cho bật ngưỡng an toàn.
  Không giả lập 20k/50k bằng số đo 10k.
- Dùng APK **ThuầnPhongvlog 3.7.18** kèm theo. APK cài đè, giữ chữ ký cũ và
  dùng được cả bo chuẩn. Nút đổi sang 20k bị ẩn khi bo báo không có đầu vào
  20k. Cảm biến có đầu vào thật nhưng bị rút/lỗi vẫn được xử lý là mất số đo.
- C5 cho phép lưu riêng ngưỡng xả đá dù không có 50k. Lệnh bật an toàn hoặc
  chọn 20k không tồn tại bị từ chối. Dưới ngưỡng xả đá thì relay3 bật; cảm
  biến lỗi/mất mẫu thì bỏ tác động nhiệt và trả relay3 về logic MS51.
- Khi giữ NVS từ bản có 20k, các số ngưỡng được giữ, chọn đầu vào 10k hiện
  có nhưng **xả đá tắt cho đến khi người dùng lưu lại**. An toàn 50k luôn
  tắt trên IO1. Không tự ghi lại NVS khi khởi động hoặc tạo số đo giả.
- BLE điều khiển cục bộ không cần Internet; quyền/chức năng vẫn theo MS51.
  Wi-Fi/cloud tiếp tục dùng VPS hiện tại. Không mở toàn bộ quyền một cách cố định.

## Nạp đúng 3 file

ESP32-C5, **flash 4 MB, DIO, 80 MHz**. Map này nằm trong 4 MB và chạy được
trên chip có flash lớn hơn. Flash 4 MB khác với RAM; tăng flash không sửa
được lỗi thiếu RAM khi đang nhận tệp.

| Địa chỉ | File |
|---|---|
| `0x2000` | `bootloader.bin` |
| `0x8000` | `partition-table.bin` |
| `0x10000` | `ESP32-C5-IO1-TEST-R6-app.bin` |

Không chọn **Erase All**. Không ghi file vào NVS `0x9000–0xEFFF`, vùng chứa
Wi-Fi/ghép BLE/cấu hình. Chỉ nạp gói vào bo đúng sơ đồ IO1. Firmware không
tự nạp MS51 khi khởi động (`MS51_AUTO_PROGRAM` tắt). Nếu nạp xong bo vẫn ở
chế độ download, nhấn rồi thả RESET/EN, không giữ BOOT.

Các phân vùng: app 2 MB tại 0x10000, kho MS51 tại 0x210000, phục hồi tại
0x224000; kết thúc 0x235000, nhỏ hơn 0x400000. `manifest.json`, `sdkconfig`
và `SHA256SUMS.txt` trong ZIP ghi đúng cấu hình/kích thước/hash của file nạp.

## Các lỗi đã xử lý và kiểm chứng

- Giữ luồng nhận HEX bằng bộ đệm 4 KB và lưu flash, không quay lại kiểu
  giữ cả tệp HEX trong RAM. Giữ hai slot và journal phục hồi MS51.
- Giữ cấu hình RAM của bản chuẩn đã sửa: NimBLE một kết nối, các pool nhỏ,
  Wi-Fi 6/16/16 buffer, tắt ba tối ưu Wi-Fi IRAM, TLS cấp bộ đệm động.
- BLE quảng bá lỗi tạm thời sẽ tự thử lại sau 0,5/1/2/4 giây, tối đa 4 giây
  giữa các lần thử. Dừng thử khi đã kết nối; reset host sẽ chờ đồng bộ rồi
  quảng bá lại. Loại callback/lệnh thuộc phiên cũ, giải phóng tài nguyên
  điều khiển khi khởi tạo thất bại; không thêm task BLE mới hoặc lặp khởi tạo stack.
- Giữ bản vá clock UART0 cho USB reset trên C5 revision <=1.0, chỉ trong
  component chép riêng vào thư mục build, không sửa SDK dùng chung.
- Host tests đạt: HEX/BIN đầy 32 KB, HEX MS51 3.7.6 thật, cấp phát 4 KB,
  cắt tải/ghi ở các điểm kiểm tra, khởi động lại, phục hồi/rollback, mất dây,
  hỏng dữ liệu, chip khóa không tự mass-erase, đồng bộ giờ và chống phát lại.
- BLE lifecycle tests chạy chính hàm production với lỗi giả lập: quảng bá
  lỗi rồi hồi phục, phiên cũ, reset/resync, kết nối/ngắt và cleanup khởi tạo.
- Host test nguồn cảm biến đạt cho **cả bản chuẩn và IO1**, cấu hình lưu v1–v5,
  lỗi NVS, cảm biến hỏng và capability hết hạn.
- APK: build + lint + instrumentation managed/BLE đạt. Đã thử lưu ngưỡng
  IO1 qua transport giả lập, thiếu 20k/50k, mất cảm biến và hạn chế tương ứng
  ở chế độ Internet; preview 375dp và 360dp/font lớn đạt.

**Đây là gói gửi test. Chưa nạp bo IO1 thật trong tác vụ này; chưa đo heap
thực tế khi BLE + Wi-Fi cùng hoạt động hoặc kiểm thử RF/relay chạy lâu.**
Không coi kết quả mô phỏng là cam kết không có lỗi phần cứng/mất điện.

## Phiên bản MS51 và lỗi lịch sử

Các chức năng điều khiển offline cần firmware MS51 có `local_settings`
capability. **MS51-Usage-3.7.6.hex** là bản đã build tương thích đang có;
chỉ nhìn thấy số trên app không chứng minh MS51 cũ hỗ trợ nhận lệnh.
Không cần nạp lại MS51 nếu đã dùng đúng bản tương thích này.

Bản sửa lịch sử L00–L29 đã nằm trong mã nguồn MS51 nhưng **chưa có HEX mới**
vì Keil C51 chưa được khôi phục. Gói C5 này không thể thay mã chạy trên MS51
và không được giới thiệu như đã sửa lịch sử trên bo. HEX 3.7.6 cũ không chứa
bản sửa lịch sử. Dùng quy trình cập nhật bảo toàn cấu hình khi nạp MS51.

## Build lại mã nguồn

Với ESP-IDF 6.0 và công cụ đã cài, chạy từ repository:

```powershell
powershell -ExecutionPolicy Bypass -File tools/build-c5-io1-test.ps1 -WorkRoot D:\Codex\Documents\io1-rebuild\work
```

Script tạo source/config riêng, khóa đúng chân và 4 MB, tắt các ADC còn lại,
tắt auto-program, giữ BLE/TLS tối ưu RAM và kiểm tra config sau build.
Test hồi quy: `tools/test_safety_config.py`, `tests/ble/test_lifecycle.py`,
`tests/image/*_test.c`, `tests/programmer/lock_test.c`,
`tests/programmer/cloud_time_test.c`, cùng instrumentation Android `mode=ble`.
