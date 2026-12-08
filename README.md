# Hệ thống quản lý hồ sơ phát triển Đảng — Nhóm 8

Ứng dụng web nội bộ theo báo cáo `Nhom8_QL_HoSoPhatTrienDang.docx` (bản mới nhất hiện có trong thư mục tải xuống, sửa ngày 08/12/2026). Giao diện tiếng Việt, API FastAPI và CSDL SQL Server. Dữ liệu mẫu hoàn toàn giả lập.

## Chạy tại máy hiện tại

Yêu cầu Python 3.13, SQL Server 2022 Express đang chạy trên máy, ODBC Driver 17 for SQL Server và tài khoản Windows có quyền tạo CSDL. Từ thư mục dự án trong PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Mở `http://127.0.0.1:8000`. Lần chạy đầu tạo CSDL `HTTT_PhatTrienDang_Nhom8`, chạy các migration, tạo khóa mã hóa và dữ liệu mẫu. Nếu SQL Server ở máy khác, đặt `HTTT_SQL_SERVER` trong `.env`; cũng có thể đặt `HTTT_DB_NAME` và `HTTT_ODBC_DRIVER`. Kết nối dùng Windows Integrated Authentication. `.env` chứa khóa bí mật được tạo tự động; cần giữ riêng tư và sao lưu an toàn cùng CSDL. Không dùng tài khoản quản trị SQL Server cho triển khai thật.

### Cài CSDL trực tiếp bằng tệp SQL

Tệp [db/install_demo.sql](db/install_demo.sql) là bản xuất **đầy đủ để cài demo độc lập**, gồm 44 bảng, khóa và ràng buộc, view, trigger, 12 migration đã ghi nhận cùng 18 học viên, 6 đảng viên, 5 tài khoản, 23 quyền và kết quả học tập. Dữ liệu trong tệp đều giả lập. Trên máy khác, cài SQL Server và `sqlcmd`, đăng nhập Windows bằng tài khoản được phép tạo CSDL, rồi từ thư mục dự án chạy:

