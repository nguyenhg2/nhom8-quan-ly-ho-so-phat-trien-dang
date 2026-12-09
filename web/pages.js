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
  INSPECT: "Ghi kết quả đối chiếu",
  1.1: "Cập nhật kết quả học tập",
  1.2: "Lập danh sách nguồn",
  1.3: "Xét danh sách nguồn",
  1.4: "Ghi nhận bồi dưỡng",
  NGUOIDUNG: "Tài khoản",
  HOCKYHIENTAI: "Học kỳ hiện tại",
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
const inputLimits = {
  MaHV: { pattern: "202[0-9]{6}", maxlength: 9 },
  HoTen: { maxlength: 100 },
  Lop: { maxlength: 40 },
  Email: { maxlength: 150 },
  DonVi: { maxlength: 40 },
  PhamViDonVi: { maxlength: 40 },
  NoiDung: { maxlength: 1000 },
  TenDot: { maxlength: 100 },
  TenKeHoach: { maxlength: 100 },
  NamHoc: { pattern: "20[0-9]{2}-20[0-9]{2}", maxlength: 9 },
  DiemTB: { min: 0, max: 4, step: 0.01 },
  DiemChiHuy: { min: 0, max: 10, step: 0.01 },
  DiemToiThieu: { min: 0, max: 4, step: 0.01 },
  DiemChiHuyToiThieu: { min: 0, max: 10, step: 0.01 },
  ChiTieuNguon: { min: 0, max: 2147483647, step: 1 },
  SoGiay: { maxlength: 80 },
  HinhThucKyLuat: { maxlength: 300 },
  YKien: { maxlength: 1000 },
  LyDo: { maxlength: 1000 },
  LyDoXuLy: { maxlength: 300 },
  TenDangNhap: { pattern: "[a-zA-Z0-9_.-]{3,80}", maxlength: 80 },
  MatKhau: { minlength: 12, maxlength: 200 },
  new_password: { minlength: 12, maxlength: 200 },
};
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
  YKien: "Ý kiến Chi ủy",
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
      ["Kết quả học tập TB 3 kỳ (thang 4)", x.DiemTB],
      ["Đánh giá 508 thấp nhất (thang 10)", x.DiemChiHuy],
      ["Rèn luyện", x.XepLoaiRL],
      ["Đánh giá", x.LyDo],
      ["Số kỳ có kết quả", `${x.SoHocKy}/3`],
      [
        "Xu hướng",
        x.GiamDiem ? "Giảm trên 0,5 điểm" : "Không có cảnh báo giảm điểm",
      ],
      ["Danh sách nguồn", x.TrongNguon ? "Đã thông qua" : "Chưa vào nguồn"],
      ["Bồi dưỡng", x.DaBoiDuong ? "Đã hoàn thành" : "Chưa ghi nhận"],
    ]) +
      table(
        [
          "Năm học",
          "Học kỳ",
          "Kết quả học tập (thang 4)",
          "Đánh giá 508 (thang 10)",
          "Rèn luyện",
        ],
        x.HocKyXet.map((term) => [
          esc(term.NamHoc),
          term.HocKy,
          term.DiemTB ?? "Chưa có",
          term.DiemChiHuy ?? "Chưa có",
          esc(term.XepLoaiRL || "Chưa có"),
        ]),
        { search: false },
      ),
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
      ["Kỳ xét", `HK${x.HocKyXet} · ${x.NamHoc}`],
      [
        "Kỳ kết quả cuối",
        `HK${x.HocKyKetQua || x.HocKyXet} · ${x.NamHocKetQua || x.NamHoc}`,
      ],
      ["Ngày lập", dateText(x.NgayLap)],
      ["Trạng thái", statusName[x.TrangThaiDuyet]],
      ["Ý kiến Chi ủy", x.YKien || "—"],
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
    (can("tochuc") &&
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
const queryYear = () =>
  state.cache.year || state.cache.currentPeriod?.NamHoc || currentSchoolYear();
const querySemester = () =>
  Number(state.cache.semester || state.cache.currentPeriod?.HocKy || 1);
const periodQuery = () =>
  new URLSearchParams({ year: queryYear(), semester: querySemester() });
const yearControl = () =>
  `<form id="year-form" class="filter-bar"><label>Năm học <input name="year" value="${esc(queryYear())}" pattern="20[0-9]{2}-20[0-9]{2}" maxlength="9" required></label><label>Kỳ xét <select name="semester"><option value="1" ${querySemester() === 1 ? "selected" : ""}>Học kỳ 1</option><option value="2" ${querySemester() === 2 ? "selected" : ""}>Học kỳ 2</option></select></label><button class="button primary">Xem số liệu</button></form>`;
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

function filterOptions(values, selected, allLabel) {
  return (
    `<option value="">${esc(allLabel)}</option>` +
    values
      .map(
        (x) =>
          `<option value="${esc(x)}" ${x === selected ? "selected" : ""}>${esc(x)}</option>`,
      )
      .join("")
  );
}
function pagedTable(headers, rows, key) {
  state.cache.tables ||= {};
  state.cache.tables[key] = { headers, rows, page: 1 };
  return `<div data-paged="${key}">${pageTableContent(key)}</div>`;
}
function pageTableContent(key) {
  const data = state.cache.tables[key],
    size = 25;
  const pages = Math.max(1, Math.ceil(data.rows.length / size));
  data.page = Math.min(Math.max(1, data.page), pages);
  const start = (data.page - 1) * size;
  return (
    table(data.headers, data.rows.slice(start, start + size), {
      search: false,
    }) +
    `<div class="pagination"><span>${data.rows.length ? start + 1 : 0}–${Math.min(start + size, data.rows.length)} / ${data.rows.length} học viên</span><div><button class="button" type="button" data-action="page:${key}:${data.page - 1}" ${data.page === 1 ? "disabled" : ""}>Trước</button><span> ${data.page} / ${pages} </span><button class="button" type="button" data-action="page:${key}:${data.page + 1}" ${data.page === pages ? "disabled" : ""}>Sau</button></div></div>`
  );
}
function changeTablePage(key, page) {
  state.cache.tables[key].page = Number(page);
  const container = document.querySelector(`[data-paged="${key}"]`);
  container.innerHTML = pageTableContent(key);
  container
    .querySelectorAll("[data-candidate]")
    .forEach((x) => (x.checked = state.cache.selectedCandidates.has(x.value)));
}
async function renderStudents() {
  if (can("hocvien")) return renderMyProfile();
  const query = new URLSearchParams({
    q: state.cache.search || "",
    cohort: state.cache.cohort || "",
    unit: state.cache.unit || "",
  });
  const [rows, units] = await Promise.all([
    api("/api/students?" + query),
    api("/api/units"),
  ]);
  state.cache.students = rows;
  $("#content").innerHTML =
    heading(
      "Danh mục học viên",
      can("canbo")
        ? button("Thêm học viên", "student:new", "primary") +
            button("Nhập học viên từ CSV", "import:students")
        : "",
    ) +
    `<form id="student-search-form" class="filter-bar"><input name="search" aria-label="Tìm học viên" value="${esc(state.cache.search || "")}" placeholder="Mã hoặc họ tên"><select name="cohort" aria-label="Lọc khóa">${filterOptions(["K58", "K59", "K60", "K61"], state.cache.cohort, "Tất cả khóa")}</select><select name="unit" aria-label="Lọc đơn vị">${filterOptions(units, state.cache.unit, "Tất cả đơn vị")}</select><button class="button">Tìm kiếm</button></form>` +
    pagedTable(
      ["Mã học viên", "Họ tên", "Ngày sinh", "Lớp", "Khóa", "Đơn vị", ""],
      rows.map((x) => [
        esc(x.MaHV),
        esc(x.HoTen),
        dateText(x.NgaySinh),
        esc(x.Lop),
        esc(x.KhoaHoc),
        esc(x.DonVi),
        (can("canbo")
          ? button("Sửa", `student:${x.MaHV}`) +
            button("Xóa", `delete:students:${x.MaHV}`)
          : "") +
          (can("canbo", "chiuy", "tochuc", "kiemtra")
            ? button("Kết quả", `results:${x.MaHV}`)
            : ""),
      ]),
      "students",
    );
}
async function renderMyProfile() {
  const data = await api("/api/my-profile");
  const x = data.student;
  state.cache.students = [x];
  $("#content").innerHTML = heading("Thông tin của tôi",
    button("Kết quả học tập", `results:${x.MaHV}`) + button("Gửi yêu cầu điều chỉnh", "correction")) +
    `<section class="card section-card">${detailList([
      ["Mã học viên", x.MaHV], ["Họ tên", x.HoTen], ["Ngày sinh", dateText(x.NgaySinh)],
      ["Đơn vị", x.DonVi], ["Lớp", x.Lop], ["Khóa", x.KhoaHoc], ["Email", x.Email || "—"],
    ])}</section><section class="card section-card"><h2>Tiến trình hồ sơ</h2><p>${esc(data.progress)}</p>` +
    (data.sources.length ? table(["Đợt xét nguồn", "Năm học", "Ngày thông qua"],
      data.sources.map((s) => [esc(s.TenDot), esc(s.NamHoc), dateText(s.NgayDuyet)])) : "") +
    (data.certificate ? detailList([["Giấy chứng nhận", data.certificate.SoGiay], ["Ngày cấp", dateText(data.certificate.NgayCap)]]) : "") +
    "</section>";
}
async function showResults(code, existing = null) {
  const rows = await api(`/api/students/${code}/results`);
  state.cache.results = rows;
  const content =
    (canStep("1.1") ? button("Nhập kết quả", `step:1.1:${code}`) : "") +
    table(
      [
        "Năm học",
        "Kỳ",
        "Kết quả học tập (thang 4)",
        "Đánh giá 508 (thang 10)",
        "Xếp loại học tập",
        "Rèn luyện",
        "",
      ],
      rows.map((x) => [
        esc(x.NamHoc),
        x.HocKy,
        x.DiemTB,
        x.DiemChiHuy ?? "—",
        esc(x.XepLoaiHT),
        esc(x.XepLoaiRL),
        !x.KyDaKetThuc
          ? pill("Học kỳ chưa kết thúc")
          : x.DaKhoa
            ? pill("Đã khóa")
            : canStep("1.1")
              ? button("Sửa", `result:${x.Id}`) +
                (x.ChoPhepXoa ? button("Xóa", `delete:results:${x.Id}`) : "")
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
    api("/api/candidates?" + periodQuery()),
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
    `<p class="period-summary">Xét ${data.periods.map((p) => `HK${p.HocKy} ${esc(p.NamHoc)}`).join(" · ")} · Cả 3 kỳ phải đạt.</p>` +
    summaryTable(data.summary) +
    `<div class="filter-bar">${button("Tất cả", "filter:all")}${button("Đạt, chưa vào nguồn", "filter:eligible")}${button("Chưa đạt", "filter:failed")}${canStep("1.2") ? button("Lập danh sách đã chọn", "propose", "primary") : ""}</div><form id="candidate-search-form" class="filter-bar"><input name="candidateSearch" placeholder="Mã hoặc họ tên" aria-label="Tìm ứng viên"><select name="candidateCohort" aria-label="Lọc khóa ứng viên">${filterOptions(["K58", "K59", "K60", "K61"], "", "Tất cả khóa")}</select><button class="button">Tìm kiếm</button></form><div id="candidate-table"></div></section><section id="source-lists" role="tabpanel" aria-labelledby="tab-lists" hidden>` +
    table(
      ["Mã", "Đợt", "Đơn vị", "Kỳ xét", "Số HV", "Trạng thái", "Ý kiến", ""],
      lists.map((x) => [
        x.Id,
        esc(x.TenDot),
        esc(x.DonVi),
        `HK${x.HocKyXet} · ${esc(x.NamHoc)}`,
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
      [
        "Tên đợt",
        "Năm học",
        "Kết quả học tập (thang 4)",
        "Đánh giá 508 (thang 10)",
        "Rèn luyện",
        "Trạng thái",
        "",
      ],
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
  state.cache.candidateSearch = "";
  state.cache.candidateCohort = "";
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
  if (x.TrangThaiDuyet === 3 || !can("tochuc")) return "";
  return button("Sửa", `${type === "plans" ? "plan" : "criteria"}:${x.Id}`) +
    button("Xóa", `delete:${type}:${x.Id}`) + button("Thông qua", `approve:${type}:${x.Id}`);
}
function fillCandidates(filter = state.cache.candidateFilter || "all") {
  state.cache.candidateFilter = filter;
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
      (filter === "all" ||
        (filter === "eligible" ? x.eligible && !x.TrongNguon : !x.eligible)) &&
      (!state.cache.candidateCohort ||
        x.KhoaHoc === state.cache.candidateCohort) &&
      searchText(x.HoTen + " " + x.MaHV).includes(
        searchText(state.cache.candidateSearch || ""),
      ),
  );
  $("#candidate-table").innerHTML = pagedTable(
    [
      "Chọn",
      "Mã",
      "Họ tên",
      "Đơn vị",
      "Kết quả học tập TB 3 kỳ (thang 4)",
      "Đánh giá",
      "",
    ],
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
    "candidates",
  );
}
async function renderReports() {
  const data = await api("/api/reports/detail?" + periodQuery());
  const pct = (v) => `${Number(v || 0).toFixed(1)}%`;
  const criteriaText = data.criteria
    ? `${data.criteria.TenDot} (Kết quả học tập (thang 4) ≥ ${Number(data.criteria.DiemToiThieu).toFixed(2)} · Đánh giá 508 (thang 10) ≥ ${Number(data.criteria.DiemChiHuyToiThieu).toFixed(2)} · RL ≥ ${data.criteria.XepLoaiRLToiThieu})`
    : "Chưa có tiêu chí đã thông qua";
  const periodsText = data.periods
    .map((p) => `HK${p.HocKy} ${p.NamHoc}`)
    .join(" · ");
  const unitRows = data.summary.map((x, i) => [
    i + 1,
    esc(x.DonVi),
    x.SoHocVien,
    x.DuDieuKien,
    pct(x.TyLeDuDieuKien),
    x.ChuaDuDieuKien,
    x.DatChuaVaoNguon,
    x.TrongNguon,
    x.DaBoiDuong,
    pct(x.TyLeBoiDuong),
    x.ChiTieu,
    pct(x.TyLeDatChiTieu),
    x.ConThieu,
    x.DeXuat,
    x.GiamDiem,
    x.ConKyLuat,
  ]);
  const t = data.summary_total;
  unitRows.push([
    "",
    `<strong>${esc(t.DonVi)}</strong>`,
    `<strong>${t.SoHocVien}</strong>`,
    `<strong>${t.DuDieuKien}</strong>`,
    `<strong>${pct(t.TyLeDuDieuKien)}</strong>`,
    `<strong>${t.ChuaDuDieuKien}</strong>`,
    `<strong>${t.DatChuaVaoNguon}</strong>`,
    `<strong>${t.TrongNguon}</strong>`,
    `<strong>${t.DaBoiDuong}</strong>`,
    `<strong>${pct(t.TyLeBoiDuong)}</strong>`,
    `<strong>${t.ChiTieu}</strong>`,
    `<strong>${pct(t.TyLeDatChiTieu)}</strong>`,
    `<strong>${t.ConThieu}</strong>`,
    `<strong>${t.DeXuat}</strong>`,
    `<strong>${t.GiamDiem}</strong>`,
    `<strong>${t.ConKyLuat}</strong>`,
  ]);

  const classRows = data.by_class.map((x, i) => [
    i + 1,
    esc(x.DonVi),
    esc(x.KhoaHoc),
    esc(x.Lop),
    x.SoHocVien,
    x.DuDieuKien,
    pct(x.TyLeDuDieuKien),
    x.ChuaDuDieuKien,
    x.DatChuaVaoNguon,
    x.TrongNguon,
    x.DaBoiDuong,
    x.GiamDiem,
    x.ConKyLuat,
  ]);
  const ct = data.class_total;
  classRows.push([
    "",
    `<strong>${esc(ct.DonVi)}</strong>`,
    "",
    "",
    `<strong>${ct.SoHocVien}</strong>`,
    `<strong>${ct.DuDieuKien}</strong>`,
    `<strong>${pct(ct.TyLeDuDieuKien)}</strong>`,
    `<strong>${ct.ChuaDuDieuKien}</strong>`,
    `<strong>${ct.DatChuaVaoNguon}</strong>`,
    `<strong>${ct.TrongNguon}</strong>`,
    `<strong>${ct.DaBoiDuong}</strong>`,
    `<strong>${ct.GiamDiem}</strong>`,
    `<strong>${ct.ConKyLuat}</strong>`,
  ]);

  $("#content").innerHTML =
    heading("Báo cáo thống kê", button("In báo cáo", "print")) +
    yearControl() +
    `<div class="filter-bar"><a class="button primary" href="/api/reports/export-excel?${periodQuery()}" download>Xuất Excel (.xls)</a></div>` +
    `<div class="card section-card">${detailList([
      ["Phạm vi đơn vị", data.meta.PhamViDonVi],
      [
        "Kỳ báo cáo",
        `Học kỳ ${data.meta.HocKyXet} · Năm học ${data.meta.NamHoc}`,
      ],
      ["3 học kỳ đánh giá", periodsText],
      ["Tiêu chí áp dụng", criteriaText],
      ["Người lập", data.meta.NguoiLap],
      ["Ngày xuất", dateText(data.meta.NgayXuat)],
    ])}</div>` +
    "<h2>I. Tổng hợp chỉ tiêu nguồn phát triển Đảng theo đơn vị</h2>" +
    table(
      [
        "STT",
        "Đơn vị",
        "Tổng HV",
        "Đủ ĐK",
        "Tỷ lệ đủ ĐK",
        "Chưa đủ ĐK",
        "Đạt chưa vào nguồn",
        "Đã vào nguồn",
        "Đã bồi dưỡng",
        "Tỷ lệ BD",
        "Chỉ tiêu",
        "Đạt CT",
        "Còn thiếu",
        "Có thể bổ sung",
        "Giảm điểm",
        "Còn kỷ luật",
      ],
      unitRows,
    ) +
    "<h2>II. Thống kê chi tiết theo Khóa / Lớp</h2>" +
    table(
      [
        "STT",
        "Đơn vị",
        "Khóa",
        "Lớp",
        "Tổng HV",
        "Đủ ĐK",
        "Tỷ lệ đủ ĐK",
        "Chưa đủ ĐK",
        "Đạt chưa vào nguồn",
        "Đã vào nguồn",
        "Đã bồi dưỡng",
        "Giảm điểm",
        "Còn kỷ luật",
      ],
      classRows,
    ) +
    "<h2>III. Tổng hợp các đợt xét danh sách nguồn trong năm học</h2>" +
    table(
      [
        "STT",
        "Tên đợt",
        "Đơn vị",
        "Học kỳ xét",
        "Ngày lập",
        "Số HV",
        "Trạng thái",
        "Ngày duyệt",
        "Ý kiến Chi ủy",
      ],
      data.source_lists.map((x, i) => [
        i + 1,
        esc(x.TenDot),
        esc(x.DonVi),
        `HK${x.HocKyXet}`,
        dateText(x.NgayLap),
        x.SoHocVien,
        pill(x.TrangThaiTen),
        dateText(x.NgayDuyet),
        esc(x.YKien || "—"),
      ]),
    ) +
    "<h2>IV. Phân tích nguyên nhân chưa đủ điều kiện</h2>" +
    table(
      ["STT", "Nguyên nhân chưa đạt", "Số học viên", "Tỷ lệ / chưa đạt"],
      data.failure_reasons.map((x, i) => [
        i + 1,
        esc(x.LyDo),
        x.SoHocVien,
        pct(x.TyLe),
      ]),
    );
}
async function renderAudit() {
  const [users, check, logins] = await Promise.all([
    api("/api/audit/users"),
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
    `<div class="card section-card">${esc(state.user.HoTen)} · ${esc(roleName[state.user.MaNhom])} · ${esc(can("hocvien") ? state.user.MaHV : state.user.PhamViDonVi || "Toàn hệ thống")}${state.user.HetHanTaiKhoan ? ` · Hết hạn: ${dateText(state.user.HetHanTaiKhoan)}` : ""}</div>`;
  if (!can("quantri")) return;
  const [users, rights, period] = await Promise.all([
    api("/api/users"),
    api("/api/permissions"),
    api("/api/academic-period"),
  ]);
  Object.assign(state.cache, { users, rights, currentPeriod: period });
  $("#content").innerHTML +=
    `<section class="card section-card"><h2>Học kỳ hiện tại</h2><p>HK${period.HocKy} · ${esc(period.NamHoc)}</p>${button("Chọn học kỳ", "academic-period")}</section>` +
    "<h2>Tài khoản</h2>" +
    button("Tạo tài khoản", "user:new") +
    table(
      ["Tài khoản", "Họ tên", "Vai trò", "Phạm vi", "Trạng thái", ""],
      users.map((x) => [
        esc(x.TenDangNhap),
        esc(x.HoTen),
        esc(roleName[x.MaNhom] || "Vai trò đã ngừng sử dụng"),
        esc(x.MaHV || x.PhamViDonVi || (x.HetHanTaiKhoan ? `Hết hạn: ${dateText(x.HetHanTaiKhoan)}` : "Toàn hệ thống")),
        x.HoatDong ? "Hoạt động" : "Đã khóa",
        x.Id !== state.user.Id
          ? button("Sửa", `user:${x.Id}`) +
            (roleName[x.MaNhom]
              ? button(
                  x.HoatDong ? "Khóa" : "Kích hoạt",
                  `active:${x.Id}:${x.HoatDong ? 0 : 1}`,
                )
              : "")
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
      "Yêu cầu điều chỉnh",
      button("Gửi yêu cầu điều chỉnh", "correction"),
    ) +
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

async function renderInspections() {
  const [sources, notes, students] = await Promise.all([
    api("/api/source-lists"), api("/api/inspections"), api("/api/students"),
  ]);
  Object.assign(state.cache, { sources, inspections: notes, students });
  $("#content").innerHTML = heading("Kiểm tra, đối chiếu") +
    "<h2>Danh sách đã thông qua</h2>" +
    table(["Đợt xét", "Đơn vị", "Năm học", "Số học viên", ""],
      sources.filter((x) => x.TrangThaiDuyet === 3).map((x) => [
        esc(x.TenDot), esc(x.DonVi), esc(x.NamHoc), x.SoHocVien,
        button("Chi tiết", `source-detail:${x.Id}`) +
        (can("kiemtra") ? button("Ghi đối chiếu", `inspection:${x.Id}`) : ""),
      ])) + "<h2>Kết quả đối chiếu</h2>" +
    table(["Đợt xét", "Người kiểm tra", "Kết quả", "Ngày ghi", ""], notes.map((x) => [
      esc(x.TenDot), esc(x.NguoiKiemTra), esc(x.KetQua), dateTimeText(x.NgayTao),
      button("Chi tiết", `inspection-detail:${x.Id}`),
    ]));
}
