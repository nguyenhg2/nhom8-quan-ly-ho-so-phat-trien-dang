# Mục lục các trang frontend theo tài khoản

Frontend nằm trong thư mục `web/`. Các vai trò dùng chung `index.html`; menu và nội dung được dựng bằng JavaScript theo tài khoản đăng nhập.

Trong VS Code, mở file này rồi nhấn **Ctrl+Shift+V** để xem mục lục và bấm liên kết mở code. Cột dòng giúp nhảy bằng **Ctrl+G** trong tệp đích; khi xem trên GitHub, liên kết `#L...` trỏ thẳng tới dòng tương ứng.

## Trang theo tài khoản

Mật khẩu các tài khoản demo: `Demo@12345`. Tài khoản cùng vai trò dùng chung giao diện, khác phạm vi dữ liệu được xem và thao tác.

| Vai trò | Tài khoản demo | Các trang trên menu | Phạm vi và thao tác chính |
|---|---|---|---|
| Cán bộ quản lý | `canbo1` | [Tài khoản][account], [Danh mục học viên][students], [Nguồn phát triển Đảng][sources], [Báo cáo thống kê][reports], [Yêu cầu điều chỉnh][privacy] | Quản lý học viên, kết quả, đề xuất nguồn và bồi dưỡng trong đơn vị được giao. Các nút nghiệp vụ phụ thuộc quyền đã cấp. |
| Chi ủy | `chiuy1` | [Tài khoản][account], [Danh mục học viên][students], [Nguồn phát triển Đảng][sources], [Báo cáo thống kê][reports], [Yêu cầu điều chỉnh][privacy] | Xem dữ liệu, xét danh sách nguồn trong đơn vị được giao. |
| Cán bộ tổ chức | `tochuc1` | [Tài khoản][account], [Danh mục học viên][students], [Nguồn phát triển Đảng][sources], [Báo cáo thống kê][reports], [Kiểm tra đối chiếu][inspections], [Yêu cầu điều chỉnh][privacy] | Xem toàn Học viện; quản lý tiêu chí, chỉ tiêu; xử lý yêu cầu điều chỉnh và xem kết quả đối chiếu. |
| Học viên | `hocvien1` | [Tài khoản][account], [Thông tin của tôi][profile], [Yêu cầu điều chỉnh][privacy] | Chỉ xem thông tin, kết quả, tiến trình của mình và gửi yêu cầu điều chỉnh. |
| Quản trị hệ thống | `admin` | [Tài khoản][account], [Danh mục học viên][students], [Nhật ký][audit] | Quản lý tài khoản, phân quyền, học kỳ; xem danh mục cơ bản và nhật ký. |
| Cán bộ kiểm tra | `kiemtra1` | [Tài khoản][account], [Danh mục học viên][students], [Kiểm tra đối chiếu][inspections], [Nhật ký][audit] | Tra cứu dữ liệu, xem danh sách đã thông qua, ghi đối chiếu và đọc nhật ký. Tài khoản có ngày hết hạn. |

Các tài khoản `canbo158`, `canbo259`, `canboh3` và các tài khoản `chiuy...` tương ứng dùng giao diện Cán bộ quản lý/Chi ủy, với phạm vi đơn vị riêng. `hocvien58`, `hocvien60`, `hocvien61` dùng giao diện Học viên.

## Mã nguồn các trang

| Trang | Mã dùng trong menu | Tệp | Hàm hoặc thành phần | Dòng |
|---|---|---|---|---|
| Đăng nhập | Trước khi đăng nhập | `web/index.html` | [Khung đăng nhập][login] và [xử lý đăng nhập][login-submit] | 11 / 1035 |
| Tài khoản | `account` | `web/pages.js` | [renderAccount()][account] | 798 |
| Danh mục học viên | `students` | `web/pages.js` | [renderStudents()][students] | 314 |
| Thông tin của tôi | `students` khi là Học viên | `web/pages.js` | [renderMyProfile()][profile], được gọi từ `renderStudents()` | 355 |
| Nguồn phát triển Đảng | `sources` | `web/pages.js` | [renderSources()][sources] | 418 |
| Báo cáo thống kê | `reports` | `web/pages.js` | [renderReports()][reports] | 597 |
| Yêu cầu điều chỉnh | `privacy` | `web/pages.js` | [renderPrivacy()][privacy] | 851 |
| Nhật ký | `audit` | `web/pages.js` | [renderAudit()][audit] | 768 |
| Kiểm tra đối chiếu | `inspections` | `web/pages.js` | [renderInspections()][inspections] | 871 |

