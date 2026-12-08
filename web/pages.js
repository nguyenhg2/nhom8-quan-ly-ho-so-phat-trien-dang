async function openAuditUser(identity) {
  const account = (state.cache.users || []).find(
    (item) => String(item.Id) === String(identity),
  );
  if (!account) throw new Error("Không tìm thấy tài khoản");
  const sessions = await api(`/api/audit/users/${identity}/sessions`);
  state.cache.auditUser = identity;
  $("#audit-session-panel").innerHTML =
    `<h3>Nhật ký của ${esc(account.HoTen)} · ${esc(account.TenDangNhap)}</h3>` +
    table(
      ["Phiên", "Bắt đầu", "Lần cuối", "Thao tác", ""],
      sessions.map((item) => [
        item.PhienId
          ? `Phiên ${esc(item.PhienId.slice(0, 8))}`
          : "Ngoài phiên / dữ liệu cũ",
        dateTimeText(item.BatDau),
        dateTimeText(item.GanNhat),
        `${item.SoThaoTac} · ${item.DaDangXuat ? "Đã đăng xuất" : "Chưa ghi nhận đăng xuất"}`,
        button(
          "Xem chi tiết",
          `audit-session:${identity}:${item.PhienId || "legacy"}`,
        ),
      ]),
    ) +
    `<div id="audit-entry-panel" style="margin-top:18px"><p class="small-note">Chọn một phiên để xem chi tiết.</p></div>`;
}
async function openAuditSession(identity, phien, before = null) {
  const query = new URLSearchParams({ phien });
  if (before) query.set("before", before);
  const result = await api(`/api/audit/users/${identity}/entries?${query}`);
  state.cache.auditEntries = before
    ? [...(state.cache.auditEntries || []), ...result.rows]
    : result.rows;
  $("#audit-entry-panel").innerHTML =
    `<h3>Chi tiết ${phien === "legacy" ? "ngoài phiên / dữ liệu cũ" : `phiên ${esc(phien.slice(0, 8))}`}</h3>` +
    table(
      ["Thời gian", "Hành động", "Đối tượng", "Nội dung"],
      state.cache.auditEntries.map((item) => [
        dateTimeText(item.ThoiGian),
        esc(item.HanhDong),
        `${esc(item.DoiTuong)} · ${esc(item.MaDoiTuong)}`,
        esc(item.NoiDung || "—"),
      ]),
    ) +
    (result.has_more
      ? `<p style="margin-top:12px">${button("Tải thêm thao tác", `audit-more:${identity}:${phien}:${result.next_before}`)}</p>`
      : "");
}
const field = (
  name,
  label,
  type = "text",
  value = "",
  required = true,
  options = [],
) => ({ name, label, type, value, required, options });
const can = (...roles) => roles.includes(state.user.MaNhom);
const queryYear = () => state.cache.year || currentSchoolYear();
const yearControl = () =>
  `<form id="year-form" class="filter-bar"><label>Năm học <input name="year" value="${esc(queryYear())}" pattern="[0-9]{4}-[0-9]{4}" required></label><button class="button primary">Xem số liệu</button></form>`;
const summaryTable = (rows) =>
  table(
    [
      "Đơn vị",
      "Học viên",
      "Đủ điều kiện",
      "Trong nguồn",
      "Bồi dưỡng",
      "Chỉ tiêu",
      "Còn thiếu",
      "Có thể bổ sung",
    ],
    rows.map((x) =>
      [
        "DonVi",
        "SoHocVien",
        "DuDieuKien",
        "TrongNguon",
        "DaBoiDuong",
        "ChiTieu",
        "ConThieu",
        "DeXuat",
      ].map((k) => esc(x[k])),
    ),
  );

