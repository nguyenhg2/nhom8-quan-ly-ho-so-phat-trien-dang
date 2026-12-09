# Quản lý nguồn phát triển Đảng · Nhóm 8

[Mục lục các trang frontend theo tài khoản](FRONTEND_MAP.md)

FastAPI, SQL Server 2022, JavaScript thuần. Các mô đun của ứng dụng:

| Mô đun | Chức năng |
|---|---|
| Đăng nhập – Tài khoản | Đăng nhập/đăng xuất, đổi mật khẩu, quản lý tài khoản và chọn quyền nghiệp vụ |
| Danh mục học viên | Tìm kiếm, sắp xếp tên trước họ sau, thêm/sửa/xóa, nhập CSV, xem/cập nhật điểm |
| Nguồn phát triển Đảng | Tiêu chí, chỉ tiêu năm học, gợi ý có lý do, lập/sửa/xóa danh sách chưa duyệt, xét duyệt, ghi nhận bồi dưỡng |
| Báo cáo thống kê | Tổng hợp theo năm học/đơn vị, so sánh chỉ tiêu, in và xuất Excel (.xls) |
| Nhật ký | Chọn tài khoản → phiên → thao tác, kiểm tra chuỗi băm, lịch sử đăng nhập |
| Yêu cầu điều chỉnh | Giới hạn theo đơn vị/cá nhân, mã hóa kỷ luật, yêu cầu điều chỉnh có người khác duyệt |
| Kiểm tra, đối chiếu | Đọc danh sách đã thông qua, xem nhật ký và ghi kết quả đối chiếu độc lập với dữ liệu nguồn |

Màn hình nguồn chia thành các tab Rà soát, Danh sách, Bồi dưỡng, Tiêu chí & chỉ tiêu. Kết quả học tập, đánh giá nguồn, thành viên danh sách, yêu cầu điều chỉnh và nhật ký mở trong popup. Có thể đóng bằng nút Đóng hoặc Escape; khi xem nhật ký một phiên, nút Quay lại trở về danh sách phiên. Form điều chỉnh chọn học viên/nội dung bằng tên, tự điền mã bản ghi. Form nhập CSV có nút tải tệp mẫu.

Danh mục có lọc khóa/đơn vị, tìm trên toàn bộ dữ liệu và phân trang 25 người; sắp xếp áp dụng cho toàn bộ kết quả tìm kiếm. Popup chọn học viên có tìm theo mã/tên, đếm số đã chọn, chọn các dòng đang lọc và bỏ chọn.

Nút nghiệp vụ chỉ hiện khi vai trò được cấp quyền tương ứng. Form bồi dưỡng chỉ chọn học viên đã trong nguồn và chưa có giấy chứng nhận. Khi xét danh sách, Chi ủy thấy tên đợt và học viên ngay trong popup; chọn yêu cầu điều chỉnh phải nhập lý do. Form tài khoản đổi các trường bắt buộc theo vai trò, có danh sách chọn đơn vị/học viên và ngày hết hạn cho tài khoản kiểm tra. Học viên sử dụng mục **Thông tin của tôi**.

Năm học và học kỳ nhập kết quả là danh sách chọn theo từng học viên. Nếu admin đang mở HK1/2026-2027, học viên nhập ngũ 2023 chỉ chọn năm 2023-2024, 2024-2025, 2025-2026 (HK1 hoặc HK2). Khi admin mở HK2/2026-2027, được chọn thêm năm 2026-2027 nhưng chỉ có HK1. API và CSV cùng chặn kỳ chưa kết thúc. Bản ghi cũ của kỳ chưa kết thúc vẫn xem được và bị khóa sửa.

Admin vào **Tài khoản → Học kỳ hiện tại → Chọn học kỳ**, chọn kỳ liền sau rồi áp dụng; không cần nhập ngày. Hệ thống ghi nhật ký người mở kỳ và chặn mở lùi/nhảy kỳ. Phải mở lần lượt HK1 → HK2 → HK1 năm tiếp theo.