```powershell
sqlcmd -S . -E -b -f 65001 -v DatabaseName=HTTT_PhatTrienDang_Nhom8 -i db\install_demo.sql
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Đổi `-S .` thành tên máy chủ SQL Server nếu cần; đặt `HTTT_SQL_SERVER` tương ứng trong `.env`. Muốn dùng tên CSDL khác, đổi `DatabaseName` trong lệnh và đặt `HTTT_DB_NAME` cùng giá trị. Bộ cài sẽ dừng nếu CSDL đã tồn tại, tránh ghi đè dữ liệu. Sau khi cài bằng SQL, ứng dụng nhận diện dữ liệu và migration đã có, không nhập lại bản mẫu từ Python. Tài khoản đăng nhập được liệt kê bên dưới, mật khẩu `Demo@12345`. Để tái xuất tệp sau khi thêm migration, chạy `.\.venv\Scripts\python.exe -m scripts.export_demo_sql` và đưa tệp SQL mới lên GitHub.

Muốn dùng bộ dữ liệu giả lập đúng quy mô phụ lục báo cáo để đo tải, chạy **một lần trên CSDL demo vừa cài**:

```powershell
sqlcmd -S . -E -b -f 65001 -v DatabaseName=HTTT_PhatTrienDang_Nhom8 -i db\load_test_data.sql
```

Tệp SQL này nâng tổng số lên **3.000 học viên, 400 đảng viên, 18.000 kết quả học tập rèn luyện** cho ba năm học. Nó từ chối chạy trên CSDL đã có hồ sơ bổ sung để tránh trộn dữ liệu; dùng CSDL demo riêng khi đo tải.

### Dữ liệu minh họa theo cơ cấu Học viện

Học viên có họ tên đầy đủ, ngày sinh, lớp, đơn vị quản lý, khóa học, email `example.test` và điểm/xếp loại tương ứng. Form thêm học viên và nhập CSV chỉ nhận mã gồm 9 chữ số bắt đầu bằng `202`. Trong bộ demo, K58 dùng mã bắt đầu `2022`, K59 là `2023`, K60 là `2024`, K61 là `2025`. Hai số cuối đại đội là khóa như quy tắc người dùng cung cấp:

| Đơn vị | Đại đội trong bộ demo (K58–K61) | Lớp minh họa |
|---|---|---|
| Tiểu đoàn 1 | 158, 159, 160, 161 | CNTT3 |
| Tiểu đoàn 2 | 258, 259, 260, 261 | Đạn 1 |
| Tiểu đoàn 3 | 358, 359, 360, 361 | Thông tin |
| Tiểu đoàn 4 | 458, 459, 460, 461 | Xe máy công binh |
| Hệ 3 | Không đánh số đại đội theo khóa | DKNN |

Ví dụ `258` do người dùng đưa ra tương ứng Tiểu đoàn 2, K58 và đã có trong dữ liệu mẫu. Nguồn công khai xác nhận cách gọi một số đơn vị ở các thời điểm khác nhau: [Đại đội 159, Tiểu đoàn 1](https://inict.mta.edu.vn/news/6fb234ab-a9c0-440e-85ba-d4e4d0a0219b), [Đại đội 353, Tiểu đoàn 3](https://www.qdnd.vn/giao-duc-khoa-hoc/nha-truong-quan-doi/xung-dang-voi-danh-xung-nguoi-thay-thu-hai-711876), [Đại đội 454, Tiểu đoàn 4](https://www.qdnd.vn/giao-duc-khoa-hoc/nha-truong-quan-doi/day-manh-phong-trao-nghien-cuu-khoa-hoc-tai-hoc-vien-ky-thuat-quan-su-703472) và [Hệ 3 quản lý học viên dự khóa đi nước ngoài](https://www.qdnd.vn/giao-duc-khoa-hoc/nha-truong-quan-doi/nang-cao-cong-tac-quan-ly-ren-luyen-hoc-vien-du-khoa-805971). Các mã đại đội K58–K61 chưa được nguồn công khai xác nhận riêng được suy ra từ quy tắc trên để trình diễn; bảng không khẳng định biên chế lớp hiện hành. Tên người, ngày sinh, mã học viên và email đều giả lập. Nếu đã có CSDL demo cũ, cài bản SQL mới bằng tên CSDL khác để giữ nguyên dữ liệu cũ.

Để thêm bốn hồ sơ giả lập ở các giai đoạn nguồn, thẩm tra, dự bị và chính thức, chạy một lần sau khi ứng dụng khởi tạo CSDL:

```powershell
.\.venv\Scripts\python.exe -m scripts.seed_demo_cases
```

Lệnh có thể chạy lại mà không nhân đôi dữ liệu; chỉ nhận CSDL có tài khoản và học viên mẫu của bản demo.

| Vai trò | Tài khoản mẫu |
|---|---|
| Cán bộ quản lý học viên | `canbo1` |
| Chi ủy | `chiuy1` |
| Cán bộ tổ chức | `tochuc1` |
| Học viên | `hocvien1` |
| Quản trị | `admin` |

Mật khẩu mẫu chung: `Demo@12345`. Đổi ngay sau khi đăng nhập. Các tài khoản này chỉ phục vụ trình diễn.

### Kịch bản trình bày nhanh

Sau khi chạy `scripts.seed_demo_cases`, mở `http://127.0.0.1:8000` và tìm theo mã trong trang **Hồ sơ học viên**:

| Mã giả lập | Giai đoạn để trình bày |
|---|---|
| `202301221` | Danh sách nguồn đã được chi ủy thông qua |
| `202301222` | Đơn, lý lịch và phiếu thẩm tra xác minh |
| `202301223` | Quyết định kết nạp, lễ kết nạp và dự bị |
| `202301224` | Bản tự kiểm điểm, nghị quyết và quyết định chính thức |

Đăng nhập `canbo1` để xem tiêu chí nguồn, điểm và danh sách; `chiuy1` để xem hồ sơ chi bộ; `tochuc1` để xem thẩm tra, quyết định và tạo báo cáo 3.7; `admin` để xem phân quyền, nhật ký và sao lưu. Mỗi văn bản trong chi tiết hồ sơ có liên kết **In văn bản**; số liệu nhạy cảm chỉ hiện theo quyền. Trình bày MVC theo bảng đối chiếu ở mục **Cấu trúc** bên dưới, rồi chạy `.\.venv\Scripts\python.exe -m pytest -q` sau khi cài `requirements-dev.txt` để minh họa các ca nghiệp vụ và phân quyền.