Trang **Tài khoản** dùng chung cho tất cả vai trò. Các phần quản lý học kỳ, tài khoản và phân quyền trong trang này chỉ hiển thị cho `quantri`, cùng trong hàm `renderAccount()`.

## Các tab trong nguồn phát triển Đảng

Cả bốn tab được dựng trong [renderSources()][sources]. Hàm [selectSourceTab()][source-tabs] chuyển tab và [fillCandidates()][candidates] lọc danh sách rà soát.

| Tab | Mã tab | Nội dung |
|---|---|---|
| Rà soát học viên | `review` | Tiêu chí đang áp dụng, thống kê, tìm kiếm, học viên đủ/chưa đủ điều kiện và lập danh sách đã chọn. |
| Danh sách nguồn | `lists` | Xem chi tiết; cán bộ sửa/xóa danh sách chưa thông qua; chi ủy xét duyệt theo quyền. |
| Bồi dưỡng | `training` | Danh sách giấy chứng nhận đã ghi nhận; cán bộ ghi nhận bồi dưỡng bằng nút ở đầu trang. |
| Tiêu chí và chỉ tiêu | `settings` | Xem tiêu chí/kế hoạch; cán bộ tổ chức thêm, sửa, xóa và thông qua. |

## Popup và thao tác của các trang

| Chức năng | Tài khoản hoặc vai trò | Chỗ sửa giao diện và xử lý |
|---|---|---|
| Đổi mật khẩu | Tất cả | [Nhánh `password` trong handleAction()][password] |
| Thêm hoặc sửa học viên | Cán bộ quản lý | [Nhánh `student` trong handleAction()][student-form] |
| Xem kết quả học tập | Cán bộ quản lý, Chi ủy, Cán bộ tổ chức, Học viên, Cán bộ kiểm tra; theo phạm vi | [showResults()][results] |
| Nhập hoặc sửa kết quả học tập | Cán bộ quản lý được cấp quyền `1.1` | [openStep()][step-form], [trường nhập của bước 1.1][step-fields] và nhánh `result` trong [handleAction()][actions] |
| Nhập CSV học viên hoặc kết quả | Cán bộ quản lý; nhập kết quả cần quyền `1.1` | [Nhánh `import`][import-form] và [parseCsv()][csv-parser] |
| Xem đánh giá một học viên | Cán bộ quản lý, Chi ủy, Cán bộ tổ chức | [showCandidate()][candidate-detail] |
| Lập danh sách nguồn | Cán bộ quản lý được cấp quyền `1.2` | [openStep()][step-form] và [nhánh `propose`][propose-source] |
| Sửa thành viên danh sách nguồn | Cán bộ quản lý | [Nhánh `source` trong handleAction()][source-form] |
| Xem chi tiết và mở bản in danh sách nguồn | Cán bộ quản lý, Chi ủy, Cán bộ tổ chức; Cán bộ kiểm tra xem bản đã thông qua | [showSource()][source-detail] và [sourceMemberTable()][source-members] |
| Xét danh sách nguồn | Chi ủy được cấp quyền `1.3` | [Nhánh `approve-source`][approve-source] và [openStep()][step-form] |
| Ghi nhận bồi dưỡng | Cán bộ quản lý được cấp quyền `1.4` | [openStep()][step-form], nhánh `code === "1.4"` |
| Thêm hoặc sửa tiêu chí và chỉ tiêu | Cán bộ tổ chức | [Nhánh `criteria` hoặc `plan`][criteria-form]; nút thao tác ở [configActions()][config-actions] |
| Tạo hoặc sửa tài khoản | Quản trị | [Nhánh `user` trong handleAction()][user-form] |
| Chọn học kỳ hiện tại | Quản trị | [Nhánh `academic-period`][academic-period] |
| Lưu phân quyền nghiệp vụ | Quản trị | Các ô chọn trong [renderAccount()][account] và [nhánh `permissions`][permissions] |
| Gửi yêu cầu điều chỉnh | Cán bộ quản lý, Chi ủy, Cán bộ tổ chức, Học viên | [openCorrectionForm()][correction-form], [loadCorrectionTargets()][correction-targets], [showCorrectionValue()][correction-value] |
| Xem hoặc xử lý yêu cầu điều chỉnh | Người được xem yêu cầu; Cán bộ tổ chức xử lý và không tự duyệt yêu cầu của mình | [showCorrection()][correction-detail] và [nhánh `correction`][correction-decision] |
| Xem nhật ký theo tài khoản và phiên | Quản trị, Cán bộ kiểm tra | [openAuditUser()][audit-user] và [openAuditSession()][audit-session] |
| Ghi kết quả đối chiếu | Cán bộ kiểm tra | [Nhánh `inspection` trong handleAction()][inspection-form] |
| Xem chi tiết kết quả đối chiếu | Cán bộ tổ chức, Cán bộ kiểm tra | [Nhánh `inspection-detail`][inspection-detail] |

