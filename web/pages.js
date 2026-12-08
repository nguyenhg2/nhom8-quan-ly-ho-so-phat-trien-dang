async function openAuditUser(identity) {
  const account = (state.cache.users || []).find(
    (item) => String(item.Id) === String(identity),
  );
  if (!account) throw new Error("Không tìm thấy tài khoản");
  const sessions = await api(`/api/audit/users/${identity}/sessions`);
  state.cache.auditUser = identity;
  details(
    `Nhật ký · ${account.HoTen}`,
    table(
      ["Phiên", "Bắt đầu", "Lần cuối", "Thao tác", ""],
      sessions.map((item) => [
        item.PhienId
          ? `Phiên ${esc(item.PhienId.slice(0, 8))}`
          : "Ngoài phiên / dữ liệu cũ",
        dateTimeText(item.BatDau),
        dateTimeText(item.GanNhat),
        `${item.SoThaoTac} · ${item.DaDangXuat ? "Đã đăng xuất" : "Chưa đăng xuất"}`,
        button(
          "Xem chi tiết",
          `audit-session:${identity}:${item.PhienId || "legacy"}`,
        ),
      ]),
    ),
  );
}
async function openAuditSession(identity, phien, before = null) {
  const query = new URLSearchParams({ phien });
  if (before) query.set("before", before);
  const result = await api(`/api/audit/users/${identity}/entries?${query}`);
  state.cache.auditEntries = before
    ? [...(state.cache.auditEntries || []), ...result.rows]
    : result.rows;
  const content =
    table(
      ["Thời gian", "Hành động", "Đối tượng", "Nội dung"],
      state.cache.auditEntries.map((item) => [
        dateTimeText(item.ThoiGian),
        esc(auditLabels[item.HanhDong] || item.HanhDong),
        `${esc(auditLabels[item.DoiTuong] || item.DoiTuong)} · ${esc(item.MaDoiTuong)}`,
        esc(item.NoiDung || "—"),
      ]),
    ) +
    (result.has_more
      ? `<p style="margin-top:12px">${button("Tải thêm thao tác", `audit-more:${identity}:${phien}:${result.next_before}`)}</p>`
      : "");
  if (before)
    state.cache.auditDialog.querySelector(".modal-body").innerHTML = content;
  else
    state.cache.auditDialog = details(
      phien === "legacy"
        ? "Nhật ký cũ"
        : `Thao tác · Phiên ${phien.slice(0, 8)}`,
      content,
      { back: true },
    );
}
const auditLabels = {
  LOGIN: "Đăng nhập",
  LOGOUT: "Đăng xuất",
  CREATE: "Thêm mới",
  UPDATE: "Cập nhật",
  DELETE: "Xóa",
  CHANGE_PASSWORD: "Đổi mật khẩu",
  VIEW_RESULTS: "Xem kết quả học tập",
  PRINT_DOC: "In danh sách",
  BULK_STUDENTS: "Nhập học viên từ CSV",
  BULK_RESULTS: "Nhập điểm từ CSV",
  REQUEST_CORRECTION: "Gửi yêu cầu điều chỉnh",
  DECIDE_CORRECTION: "Xử lý yêu cầu điều chỉnh",
  PERMISSION: "Phân quyền",
  APPROVE: "Thông qua",
  1.1: "Cập nhật kết quả học tập",
  1.2: "Lập danh sách nguồn",
  1.3: "Xét danh sách nguồn",
  1.4: "Ghi nhận bồi dưỡng",
  NGUOIDUNG: "Tài khoản",
  HOCVIEN: "Học viên",
  KETQUAHTRL: "Kết quả học tập",
  DSNGUON: "Danh sách nguồn",
  TIEUCHIXET: "Tiêu chí xét",
  KEHOACHPTD: "Kế hoạch nguồn",
  PHANQUYEN: "Quyền nghiệp vụ",
  YEUCAUDIEUCHINH: "Yêu cầu điều chỉnh",
  GIAYCNBD: "Giấy chứng nhận bồi dưỡng",
};
const field = (
  name,
  label,
  type = "text",
  value = "",
  required = true,
  options = [],
) => ({ name, label, type, value, required, options });
const can = (...roles) => roles.includes(state.user.MaNhom);
const canStep = (code) =>
  (state.cache.steps || []).some((step) => step.code === code);