## Phạm vi đã triển khai

- Toàn bộ 23 chức năng đánh số 1.1–3.7 của báo cáo, theo ba giai đoạn: nguồn và hồ sơ đầu vào; thẩm tra và kết nạp; dự bị, chính thức và báo cáo. Form được tạo theo quyền của từng vai trò. Một số bước yêu cầu tải PDF, PNG hoặc JPEG trước khi lưu. Lý lịch lưu được dân tộc, hoàn cảnh kinh tế và từng thân nhân; phiếu xác minh lưu được nhiều nội dung chi tiết. Mốc cùng học tập 12 tháng áp dụng cho đảng viên viết giấy giới thiệu ở bước 1.8, không áp dụng cho người được phân công giúp đỡ ở bước 2.8.
- Danh mục học viên và đảng viên có thêm, sửa, xóa bản ghi chưa gắn hồ sơ; danh sách nguồn được sửa/xóa trước khi duyệt và kiểm tra phiên bản để tránh ghi đè; nhập học viên và kết quả học tập theo lô CSV, báo lỗi từng dòng; tiêu chí gợi ý nguồn gồm điểm trung bình, năng lực chỉ huy, xếp loại rèn luyện và thời hạn kỷ luật; kế hoạch, mốc theo học viên, độ lệch thực tế; cảnh báo hạn 60/30 ngày làm việc và 12 tháng dự bị có nút xác nhận đã xem, lưu người xử lý. Trạng thái hồ sơ được suy ra từ các bản ghi nghiệp vụ.
- Danh mục học viên, đảng viên và hồ sơ có tìm theo mã/họ tên và sắp xếp theo trường trên toàn bộ kết quả trong phạm vi được xem; sắp xếp họ tên theo tên, rồi họ và tên đệm. Các bảng khác có lọc và sắp xếp những dòng đang hiển thị. Admin chọn vai trò, đánh dấu các bước nghiệp vụ được phép rồi lưu cùng lúc; mỗi bước chỉ cấp cho vai trò phụ trách theo quy trình. Admin thêm/sửa danh mục, chỉ xóa bản ghi chưa có dữ liệu liên quan; quản lý tài khoản, vai trò/phạm vi và vô hiệu hóa tài khoản thay cho xóa vật lý. Admin không xem nội dung hồ sơ nhạy cảm hoặc thực hiện bước duyệt/thẩm định.
- Tiêu chí xét và kế hoạch được sửa/xóa khi chưa duyệt; kế hoạch đã có mốc không được đổi đơn vị. Bản đã duyệt bị khóa để số liệu báo cáo và gợi ý nguồn giữ nhất quán.
- Kết quả học tập được sửa trực tiếp từ hồ sơ bằng form 1.1. Chỉ cán bộ đúng đơn vị được xóa bản nhập nhầm; kết quả đã gắn danh sách nguồn hoặc yêu cầu thu thập không thể xóa.
- Phân quyền theo vai trò và đơn vị; học viên chỉ xem hồ sơ của mình; khóa nghị quyết đã duyệt bằng trigger; kiểm phiếu ít nhất 2/3 **tổng** đảng viên chính thức; mã hóa AES-256 trường lý lịch, nội dung xác minh thân nhân và hình thức kỷ luật trong SQL Server (cán bộ tổ chức được xem bản giải mã); nhật ký thao tác có chuỗi băm và mã phiên. Admin chọn tài khoản, rồi chọn phiên để xem thao tác, có thể tải thêm theo trang. Các bản ghi cũ trước migration 013 không thể xác định lại phiên và được nhóm là dữ liệu cũ; lịch sử đăng nhập vẫn hiển thị riêng.
- Hàng đợi thao tác khi mất mạng được mã hóa AES-GCM trong trình duyệt. Sửa danh sách nguồn ngoại tuyến gửi kèm phiên bản gốc để phát hiện hai máy sửa cùng một danh sách; đồng bộ có mã chống gửi lặp. Cán bộ xem xung đột theo đơn vị trên trang tài khoản, ghi lý do xác nhận đã xem xét; thao tác cũ không tự ghi đè. Sao lưu đầy đủ dùng AES-GCM, SHA-256, `RESTORE VERIFYONLY`, phục hồi thử vào CSDL tạm và `DBCC CHECKDB`.
- Báo cáo lưu trong CSDL, in qua trình duyệt, xuất CSV báo cáo, danh sách kết nạp và số liệu giả danh. Chi tiết hồ sơ hiện các văn bản nghiệp vụ được phép xem; có thể in bản tổng hợp hoặc từng văn bản với đúng quyền xem và trường nhạy cảm được che. Học viên không thấy ý kiến nội bộ. Yêu cầu điều chỉnh chỉ rõ bảng, khóa bản ghi, trường và giá trị mới; người xử lý khác người gửi, bắt buộc ghi lý do. Chấp thuận sẽ cập nhật bản ghi và mã kiểm tra trong một giao tác, ghi nhật ký, còn nghị quyết tiếp tục bị khóa khi sửa trực tiếp.
- Chỉ tiêu trong báo cáo chỉ tính kế hoạch đã duyệt có năm học giao với kỳ báo cáo; năm học được tính từ ngày 01/09 đến 31/08 năm sau.
- Cảnh báo `THIEU_HS` và `LECH_KH` dẫn tới phiếu thu thập bổ sung. Cán bộ ghi số văn bản đã ký, hạn trả lời, in phiếu để chuyển qua quy trình giấy và liên kết kết quả đã nhập ở bước 1.1 hoặc 2.1. CSDL dùng lại `YEUCAUDIEUCHINH`, phân biệt yêu cầu điều chỉnh với yêu cầu thu thập; phạm vi đơn vị và bản ghi kết quả được kiểm tra trên máy chủ.
- Cán bộ tổ chức ghi nhận hồ sơ không kết nạp kèm ngày kết thúc và lý do. Tác vụ `retention` xóa trường lý lịch, xác minh và kỷ luật nhạy cảm sau 24 tháng; ghi nhật ký, bỏ qua hồ sơ đã kết nạp và không xóa lặp.
- SQL Server có view `V_TIENTRINH_HOSO`, `V_LECH_KEHOACH` và `V_TONGHOP_NGUON` để các màn hình dùng chung cách tính tiến trình, độ lệch kế hoạch và chỉ số nguồn. `SCHEMA_MIGRATIONS` ghi từng bản nâng cấp đã áp dụng; bản cũ không bị chạy lại mỗi lần khởi động.

