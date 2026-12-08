# Quản lý nguồn phát triển Đảng · Nhóm 8

FastAPI, SQL Server 2022, JavaScript thuần. Phạm vi thống nhất gồm **6 mô đun**:

| Mô đun | Chức năng |
|---|---|
| Đăng nhập – Tài khoản | Đăng nhập/đăng xuất, đổi mật khẩu, quản lý tài khoản và chọn quyền nghiệp vụ |
| Danh mục học viên | Tìm kiếm, sắp xếp tên trước họ sau, thêm/sửa/xóa, nhập CSV, xem/cập nhật điểm |
| Nguồn phát triển Đảng | Tiêu chí, chỉ tiêu năm học, gợi ý có lý do, lập/sửa/xóa danh sách chưa duyệt, xét duyệt, ghi nhận bồi dưỡng |
| Báo cáo thống kê | Tổng hợp theo năm học/đơn vị, so sánh chỉ tiêu, in và xuất CSV |
| Nhật ký | Chọn tài khoản → phiên → thao tác, kiểm tra chuỗi băm, lịch sử đăng nhập |
| Quyền riêng tư | Giới hạn theo đơn vị/cá nhân, mã hóa kỷ luật, yêu cầu điều chỉnh có người khác duyệt |

Màn hình nguồn chia thành các tab Rà soát, Danh sách, Bồi dưỡng, Tiêu chí & chỉ tiêu. Kết quả học tập, đánh giá nguồn, thành viên danh sách, yêu cầu điều chỉnh và nhật ký mở trong popup. Có thể đóng bằng nút Đóng hoặc Escape; khi xem nhật ký một phiên, nút Quay lại trở về danh sách phiên. Form điều chỉnh chọn học viên/nội dung bằng tên, tự điền mã bản ghi. Form nhập CSV có nút tải tệp mẫu.

Nút nghiệp vụ chỉ hiện khi vai trò được cấp quyền tương ứng. Form bồi dưỡng chỉ chọn học viên đã trong nguồn và chưa có giấy chứng nhận. Khi xét danh sách, chi ủy thấy tên đợt và học viên ngay trong popup; chọn yêu cầu điều chỉnh phải nhập lý do. Form tài khoản đổi các trường bắt buộc theo vai trò, có gợi ý đơn vị và danh sách học viên. Học viên sử dụng mục **Thông tin của tôi**.

Nút **Thêm học viên** nằm cạnh nhập CSV trong danh mục. Khi nhập điểm từ popup của một học viên, tên học viên được cố định. Khi sửa điểm, mã học viên, năm học và học kỳ gắn với đúng bản ghi; API chặn chuyển sang đối tượng khác và chặn thêm trùng học kỳ.

Giữ 4 bước báo cáo 1.1–1.4. Các luồng thẩm tra, kết nạp, dự bị, danh mục đảng viên, đồng bộ ngoại tuyến và sao lưu qua ứng dụng đã được bỏ khỏi phạm vi.

## Chạy trên máy mới

Cài Python 3.13, SQL Server 2022 Express và ODBC Driver 17 for SQL Server. Tài khoản Windows chạy ứng dụng cần quyền tạo và sử dụng CSDL. Mở PowerShell tại dự án:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Mở http://127.0.0.1:8000. Lần đầu tạo **HTTT_NguonDang_Nhom8**, khóa mã hóa và dữ liệu demo: 18 học viên, 19 kết quả, 5 tài khoản, tiêu chí/chỉ tiêu đã duyệt, 1 học viên trong nguồn và đã bồi dưỡng. Có trường hợp điểm thấp, còn kỷ luật và điểm giảm.

Máy chủ khác: đặt `HTTT_SQL_SERVER`, `HTTT_DB_NAME`, `HTTT_ODBC_DRIVER` trong `.env`. Kết nối dùng Windows Authentication. `.env` chứa khóa bí mật và không đưa lên Git.

**Máy đã chạy bản cũ:** sửa `HTTT_DB_NAME=HTTT_NguonDang_Nhom8` trong `.env` rồi khởi động lại. Dữ liệu ở CSDL cũ vẫn được giữ. Bản này cài lược đồ gọn vào CSDL riêng, không nâng cấp tự động từ bản 44 bảng.

Cài bằng SQL thay cho ứng dụng tự tạo:

```powershell
sqlcmd -S . -E -b -f 65001 -v DatabaseName=HTTT_NguonDang_Nhom8 -i db\install_demo.sql
```

Bộ cài dừng nếu CSDL đã tồn tại. Tái xuất sau khi sửa dữ liệu/lược đồ: `python -m scripts.export_demo_sql`.

## Tài khoản demo

Mật khẩu chung: `Demo@12345`.

| Tài khoản | Phạm vi |
|---|---|
| `canbo1` | Học viên, điểm và đề xuất nguồn Đại đội 159, Tiểu đoàn 1 |
| `chiuy1` | Xét nguồn, tiêu chí/chỉ tiêu và yêu cầu điều chỉnh |
| `tochuc1` | Lập tiêu chí/chỉ tiêu, xem nguồn và thống kê toàn hệ thống |
| `hocvien1` | Dữ liệu của 202301201 và yêu cầu điều chỉnh |
| `admin` | Danh mục cơ bản, tài khoản, phân quyền và nhật ký |

Demo nhanh:

1. `canbo1` → **Nguồn phát triển Đảng**, năm `2026-2027`: chỉ tiêu 4, trong nguồn 1, còn thiếu 3; mã `202301210` có điểm giảm hơn 0,5.
2. Chọn **Đạt, chưa vào nguồn**, đánh dấu học viên → **Lập danh sách đã chọn** → nhập tên đợt và lưu.
3. `chiuy1` → **Xét duyệt** danh sách: thông qua hoặc yêu cầu điều chỉnh kèm lý do. Bản thông qua bị khóa.
4. `canbo1` ghi nhận bồi dưỡng, xem báo cáo và xuất CSV.
5. `admin` xem nhật ký theo tài khoản/phiên; `hocvien1` gửi yêu cầu sửa lớp, `chiuy1` xét duyệt.

Người và mã đều giả lập. Mã HV có 9 chữ số bắt đầu bằng `202`; demo K58–K61 dùng tiền tố 2022–2025. Đơn vị theo ví dụ người dùng: đại đội 158–161 thuộc Tiểu đoàn 1, 258–261 thuộc Tiểu đoàn 2, tương tự Tiểu đoàn 3–4; Hệ 3 có lớp DKNN. Các tên dùng minh họa, không khẳng định biên chế hiện hành.

## Hỗ trợ quyết định

Lấy kết quả kỳ gần nhất trong năm học; đối chiếu học tập, chỉ huy và rèn luyện với tiêu chí đã duyệt; loại người còn kỷ luật ở bất kỳ bản ghi kết quả nào. Thiếu điểm/tiêu chí được giải thích. Xếp gợi ý theo điểm học tập, chỉ huy, rèn luyện và mã HV; đánh dấu giảm trên 0,5 so với kỳ trước.

Số có thể bổ sung là số nhỏ hơn giữa số thiếu chỉ tiêu và số đạt chưa vào nguồn. Cán bộ chọn danh sách, chi ủy quyết định. Máy chủ kiểm tra lại khi tạo, sửa và xét thông qua. Đơn vị chưa có chỉ tiêu đã duyệt hiện chỉ tiêu 0.

## MVC

| Thư mục | Trách nhiệm theo BaseCore |
|---|---|
| `app/controllers/` | HTTP, phiên và quyền |
| `app/services/` | Nghiệp vụ, điều chỉnh và bảo mật |
| `app/models/` | Bước và trường nhập dùng chung |
| `app/repositories/` | SQL Server và dữ liệu demo |
| `web/` | View, form và gọi API |
| `db/` | Lược đồ gọn, dữ liệu, bộ cài SQL |

`source.py` dùng chung thuật toán đánh giá cho gợi ý, kiểm tra danh sách và thống kê. `workflow.py` xử lý 4 bước nguồn và nhật ký. `corrections.py` giới hạn trường sửa; người xử lý khác người gửi. Trigger khóa danh sách, kế hoạch và tiêu chí đã thông qua.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/browser_smoke.py
```

Pytest dùng CSDL riêng, kiểm tra nguồn, quyền, mã hóa, điều chỉnh và nhật ký. Kiểm tra trình duyệt cần ứng dụng đang chạy và Microsoft Edge; ảnh tại `data/qa/`.