const studentOptions = (students) =>
  students.map((x) => ({ value: x.MaHV, label: `${x.HoTen} · ${x.MaHV}` }));
async function refreshDetails() {
  if (state.cache.resultDialog?.isConnected)
    await showResults(state.cache.resultStudent, state.cache.resultDialog);
  if (state.cache.correctionDialog?.isConnected)
    showCorrection(state.cache.correctionId, state.cache.correctionDialog);
}
const detailList = (rows) =>
  `<dl class="detail-list">${rows.map(([label, value]) => `<div><dt>${esc(label)}</dt><dd>${esc(value ?? "—")}</dd></div>`).join("")}</dl>`;
const correctionFields = {
  HoTen: "Họ tên",
  Lop: "Lớp",
  KhoaHoc: "Khóa học",
  NgaySinh: "Ngày sinh",
  TenDot: "Tên đợt",
  YKien: "Ý kiến chi ủy",
};
const correctionFieldName = (key) => correctionFields[key] || key;
function showCandidate(code) {
  const x = state.cache.assessment.items.find((x) => x.MaHV === code);
  details(
    x.HoTen,
    detailList([
      ["Mã học viên", x.MaHV],
      ["Đơn vị", x.DonVi],
      ["Lớp", x.Lop],
      ["Điểm học tập", x.DiemTB],
      ["Điểm chỉ huy", x.DiemChiHuy],
      ["Rèn luyện", x.XepLoaiRL],
      ["Đánh giá", x.LyDo],
      ["Điểm kỳ trước", x.DiemTruoc],
      [
        "Xu hướng",
        x.GiamDiem ? "Giảm trên 0,5 điểm" : "Không có cảnh báo giảm điểm",
      ],
      ["Danh sách nguồn", x.TrongNguon ? "Đã thông qua" : "Chưa vào nguồn"],
      ["Bồi dưỡng", x.DaBoiDuong ? "Đã hoàn thành" : "Chưa ghi nhận"],
    ]),
  );
}
function sourceMemberTable(x) {
  const members = (x.MaHVList || "")
    .split(",")
    .filter(Boolean)
    .map(
      (code) =>
        state.cache.assessment.items.find((x) => x.MaHV === code) || {
          MaHV: code,
        },
    );
  return table(
    ["Mã học viên", "Họ tên", "Lớp"],
    members.map((x) => [esc(x.MaHV), esc(x.HoTen || "—"), esc(x.Lop || "—")]),
  );
}
function showSource(id) {
  const x = state.cache.sources.find((x) => String(x.Id) === id);
  details(
    x.TenDot,
    detailList([
      ["Đơn vị", x.DonVi],
      ["Năm học", x.NamHoc],
      ["Ngày lập", dateText(x.NgayLap)],
      ["Trạng thái", statusName[x.TrangThaiDuyet]],
      ["Ý kiến chi ủy", x.YKien || "—"],
    ]) +
      sourceMemberTable(x) +
      `<p><a class="button" href="/api/source-lists/${x.Id}/print" target="_blank" rel="noopener">In danh sách</a></p>`,
  );
}
function showCorrection(id, existing = null) {
  const x = state.cache.corrections.find((x) => String(x.Id) === id);
  const content =
    detailList([
      ["Mã học viên", x.MaHV],
      ["Nội dung", correctionFieldName(x.TruongDuLieu)],
      ["Giá trị đề nghị", x.NoiDungDeNghi],
      ["Lý do", x.LyDo],
      ["Trạng thái", x.TrangThai],
      ["Ngày gửi", dateTimeText(x.NgayTao)],
      ["Lý do xử lý", x.LyDoXuLy || "—"],
    ]) +
    (can("chiuy") &&
    x.TrangThai === "Chờ duyệt" &&
    x.NguoiYeuCau !== state.user.Id
      ? button("Xử lý yêu cầu", `correction:${id}`, "primary")
      : "");
  if (existing?.isConnected)
    existing.querySelector(".modal-body").innerHTML = content;
  else
    state.cache.correctionDialog = details(
      `Yêu cầu điều chỉnh · ${x.HoTen}`,
      content,
    );
  state.cache.correctionId = id;
}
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
      can("hocvien") ? "Thông tin của tôi" : "Danh mục học viên",
      can("canbo", "quantri")
        ? button("Thêm học viên", "student:new", "primary") +
            (can("canbo")
              ? button("Nhập học viên từ CSV", "import:students")
              : "")
        : "",
    ) +
    `<form id="student-search-form" class="filter-bar"><input name="search" aria-label="Tìm học viên" value="${esc(state.cache.search || "")}" placeholder="Mã hoặc họ tên"><button class="button">Tìm kiếm</button></form>` +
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
    );
}
async function showResults(code, existing = null) {
  const rows = await api(`/api/students/${code}/results`);
  state.cache.results = rows;
  const content =
    (canStep("1.1") ? button("Nhập kết quả", `step:1.1:${code}`) : "") +
    table(
      ["Năm học", "Kỳ", "Điểm", "Chỉ huy", "Học tập", "Rèn luyện", ""],
      rows.map((x) => [
        esc(x.NamHoc),
        x.HocKy,
        x.DiemTB,
        x.DiemChiHuy ?? "—",
        esc(x.XepLoaiHT),
        esc(x.XepLoaiRL),
        canStep("1.1")
          ? button("Sửa", `result:${x.Id}`) +
            button("Xóa", `delete:results:${x.Id}`)
          : "",
      ]),
    );
  if (existing?.isConnected)
    existing.querySelector(".modal-body").innerHTML = content;
  else {
    const student = state.cache.students?.find((x) => x.MaHV === code);
    state.cache.resultDialog = details(
      `Kết quả học tập · ${student?.HoTen || code}`,
      content,
      {
        onClose: () => {
          state.cache.resultDialog = null;
        },
      },
    );
  }
  state.cache.resultStudent = code;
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
    certificates,
  });
  state.cache.selectedCandidates = new Set();
  $("#content").innerHTML =
    heading(
      "Nguồn phát triển Đảng",
      (canStep("1.1")
        ? button("Nhập kết quả", "step:1.1") +
          button("Nhập điểm CSV", "import:results")
        : "") +
        (canStep("1.4") ? button("Ghi nhận bồi dưỡng", "step:1.4") : ""),
    ) +
    yearControl() +
    `<div class="tabs" role="tablist" aria-label="Nguồn phát triển Đảng">${[
      ["review", "Rà soát học viên"],
      ["lists", "Danh sách nguồn"],
      ["training", "Bồi dưỡng"],
      ["settings", "Tiêu chí & chỉ tiêu"],
    ]
      .map(
        ([id, label]) =>
          `<button type="button" role="tab" id="tab-${id}" aria-controls="source-${id}" data-action="source-tab:${id}">${label}</button>`,
      )
      .join(
        "",
      )}</div><section id="source-review" role="tabpanel" aria-labelledby="tab-review">` +
    (data.criteria
      ? button("Tiêu chí đang áp dụng", "active-criteria")
      : '<div class="notice">Chưa có tiêu chí đã thông qua cho năm học này.</div>') +
    summaryTable(data.summary) +
    `<div class="filter-bar">${button("Tất cả", "filter:all")}${button("Đạt, chưa vào nguồn", "filter:eligible")}${button("Chưa đạt", "filter:failed")}${canStep("1.2") ? button("Lập danh sách đã chọn", "propose", "primary") : ""}</div><div id="candidate-table"></div></section><section id="source-lists" role="tabpanel" aria-labelledby="tab-lists" hidden>` +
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
        button("Chi tiết", `source-detail:${x.Id}`) +
          (x.TrangThaiDuyet !== 3
            ? canStep("1.2")
              ? button("Sửa", `source:${x.Id}`) +
                button("Xóa", `delete:source-lists:${x.Id}`)
              : canStep("1.3")
                ? button("Xét duyệt", `approve-source:${x.Id}`)
                : ""
            : ""),
      ]),
    ) +
    '</section><section id="source-settings" role="tabpanel" aria-labelledby="tab-settings" hidden><h2>Tiêu chí xét</h2>' +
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
    ) +
    '</section><section id="source-training" role="tabpanel" aria-labelledby="tab-training" hidden>' +
    table(
      ["Mã HV", "Họ tên", "Đơn vị", "Số giấy chứng nhận", "Ngày cấp"],
      certificates.map((x) => [
        esc(x.MaHV),
        esc(x.HoTen),
        esc(x.DonVi),
        esc(x.SoGiay),
        dateText(x.NgayCap),
      ]),
    ) +
    "</section>";
  fillCandidates("all");
  selectSourceTab(state.cache.sourceTab || "review");
}
function selectSourceTab(name) {
  state.cache.sourceTab = name;
  document.querySelectorAll("[role=tabpanel]").forEach((panel) => {
    panel.hidden = panel.id !== `source-${name}`;
  });
  document.querySelectorAll("[role=tab]").forEach((tab) => {
    const active = tab.id === `tab-${name}`;
    tab.setAttribute("aria-selected", String(active));
    tab.tabIndex = active ? 0 : -1;
  });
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
  document
    .querySelectorAll('[data-action^="filter:"]')
    .forEach((button) =>
      button.setAttribute(
        "aria-pressed",
        String(button.dataset.action === `filter:${filter}`),
      ),
    );
  const rows = state.cache.assessment.items.filter(
    (x) =>
      filter === "all" ||
      (filter === "eligible" ? x.eligible && !x.TrongNguon : !x.eligible),
  );
  $("#candidate-table").innerHTML = table(
    ["Chọn", "Mã", "Họ tên", "Đơn vị", "Điểm", "Đánh giá", ""],
    rows.map((x) => [
      canStep("1.2") && x.eligible && !x.TrongNguon
        ? `<input type="checkbox" data-candidate value="${esc(x.MaHV)}" ${state.cache.selectedCandidates.has(x.MaHV) ? "checked" : ""} aria-label="Chọn ${esc(x.MaHV)}">`
        : "",
      esc(x.MaHV),
      esc(x.HoTen),
      esc(x.DonVi),
      x.DiemTB ?? "—",
      pill(x.eligible ? "Đạt" : "Chưa đạt"),
      button("Chi tiết", `candidate-detail:${x.MaHV}`),
    ]),
  );
}
async function renderReports() {
  const rows = await api("/api/reports?year=" + queryYear());
  $("#content").innerHTML =
    heading("Báo cáo thống kê", button("In báo cáo", "print")) +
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
    heading("Nhật ký") +
    (check.valid
      ? ""
      : '<div class="notice">Nhật ký có dấu hiệu bị thay đổi.</div>') +
    table(
      ["Tài khoản", "Họ tên", ""],
      users.map((x) => [
        esc(x.TenDangNhap),
        esc(x.HoTen),
        button("Nhật ký", `audit-user:${x.Id}`),
      ]),
    ) +
    "<h2>Lịch sử đăng nhập</h2>" +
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
    heading("Quyền riêng tư", button("Gửi yêu cầu điều chỉnh", "correction")) +
    table(
      ["Mã", "Học viên", "Nội dung điều chỉnh", "Trạng thái", ""],
      rows.map((x) => [
        x.Id,
        esc(x.HoTen),
        esc(correctionFieldName(x.TruongDuLieu)),
        pill(x.TrangThai),
        button("Chi tiết", `correction-detail:${x.Id}`),
      ]),
    );
}