Khi nhập kết quả học tập CSV, cột `KyLuatDen` hoặc `HinhThucKyLuat` không có trong tệp sẽ giữ nguyên giá trị cũ; cột có nhưng để trống sẽ xóa giá trị đó. Form cập nhật một học viên giữ nguyên các trường tùy chọn nếu bỏ trống.

Điều chỉnh trực tiếp chỉ hỗ trợ một số trường đã kiểm soát của `HOCVIEN`, `DSNGUON` và bốn bảng nghị quyết; các trường khác cần quy trình bổ sung riêng. Các mục chưa tự động hóa hoàn toàn trong bản triển khai này: đăng ký lịch tác vụ trên Windows, biểu mẫu in chuyên biệt cho từng loại hồ sơ và thao tác sửa/xóa đối với mọi bảng nghiệp vụ. Không nên xem bản demo là hệ thống vận hành chính thức với dữ liệu thật cho đến khi hoàn thiện các mục đó và đánh giá bảo mật triển khai.

## Bảo trì

Các lệnh sau đã sẵn để gắn vào Windows Task Scheduler bằng tài khoản dịch vụ có quyền SQL Server phù hợp:

```powershell
.\.venv\Scripts\python.exe -m scripts.maintenance alerts
.\.venv\Scripts\python.exe -m scripts.maintenance backup
.\.venv\Scripts\python.exe -m scripts.maintenance log-backup
.\.venv\Scripts\python.exe -m scripts.maintenance restore-test
.\.venv\Scripts\python.exe -m scripts.maintenance retention
```