Trường **Lớp** là combobox dùng danh mục `DANHMUCLOP`, lọc theo đơn vị và khóa. Áp dụng cho thêm/sửa học viên và yêu cầu điều chỉnh lớp; API, CSV và khóa ngoại CSDL cùng chặn lớp ngoài danh mục. Danh mục lớp được giữ lại ngay cả khi xóa học viên cuối cùng của lớp.

Nút **Thêm học viên** nằm cạnh nhập CSV trong danh mục. Khi nhập điểm từ popup của một học viên, tên học viên được cố định. Khi sửa điểm, mã học viên, năm học và học kỳ gắn với đúng bản ghi; API chặn chuyển sang đối tượng khác và chặn thêm trùng học kỳ.

Giữ 4 bước báo cáo 1.1–1.4. Các luồng thẩm tra, kết nạp, dự bị, danh mục đảng viên, đồng bộ ngoại tuyến và sao lưu qua ứng dụng đã được bỏ khỏi phạm vi.

## Chạy trên máy mới

Cài Python 3.13, SQL Server 2022 Express và ODBC Driver 17 for SQL Server. Tài khoản Windows chạy ứng dụng cần quyền tạo và sử dụng CSDL. Mở PowerShell tại dự án:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Mở http://127.0.0.1:8000. Lần đầu tạo **HTTT_NguonDang_Demo4**, khóa mã hóa và dữ liệu demo: **800 học viên, K58–K61 mỗi khóa đúng 200 người**, 3.920 kết quả học kỳ, 40 tài khoản, 17 kế hoạch đã duyệt, 26 danh sách nguồn, 13 giấy bồi dưỡng và 4 yêu cầu điều chỉnh đang chờ. Mỗi học viên có họ tên đầy đủ, ngày sinh, lớp, khóa và email giả lập. Có các trường hợp đủ điều kiện, thiếu một kỳ, một kỳ điểm thấp, đánh giá 508 thấp, rèn luyện chưa đạt, còn kỷ luật và điểm giảm.

Máy chủ khác: đặt `HTTT_SQL_SERVER`, `HTTT_DB_NAME`, `HTTT_ODBC_DRIVER` trong `.env`. Kết nối dùng Windows Authentication. `.env` chứa khóa bí mật và không đưa lên Git.

**Máy đã chạy bản cũ:** sửa `HTTT_DB_NAME=HTTT_NguonDang_Demo4` trong `.env` rồi khởi động lại. Bản hệ 4 dùng CSDL riêng; dữ liệu hệ 10 ở CSDL cũ được giữ nguyên. Ứng dụng không tự quy đổi kết quả học tập thang 10 của CSDL cũ sang thang 4.

Cài bằng SQL thay cho ứng dụng tự tạo:

```powershell
sqlcmd -S . -E -b -f 65001 -v DatabaseName=HTTT_NguonDang_Demo4 -i db\install_demo.sql
```

Bộ cài dừng nếu CSDL đã tồn tại. Chạy lệnh tại thư mục gốc dự án; `install_demo.sql` dùng chung `schema.sql`, `academic_period.sql`, `class_catalog.sql`, `inspections.sql`, `demo_data.sql` và `staff_roles.sql` qua SQLCMD. Tái xuất dữ liệu demo sau khi sửa bộ sinh: `python -m scripts.export_demo_sql`.

## Tài khoản demo

Mật khẩu chung: `Demo@12345`.

| Tài khoản | Phạm vi |
|---|---|
| `canbo1` | Học viên, điểm và đề xuất nguồn Đại đội 159, Tiểu đoàn 1 |
| `chiuy1` | Chi ủy: xem và xét nguồn trong Đại đội 159, Tiểu đoàn 1 |
| `tochuc1` | Ban Tổ chức – Phòng Chính trị: quản lý tiêu chí/chỉ tiêu, xử lý yêu cầu điều chỉnh, xem toàn Học viện |
| `hocvien1` | Chỉ xem thông tin, kết quả, tiến trình của 202301201; gửi yêu cầu điều chỉnh |
| `admin` | Xem danh mục cơ bản; quản lý tài khoản, phân quyền, học kỳ và nhật ký |
| `kiemtra1` | Tra cứu học viên, xem danh sách đã thông qua và nhật ký; ghi kết quả đối chiếu |