Form nghiệp vụ `1.1` đến `1.4` dùng chung `openStep()`. Tên trường, kiểu nhập và vai trò của từng bước được khai báo trong [app/models/steps.py][step-fields].

## Khung trang và điều hướng dùng chung

| Muốn chỉnh | Chỗ sửa |
|---|---|
| Khung HTML của thanh bên trái | [index.html dòng 35][sidebar-html] |
| Tên các vai trò | [roleName trong core.js dòng 47][role-names] |
| Tên, thứ tự và vai trò thấy từng menu | [navItems trong core.js dòng 56][navigation] |
| Dựng các nút trên menu | [renderNav() trong core.js dòng 148][render-navigation] |
| Chuyển trang khi bấm menu | [navigate() trong core.js dòng 158][navigate] |
| Ghép mã trang với hàm dựng giao diện | [renderPage() trong core.js dòng 194][render-page] |
| Gửi yêu cầu API từ frontend | [api() trong core.js dòng 81][api] |
| Xử lý các nút `data-action` | [handleAction() trong actions.js dòng 403][actions] |
| Khung popup xem chi tiết | [details() trong actions.js dòng 73][detail-popup] |
| Khung popup nhập và lưu dữ liệu | [modal() trong actions.js dòng 80][form-popup] |
| Bảng dữ liệu và nút sắp xếp | [table() trong core.js dòng 185][table] |
| Phân trang danh mục học viên | [pagedTable() trong pages.js dòng 288][pagination] |
| Màu sắc và bố cục thanh bên | [style.css dòng 270][sidebar-style] |
| Giao diện nút trên menu | [style.css dòng 326][menu-style] |
| Bố cục nội dung chính | [style.css dòng 446][content-style] |
| Kích thước và bố cục popup | [style.css dòng 679][popup-style] |

Luồng mở một trang: **bấm menu → `navigate()` → `renderPage()` → hàm `render...()` trong `pages.js`**. Luồng bấm nút trên trang: **`data-action` → `handleAction()` trong `actions.js` → mở popup hoặc gọi `api()`**.

[login]: web/index.html#L11
[login-submit]: web/actions.js#L1035
[account]: web/pages.js#L798
[students]: web/pages.js#L314
[profile]: web/pages.js#L355
[sources]: web/pages.js#L418
[reports]: web/pages.js#L597
[privacy]: web/pages.js#L851
[audit]: web/pages.js#L768
[inspections]: web/pages.js#L871
[source-tabs]: web/pages.js#L537
[candidates]: web/pages.js#L553
[password]: web/actions.js#L493
[student-form]: web/actions.js#L532
[results]: web/pages.js#L370
[step-form]: web/actions.js#L233
[step-fields]: app/models/steps.py#L13
[actions]: web/actions.js#L403
[import-form]: web/actions.js#L758
[csv-parser]: web/actions.js#L1
[candidate-detail]: web/pages.js#L144
[propose-source]: web/actions.js#L616
[source-form]: web/actions.js#L587
[source-detail]: web/pages.js#L198
[source-members]: web/pages.js#L183
[approve-source]: web/actions.js#L621
[criteria-form]: web/actions.js#L622
[config-actions]: web/pages.js#L548
[user-form]: web/actions.js#L681
[academic-period]: web/actions.js#L430
[permissions]: web/actions.js#L734
[correction-form]: web/actions.js#L853
[correction-targets]: web/actions.js#L894
[correction-value]: web/actions.js#L932
[correction-detail]: web/pages.js#L217
[correction-decision]: web/actions.js#L742
[audit-user]: web/pages.js#L1
[audit-session]: web/pages.js#L27
[inspection-form]: web/actions.js#L412
[inspection-detail]: web/actions.js#L405
[sidebar-html]: web/index.html#L35
[role-names]: web/core.js#L47
[navigation]: web/core.js#L56
[render-navigation]: web/core.js#L148
[navigate]: web/core.js#L158
[render-page]: web/core.js#L194
[api]: web/core.js#L81
[detail-popup]: web/actions.js#L73
[form-popup]: web/actions.js#L80
[table]: web/core.js#L185
[pagination]: web/pages.js#L288
[sidebar-style]: web/style.css#L270
[menu-style]: web/style.css#L326
[content-style]: web/style.css#L446
[popup-style]: web/style.css#L679