Gợi ý lịch: quét cảnh báo và xóa trường nhạy cảm đến hạn hằng ngày, sao lưu đầy đủ hằng tuần, sao lưu nhật ký giao dịch hằng giờ, phục hồi thử hằng tháng. Cần tạo bản đầy đủ trước lần sao lưu nhật ký đầu tiên; lệnh đầy đủ chuyển CSDL sang chế độ phục hồi `FULL`. Lệnh `restore-test --backup-id N` kiểm tra một bản đầy đủ cụ thể. Tệp đầy đủ dùng `.bak.enc`, nhật ký dùng `.trn.enc`; bản rõ tạm được xóa sau mã hóa hoặc kiểm tra. Giữ nguyên khóa `HTTT_BACKUP_FILE_KEY` trong `.env` để mở bản sao lưu về sau. Cần sao chép tệp mã hóa và khóa tới nơi lưu trữ an toàn riêng.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
Get-ChildItem web/*.js | ForEach-Object { node --check $_.FullName }
.\.venv\Scripts\python.exe scripts/browser_smoke.py
```

Kiểm thử tích hợp tạo CSDL riêng rồi xóa sau khi chạy. Bài kiểm thử đi qua 23 bước, cả trường hợp thiếu hồ sơ, sai phạm vi, phiếu không đạt 2/3, 12 tháng dự bị, thẩm định lại, xung đột đồng bộ, khóa tài khoản, nâng cấp CSDL và phục hồi sao lưu. Kiểm thử trình duyệt dùng Playwright và Microsoft Edge có sẵn trên máy. Ảnh kiểm tra nằm tại `data/qa/` và không đưa vào mã nguồn.

## Cấu trúc

Mã được chia theo các lớp tương ứng với BaseCore, nhưng giữ Python/FastAPI để cách chạy không đổi:

| Lớp | BaseCore tham chiếu | Thư mục dự án | Trách nhiệm |
|---|---|---|---|
| Controller | `BaseCore.APIService/Controllers/` | `app/controllers/` | Nhận HTTP, kiểm tra phiên và quyền, trả API |
| Service | `BaseCore.Services/` | `app/services/` | Quy tắc nghiệp vụ, điều chỉnh, bảo mật và sao lưu |
| Model | `BaseCore.Entities/`, `BaseCore.DTO/` | `app/models/` | Định nghĩa bước, vai trò và trường nhập dùng chung |
| Repository | `BaseCore.Repository/` | `app/repositories/` | Truy cập SQL Server và dữ liệu hồ sơ |
| View | `BaseCore.WebClient/` | `web/` | Dựng trang, xử lý thao tác và gọi API |
| Tests | `BaseCore.UnitTest/` | `tests/` | Kiểm thử nghiệp vụ và quyền truy cập |

`app/main.py` khởi động ứng dụng. `db/schema.sql` là lược đồ gốc; thay đổi tiếp theo phải tạo tệp SQL đánh số mới trong `db/migrations/`, không sửa migration đã áp dụng. `tests/` chứa kiểm thử tích hợp; `scripts/` chứa kiểm tra trình duyệt và bảo trì. Dữ liệu, bản sao lưu và `.env` được loại khỏi Git.

Trong Controller, `catalog.py` quản lý danh mục, điểm và danh sách nguồn; `offline.py` xử lý đồng bộ; `cases.py` đọc, in hồ sơ và quản lý tệp. `app/main.py` đăng ký các router theo đúng thứ tự URL API.

Muốn thêm một bước nghiệp vụ: khai báo form trong `app/models/steps.py`, thêm kiểm tra và thao tác lưu trong `app/services/workflow.py`, tạo migration nếu cần cột/bảng mới, rồi bổ sung trường hợp kiểm thử trong `tests/test_workflow.py`. Có thể định dạng lại mã bằng `python -m black app tests scripts` và `npm exec --yes --package=prettier@3.10.2 -- prettier --write web/*.js web/style.css`.