Có cán bộ và chi ủy cho tất cả đơn vị: `canbo158`/`chiuy158`, `canbo258`/`chiuy258`…; riêng Đại đội 159 dùng `canbo1`/`chiuy1`, Hệ 3 dùng `canboh3`/`chiuyh3`. Học viên khóa khác có `hocvien58`, `hocvien60`, `hocvien61`. Bộ demo có 41 tài khoản thuộc đủ 6 vai trò.

Chỉ cán bộ quản lý được thêm, sửa, xóa học viên và cập nhật kết quả trong đơn vị mình. Chi ủy xem và xét danh sách nguồn trong đơn vị. Cán bộ tổ chức xem toàn Học viện, quản lý và thông qua tiêu chí/chỉ tiêu, xử lý yêu cầu điều chỉnh; người duyệt điều chỉnh phải khác người gửi. Admin quản lý hệ thống và không duyệt thay nghiệp vụ. Học viên không tự sửa thông tin gốc; dữ liệu và yêu cầu điều chỉnh luôn gắn đúng mã học viên của phiên đăng nhập.

Tài khoản kiểm tra phải có ngày hết hạn; hết hạn chặn cả đăng nhập mới và phiên đang mở. Tài khoản demo `kiemtra1` có hiệu lực 30 ngày từ khi cài đặt/nâng cấp. Kết quả đối chiếu chỉ ghi cho danh sách đã thông qua, lưu riêng cùng người kiểm tra và thời gian; không sửa dữ liệu nguồn. Chức năng này và nhật ký có kiểm tra quyền ở API.

Khi cập nhật bản từng dùng vai trò Phòng CT riêng (`pct`), `staff_roles.sql` khôi phục Chi ủy theo đơn vị của tài khoản cán bộ tương ứng, đổi `pct1` về `chiuy1`, giữ nguyên mã tài khoản/mật khẩu và các quyền đã cấp/thu hồi. Tài khoản không xác định được đơn vị bị khóa để admin chọn phạm vi. Bốn tài khoản học viên demo bị khóa ở bản trước được khôi phục một lần; lần khởi động sau giữ nguyên trạng thái khóa do admin chọn. Dữ liệu học viên và lịch sử thao tác được giữ nguyên.

Demo nhanh:

1. `canbo1` → **Nguồn phát triển Đảng**, năm `2026-2027`, học kỳ 1: chỉ tiêu 12, trong nguồn 3, còn thiếu 9; mã `202301210` có điểm giảm hơn 0,5.
2. Chọn **Đạt, chưa vào nguồn**, đánh dấu học viên → **Lập danh sách đã chọn** → nhập tên đợt và lưu.
3. `chiuy1` → **Xét duyệt** danh sách: thông qua hoặc yêu cầu điều chỉnh kèm lý do. Bản thông qua bị khóa.
4. `canbo1` ghi nhận bồi dưỡng, xem báo cáo và xuất Excel (.xls).
5. `hocvien1` xem hồ sơ của mình, gửi yêu cầu điều chỉnh; `tochuc1` xử lý theo giấy tờ đối chiếu.
6. `kiemtra1` → **Kiểm tra, đối chiếu**, chọn danh sách đã thông qua → **Ghi đối chiếu**; xem **Nhật ký** theo tài khoản/phiên. `admin` tạo tài khoản kiểm tra và chọn ngày hết hạn.

Người và mã đều giả lập. Mã HV có 9 chữ số bắt đầu bằng `202`; demo K58–K61 dùng tiền tố 2022–2025. Đơn vị theo ví dụ người dùng: đại đội 158–161 thuộc Tiểu đoàn 1, 258–261 thuộc Tiểu đoàn 2, tương tự Tiểu đoàn 3–4; Hệ 3 có lớp DKNN. Các tên dùng minh họa, không khẳng định biên chế hiện hành.

## Hỗ trợ quyết định

**Kết quả học tập** đo trên **thang 4 (0–4)**; **Đánh giá 508** đo trên **thang 10 (0–10)**. Cả hai cho phép tối đa 2 chữ số thập phân. Hệ thống tự suy ra xếp loại học tập: xuất sắc từ 3,60; giỏi từ 3,20; khá từ 2,50; trung bình từ 2,00; còn lại yếu.