async function renderStudents() {
  const rows = await api(
    "/api/students?q=" + encodeURIComponent(state.cache.search || ""),
  );
  state.cache.students = rows;
  $("#content").innerHTML =
    heading(
      "Danh mục học viên",
      "Tìm theo mã hoặc họ tên; sắp xếp tên trước họ sau.",
      can("canbo", "quantri")
        ? button("Thêm học viên", "student:new", "primary")
        : "",
    ) +
    `<form id="student-search-form" class="filter-bar"><input name="search" aria-label="Tìm học viên" value="${esc(state.cache.search || "")}" placeholder="Mã hoặc họ tên"><button class="button">Tìm kiếm</button>${can("canbo") ? button("Nhập CSV", "import:students") : ""}</form>` +
    table(
      ["Mã học viên", "Họ tên", "Ngày sinh", "Lớp", "Khóa", "Đơn vị", ""],
      rows.map((x) => [
        esc(x.MaHV),
        esc(x.HoTen),
        dateText(x.NgaySinh),
        esc(x.Lop),
        esc(x.KhoaHoc),
        esc(x.DonVi),
        (can("canbo", "quantri")
          ? button("Sửa", `student:${x.MaHV}`) +
            button("Xóa", `delete:students:${x.MaHV}`)
          : "") +
          (can("canbo", "chiuy", "tochuc", "hocvien")
            ? button("Kết quả", `results:${x.MaHV}`)
            : ""),
      ]),
    ) +
    '<section id="result-panel"></section>';
}
async function showResults(code) {
  const rows = await api(`/api/students/${code}/results`);
  state.cache.results = rows;
  $("#result-panel").innerHTML =
    `<h2>Kết quả ${esc(code)}</h2>` +
    (can("canbo") ? button("Nhập kết quả", `step:1.1:${code}`) : "") +
    table(
      ["Năm học", "Kỳ", "Điểm", "Chỉ huy", "Học tập", "Rèn luyện", ""],
      rows.map((x) => [
        esc(x.NamHoc),
        x.HocKy,
        x.DiemTB,
        x.DiemChiHuy ?? "—",
        esc(x.XepLoaiHT),
        esc(x.XepLoaiRL),
        can("canbo")
          ? button("Sửa", `result:${x.Id}`) +
            button("Xóa", `delete:results:${x.Id}`)
          : "",
      ]),
    );
}
async function renderSources() {
  const year = queryYear();
  const [data, lists, criteria, plans, certificates] = await Promise.all([
    api("/api/candidates?year=" + year),
    api("/api/source-lists"),
    api("/api/criteria"),
    api("/api/plans"),
    api("/api/certificates"),
  ]);
  Object.assign(state.cache, {
    assessment: data,
    sources: lists,
    criteria,
    plans,
  });
  $("#content").innerHTML =
    heading(
      "Nguồn phát triển Đảng",
      "Rà soát theo tiêu chí, xem lý do và chọn học viên để đề xuất.",
      can("canbo")
        ? button("Nhập kết quả", "step:1.1") +
            button("Nhập điểm CSV", "import:results") +
            button("Ghi nhận bồi dưỡng", "step:1.4")
        : "",
    ) +
    yearControl() +
    `<div class="notice">${data.criteria ? `Tiêu chí: học tập ≥ ${data.criteria.DiemToiThieu}; chỉ huy ≥ ${data.criteria.DiemChiHuyToiThieu}; rèn luyện từ ${esc(data.criteria.XepLoaiRLToiThieu)}; hết thời hạn kỷ luật.` : "Cần cán bộ tổ chức lập tiêu chí và chi ủy thông qua."} Thứ tự gợi ý: điểm học tập, chỉ huy, rèn luyện. Cán bộ quyết định danh sách đề xuất; chi ủy xét thông qua.</div>` +
    summaryTable(data.summary) +
    `<h2>Rà soát học viên</h2><div class="filter-bar">${button("Tất cả", "filter:all")}${button("Đạt, chưa vào nguồn", "filter:eligible")}${button("Chưa đạt", "filter:failed")}${can("canbo") ? button("Đề xuất đã chọn", "propose", "primary") : ""}</div><div id="candidate-table"></div>` +
    `<h2>Danh sách nguồn</h2>` +
    table(
      ["Mã", "Đợt", "Đơn vị", "Năm học", "Số HV", "Trạng thái", "Ý kiến", ""],
      lists.map((x) => [
        x.Id,
        esc(x.TenDot),
        esc(x.DonVi),
        esc(x.NamHoc),
        x.SoHocVien,
        pill(statusName[x.TrangThaiDuyet]),
        esc(x.YKien),
        `<a class="button small" href="/api/source-lists/${x.Id}/print" target="_blank">In</a>` +
          (x.TrangThaiDuyet !== 3
            ? can("canbo")
              ? button("Sửa", `source:${x.Id}`) +
                button("Xóa", `delete:source-lists:${x.Id}`)
              : can("chiuy")
                ? button("Xét duyệt", `approve-source:${x.Id}`)
                : ""
            : ""),
      ]),
    ) +
    `<h2>Tiêu chí xét</h2>` +
    (can("tochuc") ? button("Thêm tiêu chí", "criteria:new") : "") +
    table(
      ["Tên đợt", "Năm học", "Điểm", "Chỉ huy", "Rèn luyện", "Trạng thái", ""],
      criteria.map((x) => [
        esc(x.TenDot),
        esc(x.NamHoc),
        x.DiemToiThieu,
        x.DiemChiHuyToiThieu,
        esc(x.XepLoaiRLToiThieu),
        pill(statusName[x.TrangThaiDuyet]),
        configActions("criteria", x),
      ]),
    ) +
    `<h2>Chỉ tiêu nguồn</h2>` +
    (can("tochuc") ? button("Thêm kế hoạch", "plan:new") : "") +
    table(
      ["Kế hoạch", "Năm học", "Đơn vị", "Chỉ tiêu", "Trạng thái", ""],
      plans.map((x) => [
        esc(x.TenKeHoach),
        esc(x.NamHoc),
        esc(x.DonVi),
        x.ChiTieuNguon,
        pill(statusName[x.TrangThaiDuyet]),
        configActions("plans", x),
      ]),
    );
  $("#content").innerHTML +=
    "<h2>Kết quả bồi dưỡng</h2>" +
    table(
      ["Mã HV", "Họ tên", "Đơn vị", "Số giấy chứng nhận", "Ngày cấp"],
      certificates.map((x) => [
        esc(x.MaHV),
        esc(x.HoTen),
        esc(x.DonVi),
        esc(x.SoGiay),
        dateText(x.NgayCap),
      ]),
    );
  fillCandidates("all");
}
function configActions(type, x) {
  return x.TrangThaiDuyet === 3
    ? ""
    : can("tochuc")
      ? button("Sửa", `${type === "plans" ? "plan" : "criteria"}:${x.Id}`) +
        button("Xóa", `delete:${type}:${x.Id}`)
      : can("chiuy")
        ? button("Thông qua", `approve:${type}:${x.Id}`)
        : "";
}
function fillCandidates(filter) {
  const rows = state.cache.assessment.items.filter(
    (x) =>
      filter === "all" ||
      (filter === "eligible" ? x.eligible && !x.TrongNguon : !x.eligible),
  );
  $("#candidate-table").innerHTML = table(
    [
      "Chọn",
      "Mã",
      "Họ tên",
      "Đơn vị",
      "Điểm",
      "Chỉ huy",
      "Rèn luyện",
      "Đánh giá",
      "Theo dõi",
    ],
    rows.map((x) => [
      can("canbo") && x.eligible && !x.TrongNguon
        ? `<input type="checkbox" data-candidate value="${esc(x.MaHV)}" aria-label="Chọn ${esc(x.MaHV)}">`
        : "",
      esc(x.MaHV),
      esc(x.HoTen),
      esc(x.DonVi),
      x.DiemTB ?? "—",
      x.DiemChiHuy ?? "—",
      esc(x.XepLoaiRL),
      esc(x.LyDo),
      esc(
        [
          x.TrongNguon ? "Đã trong nguồn" : "",
          x.DaBoiDuong ? "Đã bồi dưỡng" : "",
          x.GiamDiem ? "Điểm giảm > 0,5" : "",
        ]
          .filter(Boolean)
          .join("; "),
      ),
    ]),
  );
}
async function renderReports() {
  const rows = await api("/api/reports?year=" + queryYear());
  $("#content").innerHTML =
    heading(
      "Báo cáo thống kê",
      "Thống kê nguồn theo năm học và đơn vị trong phạm vi quản lý.",
      button("In báo cáo", "print"),
    ) +
    yearControl() +
    `<a class="button" href="/api/reports/export?year=${esc(queryYear())}">Xuất CSV</a>` +
    summaryTable(rows);
}
async function renderAudit() {
  const [users, check, logins] = await Promise.all([
    api("/api/users"),
    api("/api/audit/verify"),
    api("/api/logins"),
  ]);
  state.cache.users = users;
  $("#content").innerHTML =
    heading("Nhật ký", "Chọn tài khoản, sau đó chọn phiên để xem thao tác.") +
    `<div class="notice">Chuỗi nhật ký: ${check.valid ? "Hợp lệ" : "Có thay đổi"} · ${check.checked} bản ghi</div>` +
    table(
      ["Tài khoản", "Họ tên", ""],
      users.map((x) => [
        esc(x.TenDangNhap),
        esc(x.HoTen),
        button("Nhật ký", `audit-user:${x.Id}`),
      ]),
    ) +
    '<section id="audit-session-panel"></section><h2>Lịch sử đăng nhập</h2>' +
    table(
      ["Thời gian", "Tài khoản", "Kết quả"],
      logins.map((x) => [
        dateTimeText(x.ThoiGian),
        esc(x.TenDangNhap),
        x.ThanhCong ? "Thành công" : "Thất bại",
      ]),
    );
}
async function renderAccount() {
  $("#content").innerHTML =
    heading(
      "Đăng nhập - Tài khoản",
      "Quản lý phiên và thông tin tài khoản.",
      button("Đổi mật khẩu", "password") + button("Đăng xuất", "logout"),
    ) +
    `<div class="card section-card">${esc(state.user.HoTen)} · ${esc(roleName[state.user.MaNhom])} · ${esc(state.user.PhamViDonVi || "Toàn hệ thống")}</div>`;
  if (!can("quantri")) return;
  const [users, rights] = await Promise.all([
    api("/api/users"),
    api("/api/permissions"),
  ]);
  Object.assign(state.cache, { users, rights });
  $("#content").innerHTML +=
    "<h2>Tài khoản</h2>" +
    button("Tạo tài khoản", "user:new") +
    table(
      ["Tài khoản", "Họ tên", "Vai trò", "Đơn vị", "Trạng thái", ""],
      users.map((x) => [
        esc(x.TenDangNhap),
        esc(x.HoTen),
        esc(roleName[x.MaNhom]),
        esc(x.PhamViDonVi),
        x.HoatDong ? "Hoạt động" : "Đã khóa",
        x.Id !== state.user.Id
          ? button("Sửa", `user:${x.Id}`) +
            button(
              x.HoatDong ? "Khóa" : "Kích hoạt",
              `active:${x.Id}:${x.HoatDong ? 0 : 1}`,
            )
          : "",
      ]),
    ) +
    "<h2>Phân quyền nghiệp vụ</h2>" +
    [...new Set(rights.map((x) => x.role))]
      .map(
        (r) =>
          `<section class="card section-card"><h3>${esc(roleName[r])}</h3>${rights
            .filter((x) => x.role === r)
            .map(
              (x) =>
                `<label><input type="checkbox" data-permission="${r}" value="${x.code}" ${x.granted ? "checked" : ""}> ${esc(x.title)}</label>`,
            )
            .join(
              "<br>",
            )}${button("Lưu phân quyền", `permissions:${r}`)}</section>`,
      )
      .join("");
}
async function renderPrivacy() {
  const rows = await api("/api/corrections");
  state.cache.corrections = rows;
  $("#content").innerHTML =
    heading(
      "Quyền riêng tư",
      "Thông tin học viên giới hạn theo đơn vị; yêu cầu sửa phải có người khác xét duyệt.",
      button("Gửi yêu cầu điều chỉnh", "correction"),
    ) +
    `<div class="notice">Hình thức kỷ luật được mã hóa trong CSDL. Nhật ký ghi người và phiên thực hiện. Báo cáo tổng hợp chỉ xuất số liệu theo đơn vị.</div>` +
    table(
      [
        "Mã",
        "Học viên",
        "Bảng / trường",
        "Đề nghị",
        "Trạng thái",
        "Lý do xử lý",
        "",
      ],
      rows.map((x) => [
        x.Id,
        esc(x.HoTen),
        esc(x.BangDuLieu + "." + x.TruongDuLieu),
        esc(x.NoiDungDeNghi),
        pill(x.TrangThai),
        esc(x.LyDoXuLy),
        can("chiuy") && x.TrangThai === "Chờ duyệt"
          ? button("Xử lý", `correction:${x.Id}`)
          : "",
      ]),
    );
}