Xét **đúng 3 học kỳ liên tiếp đã kết thúc, tính đến kỳ đã chọn và giới hạn bởi kỳ hiện tại admin mở**. Ví dụ đang HK1/2026-2027 thì dùng HK2/2025-2026, HK1/2025-2026, HK2/2024-2025; mở HK2/2026-2027 thì dùng HK1/2026-2027, HK2/2025-2026, HK1/2025-2026. Phải đủ cả 3 kỳ và **từng kỳ** đều đạt ngưỡng kết quả học tập, đánh giá 508, rèn luyện; thiếu kỳ nào thì không lấy kỳ cũ hơn thay thế. Tiêu chí demo là kết quả học tập ≥2,50/4, đánh giá 508 ≥6,25/10, rèn luyện từ Khá cho cả 3 kỳ. Loại người còn thời hạn kỷ luật. Popup đánh giá hiển thị từng kỳ và lý do chưa đạt.

Điểm trung bình 3 kỳ chỉ phục vụ hiển thị/sắp xếp gợi ý, không thay thế điều kiện đạt từng kỳ. Xếp gợi ý theo trung bình học tập, điểm đánh giá 508 thấp nhất, rèn luyện thấp nhất và mã HV; đánh dấu giảm trên 0,5 so với kỳ liền trước. Khi thông qua nguồn, cả 3 kỳ liên quan bị khóa sửa/xóa. Kỳ đang dùng trong danh sách chờ duyệt cũng không được xóa. Mốc kết quả được lưu theo từng danh sách để không tự thay đổi khi admin mở kỳ mới. Danh sách đã duyệt từ bản cũ giữ nguyên mốc kết quả lịch sử.

Trong CSV và API, cột `DiemTB` là kết quả học tập, `DiemChiHuy` là đánh giá 508. Tên cột được giữ để các tệp CSV cũ tiếp tục sử dụng; giá trị phải đúng thang mới.

Khi khởi động với CSDL bản trước đang giới hạn cả hai ở thang 4, ứng dụng tự nâng riêng đánh giá 508 và ngưỡng tương ứng lên thang 10 bằng hệ số 2,5, thực hiện một lần trong giao dịch. Kết quả học tập giữ nguyên.

Số có thể bổ sung là số nhỏ hơn giữa số thiếu chỉ tiêu và số đạt chưa vào nguồn. Cán bộ chọn danh sách, Chi ủy quyết định. Máy chủ kiểm tra lại khi tạo, sửa và xét thông qua. Đơn vị chưa có chỉ tiêu đã duyệt hiện chỉ tiêu 0.

## MVC

| Thư mục | Trách nhiệm theo BaseCore |
|---|---|
| `app/controllers/` | HTTP, phiên và quyền |
| `app/services/` | Nghiệp vụ, điều chỉnh và bảo mật |
| `app/models/` | Bước và trường nhập dùng chung |
| `app/repositories/` | SQL Server và dữ liệu demo |
| `web/` | View, form và gọi API |
| `db/` | Lược đồ gọn, dữ liệu, bộ cài SQL |

`validation.py` dùng chung ràng buộc cho form, API, CSV và yêu cầu điều chỉnh: mã/khóa/đơn vị phải khớp, họ tên đầy đủ, bắt buộc ngày sinh/lớp/khóa, email hợp lệ, năm học liên tiếp, không nhập điểm ngoài thang hoặc số không hữu hạn. CSV báo rõ dòng và lý do lỗi. Không xóa học viên đã có điểm/danh sách/tài khoản liên quan.

`source.py` dùng chung thuật toán đánh giá cho gợi ý, kiểm tra danh sách và thống kê. `workflow.py` xử lý 4 bước nguồn và nhật ký. `corrections.py` giới hạn trường sửa; người xử lý khác người gửi. Trigger khóa danh sách, kế hoạch và tiêu chí đã thông qua.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/browser_smoke.py
```

Pytest dùng CSDL riêng, kiểm tra nguồn, quyền, mã hóa, điều chỉnh và nhật ký. Kiểm tra trình duyệt cần ứng dụng đang chạy và Microsoft Edge; ảnh tại `data/qa/`.
