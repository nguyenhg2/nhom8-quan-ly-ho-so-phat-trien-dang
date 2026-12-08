async function renderDashboard() {
  const data = await api("/api/dashboard"),
    c = data.counts,
    all = Math.max(c.hoc_vien, 1);
  $("#content").innerHTML =
    heading(
      "Tổng quan điều hành",
      `Xin chào ${state.user.HoTen}. Theo dõi toàn bộ tiến trình hồ sơ trong phạm vi được phân quyền.`,
    ) +
    `<section class="hero-card"><div><p class="eyebrow light">HỆ THỐNG THÔNG TIN NỘI BỘ</p><h2>Mọi hồ sơ, một tiến trình rõ ràng.</h2><p>Rà soát nguồn, ghi nhận thẩm tra và theo dõi các quyết định của tổ chức Đảng. Hệ thống hỗ trợ nghiệp vụ và nhắc hạn để con người xem xét đúng thời điểm.</p></div><div class="hero-symbol" aria-hidden="true">✦</div></section><div class="stats">${[
      ["Học viên", c.hoc_vien],
      ["Trong nguồn", c.trong_nguon],
      ["Đã nộp đơn", c.da_nop_don],
      ["Đã kết nạp", c.da_ket_nap],
      ["Chính thức", c.chinh_thuc],
    ]
      .map(
        ([label, value]) =>
          `<div class="card stat-card"><div class="stat-label">${label}</div><div class="stat-value">${value}</div><div class="stat-foot">Trong phạm vi quản lý</div></div>`,
      )
      .join(
        "",
      )}</div><div class="section-grid"><section class="card section-card"><h2>Tiến độ hồ sơ</h2><p class="section-sub">Tổng hợp theo các mốc chính</p>${[
      ["Trong nguồn", c.trong_nguon],
      ["Đã nộp đơn", c.da_nop_don],
      ["Đã kết nạp", c.da_ket_nap],
      ["Chính thức", c.chinh_thuc],
    ]
      .map(
        ([name, count]) =>
          `<div class="progress-row"><span>${name}</span><div class="progress-track"><div class="progress-fill" style="width:${Math.round((count / all) * 100)}%"></div></div><span>${count}</span></div>`,
      )
      .join(
        "",
      )}</section><section class="card section-card"><h2>Truy cập nhanh</h2><p class="section-sub">Các thao tác thường dùng</p><div class="quick-actions">${[
      ["Hồ sơ học viên", "cases"],
      ["Nghiệp vụ hồ sơ", "workflow"],
      ["Danh sách nguồn", "sources"],
      ["Kế hoạch và tiêu chí", "plans"],
    ]
      .filter((x) =>
        navItems.find((n) => n[0] === x[1])?.[3].includes(state.user.MaNhom),
      )
      .map(
        ([label, page]) =>
          `<button class="quick-link" data-page="${page}">${label}<span>›</span></button>`,
      )
      .join("")}</div></section></div>`;
}

async function renderCase() {
  await renderCaseCore();
  const item = state.cache.case;
  if (!item) return;
  const status = $("#content .detail-header > div:last-child");
  if (status)
    status.innerHTML = pill(item.closure ? "Không kết nạp" : item.status);
  $("#content .page-actions").insertAdjacentHTML(
    "beforeend",
    button("In hồ sơ", "print-report"),
  );
  if (
    state.user.MaNhom === "tochuc" &&
    !item.closure &&
    !item.decisions.some((x) => x.Loai === "Kết nạp") &&
    !item.steps.LEKETNAP.length
  )
    $("#content .page-actions").insertAdjacentHTML(
      "beforeend",
      button("Ghi nhận không kết nạp", "non-admission"),
    );
  if (item.closure)
    $("#content").insertAdjacentHTML(
      "beforeend",
      `<section class="card section-card" style="margin-top:18px"><h2>Hồ sơ không kết nạp</h2><p>Ngày kết thúc: ${dateText(item.closure.NgayKetThuc)}. ${esc(item.closure.LyDo)}</p><p class="small-note">${item.closure.NgayXoaNhayCam ? "Đã xóa trường nhạy cảm theo thời hạn lưu trữ." : "Trường nhạy cảm sẽ được xóa sau 24 tháng từ ngày kết thúc."}</p></section>`,
    );
  if (item.relatives?.length)
    $("#content").insertAdjacentHTML(
      "beforeend",
      `<section class="card section-card" style="margin-top:18px"><h2>Thân nhân trong lý lịch</h2>${item.relatives.map((x) => `<div class="kv"><span>${esc(x.QuanHe)} · ${esc(x.HoTen)}</span><strong>${esc(x.DanToc || "")} ${x.NamSinh ? `· ${x.NamSinh}` : ""}<br><small>${esc(x.HoanCanhKinhTe || "")}</small></strong></div>`).join("")}</section>`,
    );
  if (item.verification_details?.length)
    $("#content").insertAdjacentHTML(
      "beforeend",
      `<section class="card section-card" style="margin-top:18px"><h2>Chi tiết xác minh</h2>${item.verification_details.map((x) => `<div class="kv"><span>${esc(x.NoiDung)}</span><strong>${esc(x.KetQua)}</strong></div>`).join("")}</section>`,
    );
  if (item.amendments?.length)
    $("#content").insertAdjacentHTML(
      "beforeend",
      `<section class="card section-card" style="margin-top:18px"><h2>Phụ lục điều chỉnh đã duyệt</h2><p class="small-note">Giữ dữ liệu gốc và hiển thị nội dung điều chỉnh cùng quyết định phê duyệt.</p>${item.amendments.map((x) => `<div class="kv"><span>#${x.Id} · ${dateText(x.NgayDuyet)}</span><strong>${esc(x.BangDuLieu)}.${esc(x.TruongDuLieu)}: ${esc(x.GiaTriCu ?? "—")} → ${esc(x.NoiDungDeNghi)}<br><small>${esc(x.LyDoXuLy || x.LyDo)}</small></strong></div>`).join("")}</section>`,
    );
  if (item.appraisal_history?.length)
    $("#content").insertAdjacentHTML(
      "beforeend",
      `<section class="card section-card" style="margin-top:18px"><h2>Lịch sử thẩm định</h2>${item.appraisal_history.map((x) => `<div class="kv"><span>${dateText(x.NgayThamDinh)} · ${esc(x.NguoiTao)}</span><strong>${esc(x.KetQua)}${x.GhiChu ? ` · ${esc(x.GhiChu)}` : ""}</strong></div>`).join("")}</section>`,
    );
  const discipline = item.results.filter((x) => x.HinhThucKyLuat);
  if (discipline.length)
    $("#content").insertAdjacentHTML(
      "beforeend",
      `<section class="card section-card" style="margin-top:18px"><h2>Thông tin kỷ luật</h2>${discipline.map((x) => `<div class="kv"><span>${esc(x.NamHoc)} · HK ${esc(x.HocKy)}</span><strong>${esc(x.HinhThucKyLuat)}</strong></div>`).join("")}</section>`,
    );
  $("#content").insertAdjacentHTML("beforeend", renderCaseDocuments(item));
  if (item.decisions.length)
    $("#content").insertAdjacentHTML(
      "beforeend",
      `<section class="card section-card" style="margin-top:18px"><h2>Bản in quyết định</h2>${item.decisions.map((x) => `<p><a class="row-link" target="_blank" rel="noopener" href="/api/cases/${encodeURIComponent(state.selectedCase)}/documents/QUYETDINH/${x.Id}/print">${esc(x.Loai)} · ${esc(x.SoQD)}</a></p>`).join("")}</section>`,
    );
}

const caseFieldLabels = {
  SoGiay: "Số giấy",
  SoNQ: "Số nghị quyết",
  SoPhieu: "Số phiếu",
  NgayCap: "Ngày cấp",
  NgayNop: "Ngày nộp",
  NgayLap: "Ngày lập",
  NgayNQ: "Ngày nghị quyết",
  NgayGT: "Ngày giới thiệu",
  NgayHop: "Ngày họp",
  NgayThamTra: "Ngày thẩm tra",
  NgayThamDinh: "Ngày thẩm định",
  NgayLe: "Ngày lễ",
  MaDV: "Mã đảng viên",
  MaDVGiupDo: "Đảng viên giúp đỡ",
  TongSo: "Tổng số",
  CoMat: "Có mặt",
  TanThanh: "Tán thành",
  TyLeTanThanh: "Tỷ lệ tán thành",
  KetQua: "Kết quả",
  KetLuan: "Kết luận",
  KetLuanThamTra: "Kết luận thẩm tra",
  NoiDung: "Nội dung",
  YKienDoan: "Ý kiến Đoàn",
  YKienCuTru: "Ý kiến nơi cư trú",
  UuDiem: "Ưu điểm",
  KhuyetDiem: "Khuyết điểm",
  QueQuan: "Quê quán",
  DanToc: "Dân tộc",
  DeNghi: "Đề nghị",
  GhiChu: "Ghi chú",
};
function renderCaseDocuments(item) {
  const cards = Object.entries(item.steps).flatMap(([tableName, records]) =>
    records.map((record) => {
      const code = Object.keys(stepTable).find(
        (key) => stepTable[key] === tableName,
      );
      const title =
        state.meta?.all_steps.find((step) => step.code === code)?.title ||
        tableName;
      const fields = Object.entries(record)
        .filter(
          ([key, value]) =>
            !["Id", "PhienBan", "TrangThaiDuyet", "TepDinhKem"].includes(key) &&
            value != null &&
            value !== "",
        )
        .map(([key, value]) => {
          const shown =
            key === "TyLeTanThanh"
              ? `${(Number(value) * 100).toFixed(1)}%`
              : /^\d{4}-\d{2}-\d{2}$/.test(String(value))
                ? dateText(value)
                : esc(value);
          return `<div class="kv"><span>${esc(caseFieldLabels[key] || key)}</span><strong>${shown}</strong></div>`;
        })
        .join("");
      const file =
        record.TepDinhKem && state.user.MaNhom !== "hocvien"
          ? `<p><a class="row-link" href="/api/files/${encodeURIComponent(record.TepDinhKem)}" target="_blank" rel="noopener">Mở tệp đính kèm</a></p>`
          : "";
      const printUrl = `/api/cases/${encodeURIComponent(state.selectedCase)}/documents/${tableName}/${record.Id}/print`;
      return `<section class="card section-card" style="margin-top:18px"><h2>${esc(title)}</h2>${fields}${file}<p><a class="row-link" href="${printUrl}" target="_blank" rel="noopener">In văn bản</a></p></section>`;
    }),
  );
  return cards.length
    ? `<div class="case-documents">${cards.join("")}</div>`
    : "";
}
async function renderCases() {
  const rows = await api("/api/cases");
  state.cache.cases = rows;
  $("#content").innerHTML =
    heading(
      "Hồ sơ học viên",
      "Tra cứu trạng thái và mở từng hồ sơ để xem các bước đã ghi nhận.",
    ) +
    directoryControls("case", "Tìm theo mã hoặc họ tên", [
      ["MaHV", "Mã học viên"],
      ["HoTen", "Họ tên"],
      ["DonVi", "Đơn vị"],
      ["Lop", "Lớp"],
      ["TienTrinh", "Tiến trình"],
    ]) +
    `<div id="case-table"></div>`;
  fillCaseTable(rows);
}
function directoryControls(name, placeholder, fields) {
  return `<div class="filter-bar"><input id="${name}-search" class="search-input" placeholder="${esc(placeholder)}" aria-label="${esc(placeholder)}"><select id="${name}-sort" aria-label="Tiêu chí sắp xếp">${fields.map(([key, label]) => `<option value="${esc(key)}" ${key === "HoTen" ? "selected" : ""}>Sắp xếp: ${esc(label)}</option>`).join("")}</select><select id="${name}-direction" aria-label="Thứ tự sắp xếp"><option value="asc">Tăng dần</option><option value="desc">Giảm dần</option></select></div>`;
}
function fillCaseTable(rows) {
  $("#case-table").innerHTML = table(
    ["Mã học viên", "Họ tên", "Đơn vị", "Lớp", "Tiến trình", ""],
    rows.map((r) => [
      `<a href="#" class="row-link" data-case="${esc(r.MaHV)}">${esc(r.MaHV)}</a>`,
      esc(r.HoTen),
      esc(r.DonVi),
      esc(r.Lop),
      pill(r.TienTrinh),
      `<button class="button small" data-case="${esc(r.MaHV)}">Xem hồ sơ</button>`,
    ]),
    { search: false, sort: false },
  );
}

const stepTable = {
  1.4: "GIAYCNBD",
  1.5: "DONXIN",
  1.6: "LYLICH",
  1.7: "NQGIOITHIEUDOAN",
  1.8: "GIAYGT",
  2.1: "PHIEUXACMINH",
  2.2: "LYLICH",
  2.3: "TONGHOPYKIEN",
  2.4: "NQKETNAP",
  2.5: "THAMDINH",
  2.6: "NQDANGUYKN",
  2.7: "QUYETDINH",
  2.8: "LEKETNAP",
  3.1: "BANTUKD",
  3.2: "BANNHANXET",
  3.3: "TONGHOPYKIENDB",
  3.4: "NQCHINHTHUC",
  3.5: "NQDANGUYCT",
  3.6: "QUYETDINH",
};
async function renderCaseCore() {
  const code = state.selectedCase;
  if (!code) return navigate("cases");
  const item = await api(`/api/cases/${encodeURIComponent(code)}`),
    s = item.student;
  state.cache.case = item;
  const done = (step) => {
    if (step.code === "1.2" || step.code === "1.3")
      return item.source.some(
        (x) => step.code === "1.2" || x.TrangThaiDuyet === 3,
      );
    if (step.code === "1.1") return item.results.length > 0;
    if (step.code === "3.7") return false;
    if (step.code === "2.2") return !!item.steps.LYLICH?.[0]?.NgayThamTra;
    if (step.code === "2.7" || step.code === "3.6")
      return item.decisions.some(
        (x) => x.Loai === (step.code === "2.7" ? "Kết nạp" : "Chính thức"),
      );
    return (item.steps[stepTable[step.code]] || []).length > 0;
  };
  const groups = [
    ["Nguồn và hồ sơ xin vào Đảng", "1."],
    ["Thẩm tra và xét kết nạp", "2."],
    ["Dự bị và công nhận chính thức", "3."],
  ];
  let finished = Object.values(stepTable).filter(
    (value, index, array) =>
      array.indexOf(value) === index && (item.steps[value] || []).length,
  ).length;
  $("#content").innerHTML =
    heading(
      "Chi tiết hồ sơ",
      `Mã ${s.MaHV} · ${s.DonVi}`,
      state.user.MaNhom === "hocvien"
        ? button("Yêu cầu điều chỉnh", "new-correction", "primary")
        : item.closure
          ? ""
          : button("Ghi nhận nghiệp vụ", "goto-workflow", "primary"),
    ) +
    `<section class="detail-header"><div><p class="eyebrow">HỌC VIÊN</p><h2>${esc(s.HoTen)}</h2><p>${esc(s.MaHV)} · ${esc(s.Lop || "Chưa có lớp")} · ${esc(s.DonVi)}</p><p>Ngày sinh: ${dateText(s.NgaySinh)} · ${s.NgaySinh ? `${ageText(s.NgaySinh)} tuổi` : "Chưa rõ tuổi"} · Khóa ${esc(s.KhoaHoc || "—")}</p>${s.Email ? `<p>Email: ${esc(s.Email)}</p>` : ""}</div><div>${pill(item.decisions.some((x) => x.Loai === "Chính thức") ? "Đã chính thức" : item.steps.LEKETNAP.length ? "Đang dự bị" : item.source.some((x) => x.TrangThaiDuyet === 3) ? "Trong nguồn" : "Chờ xét")}</div></section><div class="detail-grid"><div class="card timeline"><h2>Tiến trình hồ sơ</h2>${groups
      .map(
        ([title, prefix]) =>
          `<div class="timeline-group"><h3>${title}</h3>${(
            state.meta?.all_steps || []
          )
            .filter(
              (step) => step.code.startsWith(prefix) && step.code !== "3.7",
            )
            .map(
              (step) =>
                `<div class="timeline-item ${done(step) ? "done" : ""}"><div><strong>${esc(step.code)} · ${esc(step.title)}</strong><small>${done(step) ? "Đã ghi nhận" : "Chưa ghi nhận"}</small></div></div>`,
            )
            .join("")}</div>`,
      )
      .join(
        "",
      )}</div><div class="detail-side"><div class="card"><h2>Thông tin học tập</h2>${item.results.length ? item.results.map((x) => `<div class="kv"><span>${esc(x.NamHoc)} · HK ${x.HocKy}</span><strong>${x.DiemTB} · ${esc(x.XepLoaiRL)} · <a class="row-link" target="_blank" rel="noopener" href="/api/cases/${encodeURIComponent(state.selectedCase)}/documents/KETQUAHTRL/${x.Id}/print">In</a>${state.user.MaNhom === "canbo" ? ` · <button class="row-link inline-action" data-action="edit-result:${x.Id}">Sửa</button> · <button class="row-link inline-action" data-action="delete-result:${x.Id}">Xóa</button>` : ""}</strong></div>`).join("") : `<p class="small-note">Chưa cập nhật kết quả.</p>`}</div><div class="card"><h2>Danh sách nguồn</h2>${item.source.length ? item.source.map((x) => `<div class="kv"><span>${esc(x.TenDot)}</span>${pill(statusName[x.TrangThaiDuyet] || "Chờ xét")}</div>`).join("") : `<p class="small-note">Chưa có danh sách nguồn.</p>`}</div><div class="card"><h2>Lý lịch</h2>${
      item.biodata
        ? Object.entries(item.biodata)
            .map(
              ([key, value]) =>
                `<div class="kv"><span>${esc({ QueQuan: "Quê quán", DanToc: "Dân tộc", TonGiao: "Tôn giáo", NoiO: "Nơi ở", HoanCanhKinhTe: "Hoàn cảnh kinh tế", LichSuBanThan: "Lịch sử bản thân" }[key] || key)}</span><strong>${esc(value)}</strong></div>`,
            )
            .join("")
        : `<p class="small-note">Chưa nộp lý lịch.</p>`
    }<p class="small-note">Thông tin nhạy cảm chỉ hiển thị cho người có nhiệm vụ.</p></div><div class="card"><h2>Quyết định</h2>${item.decisions.length ? item.decisions.map((x) => `<div class="kv"><span>${esc(x.Loai)} · ${dateText(x.NgayQD)}</span><strong>${esc(x.SoQD)}</strong></div>`).join("") : `<p class="small-note">Chưa có quyết định.</p>`}</div></div></div>`;
}

async function renderStudents() {
  const rows = await api("/api/students");
  state.cache.students = rows;
  $("#content").innerHTML =
    heading(
      "Danh mục học viên",
      "Thông tin cơ bản theo đơn vị; dữ liệu minh họa dùng để kiểm thử hệ thống.",
      ["canbo", "quantri"].includes(state.user.MaNhom)
        ? button("Thêm học viên", "new-student", "primary") +
            (state.user.MaNhom === "canbo"
              ? button("Nhập học viên CSV", "bulk-students") +
                button("Nhập kết quả CSV", "bulk-results")
              : "")
        : "",
    ) +
    directoryControls("student", "Tìm theo mã hoặc họ tên", [
      ["MaHV", "Mã học viên"],
      ["HoTen", "Họ tên"],
      ["NgaySinh", "Ngày sinh"],
      ["DonVi", "Đơn vị"],
      ["Lop", "Lớp"],
      ["KhoaHoc", "Khóa"],
      ["TrangThai", "Trạng thái"],
    ]) +
    `<div id="students-table"></div>`;
  fillStudentTable(rows);
}
function fillStudentTable(rows) {
  $("#students-table").innerHTML = table(
    ["Mã", "Họ tên", "Ngày sinh", "Đơn vị", "Lớp", "Khóa", "Trạng thái", ""],
    rows.map((x) => [
      state.user.MaNhom === "quantri"
        ? esc(x.MaHV)
        : `<a class="row-link" href="#" data-case="${esc(x.MaHV)}">${esc(x.MaHV)}</a>`,
      esc(x.HoTen),
      dateText(x.NgaySinh),
      esc(x.DonVi),
      esc(x.Lop),
      esc(x.KhoaHoc),
      pill(x.TrangThai),
      ["canbo", "quantri"].includes(state.user.MaNhom)
        ? button("Sửa", `edit-student:${x.MaHV}`) +
          button("Xóa", `delete-student:${x.MaHV}`)
        : "",
    ]),
    { search: false, sort: false },
  );
}

async function renderMembers() {
  const rows = await api("/api/members");
  state.cache.members = rows;
  $("#content").innerHTML =
    heading(
      "Danh mục đảng viên",
      "Đảng viên chính thức có thể giới thiệu và giúp đỡ học viên khi đáp ứng thời gian cùng học tập.",
      ["chiuy", "quantri"].includes(state.user.MaNhom)
        ? button("Thêm đảng viên", "new-member", "primary")
        : "",
    ) +
    directoryControls("member", "Tìm theo mã hoặc họ tên", [
      ["MaDV", "Mã đảng viên"],
      ["HoTen", "Họ tên"],
      ["DonVi", "Đơn vị"],
      ["TrangThai", "Trạng thái"],
      ["NgayChinhThuc", "Ngày chính thức"],
    ]) +
    `<div id="members-table"></div>`;
  fillMemberTable(rows);
}
function fillMemberTable(rows) {
  $("#members-table").innerHTML = table(
    ["Mã đảng viên", "Họ tên", "Đơn vị", "Trạng thái", "Ngày chính thức", ""],
    rows.map((x) => [
      esc(x.MaDV),
      esc(x.HoTen),
      esc(x.DonVi),
      pill(x.TrangThai),
      dateText(x.NgayChinhThuc),
      ["chiuy", "quantri"].includes(state.user.MaNhom)
        ? button("Sửa", `edit-member:${x.MaDV}`) +
          button("Xóa", `delete-member:${x.MaDV}`)
        : "",
    ]),
    { search: false, sort: false },
  );
}

async function renderWorkflow() {
  if (!state.meta) state.meta = await api("/api/meta");
  const steps = state.meta.steps;
  const groups = [
    ["Nguồn & hồ sơ", "1.", "Chuẩn bị nguồn, tiếp nhận giấy tờ"],
    ["Thẩm tra & kết nạp", "2.", "Xác minh, biểu quyết, quyết định"],
    ["Dự bị & chính thức", "3.", "Theo dõi 12 tháng và công nhận"],
  ];
  $("#content").innerHTML =
    heading(
      "Nghiệp vụ hồ sơ",
      "Chọn một chức năng để nhập dữ liệu và ghi nhận trên hồ sơ.",
    ) +
    `<div class="notice" style="margin-bottom:18px">Nghị quyết và quyết định được ghi nhận từ văn bản giấy đã ký. Hệ thống kiểm tra điều kiện và nhắc hạn, không thay cấp ủy ra quyết định.</div><div class="workflow-grid">${groups
      .map(
        ([title, prefix, desc]) =>
          `<section class="card workflow-column"><h2>${title}</h2><p>${desc}</p>${
            steps.filter((x) => x.code.startsWith(prefix)).length
              ? steps
                  .filter((x) => x.code.startsWith(prefix))
                  .map(
                    (x) =>
                      `<div class="step-card"><span class="step-num">${esc(x.code)}</span><span class="step-title">${esc(x.title)}</span><button type="button" class="button small" data-action="step:${x.code}">Mở</button></div>`,
                  )
                  .join("")
              : `<p class="small-note">Vai trò này không có chức năng ở giai đoạn này.</p>`
          }</section>`,
      )
      .join("")}</div>`;
}

async function renderPlansCore() {
  const [plans, criteria] = await Promise.all([
    api("/api/plans"),
    api("/api/criteria"),
  ]);
  state.cache.plans = plans;
  state.cache.criteria = criteria;
  $("#content").innerHTML =
    heading(
      "Kế hoạch & tiêu chí",
      "Kế hoạch và tiêu chí được cán bộ tổ chức lập, cấp ủy xem xét trước khi áp dụng.",
      state.user.MaNhom === "tochuc"
        ? button("Lập kế hoạch", "new-plan", "primary") +
            button("Thêm tiêu chí", "new-criteria")
        : "",
    ) +
    `<div class="section-grid"><div><div class="table-head"><h2>Kế hoạch phát triển</h2></div>${table(
      [
        "Mã",
        "Tên kế hoạch",
        "Năm học",
        "Đơn vị",
        "Nguồn / Kết nạp",
        "Trạng thái",
        "",
      ],
      plans.map((x) => [
        esc(x.Id),
        esc(x.TenKeHoach),
        esc(x.NamHoc),
        esc(x.DonVi),
        `${x.ChiTieuNguon} / ${x.ChiTieuKetNap}`,
        pill(statusName[x.TrangThaiDuyet] || "Chờ xét"),
        state.user.MaNhom === "chiuy" && x.TrangThaiDuyet !== 3
          ? `<button class="button small" data-action="approve-plan:${x.Id}">Duyệt</button>`
          : state.user.MaNhom === "tochuc" && x.TrangThaiDuyet !== 3
            ? `<button class="button small" data-action="milestone:${x.Id}">Thêm mốc</button><button class="button small" data-action="edit-plan:${x.Id}">Sửa</button><button class="button small" data-action="delete-plan:${x.Id}">Xóa</button>`
            : "",
      ]),
    )}</div><div><div class="table-head"><h2>Tiêu chí xét nguồn</h2></div>${table(
      [
        "Đợt",
        "Năm học",
        "Điểm ≥",
        "Chỉ huy ≥",
        "Rèn luyện ≥",
        "Trạng thái",
        "",
      ],
      criteria.map((x) => [
        esc(x.TenDot),
        esc(x.NamHoc),
        esc(x.DiemToiThieu),
        esc(x.DiemChiHuyToiThieu),
        esc(x.XepLoaiRLToiThieu),
        pill(statusName[x.TrangThaiDuyet] || "Chờ xét"),
        state.user.MaNhom === "chiuy" && x.TrangThaiDuyet !== 3
          ? `<button class="button small" data-action="approve-criteria:${x.Id}">Duyệt</button>`
          : state.user.MaNhom === "tochuc" && x.TrangThaiDuyet !== 3
            ? `<button class="button small" data-action="edit-criteria:${x.Id}">Sửa</button><button class="button small" data-action="delete-criteria:${x.Id}">Xóa</button>`
            : "",
      ]),
    )}</div></div>`;
}

async function renderAlerts() {
  const rows = await api("/api/alerts");
  state.cache.alerts = rows;
  $("#content").innerHTML =
    heading(
      "Cảnh báo thời hạn",
      "Ngày làm việc được tính trừ thứ Bảy, Chủ nhật và các ngày nghỉ đã cấu hình.",
    ) +
    `<div class="notice" style="margin-bottom:18px">Cảnh báo chỉ phục vụ đôn đốc. Quyết định và mốc kế hoạch do cấp có thẩm quyền xác nhận.</div>` +
    table(
      ["Học viên", "Đơn vị", "Khâu", "Ngày còn lại / lệch", "Mức", "Xử lý"],
      rows.map((x) => [
        `<a href="#" data-case="${esc(x.MaHV)}" class="row-link">${esc(x.MaHV)} · ${esc(x.HoTen)}</a>`,
        esc(x.DonVi),
        esc(x.NoiDung || x.Loai),
        esc(x.SoNgayCon),
        pill(
          x.Loai === "THIEU_HS"
            ? "Thiếu hồ sơ"
            : x.MucDo === 3
              ? "Quá hạn"
              : "Sắp đến hạn",
        ),
        (x.TrangThai === "Mới"
          ? button("Xác nhận đã xem", `alert-seen:${x.Id}`)
          : pill("Đã xem")) +
          (["THIEU_HS", "LECH_KH"].includes(x.Loai)
            ? button("Lập phiếu", `new-collection:${x.Id}`)
            : ""),
      ]),
    );
}

async function renderCollectionRequests() {
  const rows = await api("/api/collection-requests");
  state.cache.collections = rows;
  $("#content").innerHTML =
    heading(
      "Thu thập bổ sung",
      "Lập phiếu từ văn bản đã ký, theo dõi hạn trả lời và liên kết kết quả đã nhập vào hồ sơ.",
      button("Lập yêu cầu", "new-collection", "primary"),
    ) +
    table(
      [
        "Mã",
        "Học viên",
        "Nội dung",
        "Văn bản",
        "Hạn trả lời",
        "Trạng thái",
        "",
      ],
      rows.map((x) => [
        esc(x.Id),
        `${esc(x.MaHV)} · ${esc(x.HoTen)}`,
        `${esc(x.BangDuLieu)}.${esc(x.TruongDuLieu)}<br><small>${esc(x.NoiDungDeNghi)}</small>`,
        esc(x.SoVanBan),
        dateText(x.HanTraLoi),
        pill(x.QuaHan ? "Quá hạn" : x.TrangThai) +
          (x.KhoaKetQua
            ? `<br><small>Kết quả: ${esc(x.BangKetQua)} #${esc(x.KhoaKetQua)}</small>`
            : ""),
        `<a class="button small" href="/api/collection-requests/${x.Id}/print" target="_blank" rel="noopener">In phiếu</a>` +
          (x.TrangThai === "Chờ trả lời"
            ? button("Ghi kết quả", `collection-result:${x.Id}`)
            : ""),
      ]),
    );
}

async function renderReportsCore() {
  const rows = await api("/api/reports");
  $("#content").innerHTML =
    heading(
      "Báo cáo thống kê",
      "Số liệu chốt tại thời điểm lập báo cáo theo kỳ và đơn vị.",
      button("Lập báo cáo", "step:3.7", "primary"),
    ) +
    table(
      [
        "Mã",
        "Kỳ báo cáo",
        "Đơn vị",
        "Nguồn",
        "Bồi dưỡng",
        "Nộp đơn",
        "Kết nạp",
        "Chính thức",
        "Chỉ tiêu",
      ],
      rows.map((x) => [
        esc(x.Id),
        `${dateText(x.TuNgay)} – ${dateText(x.DenNgay)}`,
        esc(x.DonVi || "Toàn Học viện"),
        esc(x.ThongKe.nguon),
        esc(x.ThongKe.boi_duong),
        esc(x.ThongKe.nop_don),
        esc(x.ThongKe.ket_nap),
        esc(x.ThongKe.chinh_thuc),
        esc(x.ThongKe.chi_tieu_ket_nap),
      ]),
    );
}

async function renderCorrections() {
  const rows = await api("/api/corrections");
  $("#content").innerHTML =
    heading(
      "Yêu cầu điều chỉnh",
      "Mỗi yêu cầu chỉ rõ bản ghi, trường và giá trị đề nghị; người xử lý phải nêu lý do.",
      button("Tạo yêu cầu", "new-correction", "primary"),
    ) +
    table(
      [
        "Mã",
        "Học viên",
        "Bản ghi",
        "Trường / giá trị đề nghị",
        "Lý do",
        "Trạng thái",
        "",
      ],
      rows.map((x) => [
        esc(x.Id),
        `${esc(x.MaHV)} · ${esc(x.HoTen)}`,
        `${esc(x.BangDuLieu)} · ${esc(x.KhoaBanGhi || "—")}`,
        `${esc(x.TruongDuLieu || "—")}: ${esc(x.NoiDungDeNghi || "—")}`,
        `${esc(x.LyDo)}${x.LyDoXuLy ? `<br><small>Xử lý: ${esc(x.LyDoXuLy)}</small>` : ""}`,
        pill(x.TrangThai),
        ["chiuy", "tochuc"].includes(state.user.MaNhom) &&
        x.TrangThai === "Chờ duyệt"
          ? `<button class="button small" data-action="decide-correction:${x.Id}">Xử lý</button>`
          : " ",
      ]),
    );
}

async function renderAdminCore() {
  const [users, logins, check] = await Promise.all([
    api("/api/users"),
    api("/api/logins"),
    api("/api/audit/verify"),
  ]);
  state.cache.users = users;
  $("#content").innerHTML =
    heading(
      "Quản trị hệ thống",
      "Quản lý tài khoản và kiểm tra chuỗi nhật ký thao tác.",
      button("Tạo tài khoản", "new-user", "primary"),
    ) +
    `<div class="notice" style="margin-bottom:18px">Chuỗi nhật ký: <strong>${check.valid ? `Hợp lệ · ${check.checked} bản ghi` : `Phát hiện thay đổi tại bản ghi ${check.first_bad_id}`}</strong></div><div class="table-head"><h2>Tài khoản</h2></div>` +
    table(
      ["Tên đăng nhập", "Họ tên", "Vai trò", "Đơn vị", "Trạng thái", ""],
      users.map((x) => [
        esc(x.TenDangNhap),
        esc(x.HoTen),
        esc(roleName[x.MaNhom]),
        esc(x.PhamViDonVi || "Toàn hệ thống"),
        pill(x.HoatDong ? "Đang hoạt động" : "Đã khóa"),
        button("Nhật ký", `audit-user:${x.Id}`) +
          (x.Id !== state.user.Id
            ? button("Sửa", `edit-user:${x.Id}`) +
              button(
                x.HoatDong ? "Ngừng sử dụng" : "Kích hoạt",
                `toggle-user:${x.Id}:${x.HoatDong ? 0 : 1}`,
              )
            : ""),
      ]),
    ) +
    `<div class="table-head" style="margin-top:18px"><h2>Nhật ký theo tài khoản / phiên</h2></div><section id="audit-session-panel" class="card section-card"><p class="small-note">Chọn Nhật ký ở một tài khoản để xem các phiên và thao tác.</p></section><div class="table-head" style="margin-top:18px"><h2>Lịch sử đăng nhập</h2></div>${table(
      ["Lúc", "Tài khoản", "Kết quả"],
      logins
        .slice(0, 20)
        .map((x) => [
          dateText(x.ThoiGian),
          esc(x.TenDangNhap),
          pill(x.ThanhCong ? "Thành công" : "Thất bại"),
        ]),
    )}`;
}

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

async function renderAccountCore() {
  $("#content").innerHTML =
    heading(
      "Tài khoản của tôi",
      "Thông tin phiên đăng nhập và bảo vệ tài khoản.",
    ) +
    `<div class="card section-card" style="max-width:540px"><div class="kv"><span>Tên đăng nhập</span><strong>${esc(state.user.TenDangNhap)}</strong></div><div class="kv"><span>Họ tên</span><strong>${esc(state.user.HoTen)}</strong></div><div class="kv"><span>Vai trò</span><strong>${esc(roleName[state.user.MaNhom])}</strong></div><div class="kv"><span>Phạm vi đơn vị</span><strong>${esc(state.user.PhamViDonVi || "Theo vai trò")}</strong></div><div style="display:flex;gap:9px;margin-top:22px">${button("Đổi mật khẩu", "change-password", "primary")}${button("Đăng xuất", "logout")}</div></div>`;
}

async function renderAdmin() {
  await renderAdminCore();
  const [rights, backups] = await Promise.all([
    api("/api/permissions"),
    api("/api/backups"),
  ]);
  state.cache.permissions = rights;
  $("#content .page-actions").insertAdjacentHTML(
    "beforeend",
    button("Sao lưu ngay", "backup-now"),
  );
  $("#content").insertAdjacentHTML(
    "beforeend",
    `<div class="table-head" style="margin-top:22px"><h2>Phân quyền nghiệp vụ</h2></div><section class="card section-card permission-editor"><p class="small-note">Chọn vai trò, đánh dấu các bước được phép thực hiện rồi bấm Lưu phân quyền. Mỗi bước chỉ có thể cấp cho vai trò phụ trách để giữ đúng quy trình hồ sơ.</p><div class="permission-controls"><label for="permission-role">Vai trò</label><select id="permission-role">${["canbo", "chiuy", "tochuc"].map((role) => `<option value="${role}" ${state.cache.permissionRole === role ? "selected" : ""}>${esc(roleName[role])}</option>`).join("")}</select></div><div id="permission-list"></div></section>`,
  );
  renderPermissionList();
  $("#content").insertAdjacentHTML(
    "beforeend",
    `<div class="table-head" style="margin-top:22px"><h2>Sao lưu và phục hồi thử</h2></div>` +
      table(
        ["Mã", "Thời gian", "Tệp mã hóa", "Kết quả", ""],
        backups.map((x) => [
          esc(x.Id),
          dateTimeText(x.ThoiGian),
          esc(x.TepSaoLuu.split(/[\\/]/).pop()),
          pill(x.KetQua),
          `<button class="button small" data-action="restore-test:${x.Id}">Thử phục hồi</button>`,
        ]),
      ),
  );
}
function renderPermissionList() {
  const role = $("#permission-role")?.value;
  const items = (state.cache.permissions || []).filter(
    (item) => item.role === role,
  );
  const target = $("#permission-list");
  if (!target) return;
  target.innerHTML = `<div class="permission-controls">${button("Chọn tất cả", "permission-all")}${button("Bỏ chọn", "permission-none")}<span class="small-note">${items.filter((item) => item.granted).length}/${items.length} quyền hiện được cấp</span></div><div class="permission-list">${items.map((item) => `<label class="permission-option"><input type="checkbox" data-permission-code value="${esc(item.code)}" ${item.granted ? "checked" : ""}><span><strong>${esc(item.code)} · ${esc(item.title)}</strong>${esc(roleName[item.role])}</span></label>`).join("")}</div>${button("Lưu phân quyền", "save-permissions", "primary")}`;
}

async function renderAccount() {
  await renderAccountCore();
  const items = queueItems().filter(
    (item) => item.user === state.user.TenDangNhap,
  );
  $("#content").insertAdjacentHTML(
    "beforeend",
    `<div class="card section-card" style="max-width:680px;margin-top:18px"><h2 style="font-family:Cambria,Georgia,serif;margin:0 0 10px">Hàng đợi khi mất kết nối</h2><p class="small-note">Nội dung được mã hóa trên trình duyệt bằng khóa tạo từ mật khẩu đăng nhập. Hệ thống chỉ tự áp dụng khi kiểm tra lại điều kiện nghiệp vụ thành công.</p><p><strong>${items.length}</strong> thao tác đang chờ hoặc cần xem lại</p><div class="compact-list">${items.map((item) => `<div class="compact-item"><span>${dateTimeText(item.created)} · ${item.status === "conflict" ? "Cần xử lý xung đột" : "Chờ đồng bộ"}<br><small>${esc(item.error || "")}</small></span><button class="button small" data-action="discard-queue:${item.id}">Bỏ</button></div>`).join("")}</div><div style="margin-top:15px">${button("Đồng bộ lại", "sync-queue", "primary")}</div></div>`,
  );
  if (["canbo", "tochuc"].includes(state.user.MaNhom)) {
    const conflicts = await api("/api/offline-conflicts");
    $("#content").insertAdjacentHTML(
      "beforeend",
      `<section class="card section-card" style="max-width:680px;margin-top:18px"><h2>Thao tác xung đột cần xem xét</h2><p class="small-note">Xem lại dữ liệu hiện tại trước khi xác nhận. Thao tác cũ sẽ không tự ghi đè.</p><div class="compact-list">${conflicts.map((x) => `<div class="compact-item"><span>${dateTimeText(x.NgayTao)} · ${esc(x.TenDangNhap)} · ${esc(x.LoaiTacVu)}<br><small>${esc(x.Loi || "")}</small></span>${button("Đã xem xét", `review-conflict:${x.ClientId}`)}</div>`).join("") || `<p class="small-note">Không có xung đột cần xử lý.</p>`}</div></section>`,
    );
  }
}

async function renderPlans() {
  await renderPlansCore();
  const [indicators, rows] = await Promise.all([
    api("/api/source-indicators"),
    api("/api/deviations"),
  ]);
  $("#content").insertAdjacentHTML(
    "beforeend",
    `<div class="table-head" style="margin-top:22px"><h2>Chỉ số nguồn theo đơn vị</h2></div>` +
      table(
        [
          "Năm học",
          "Đơn vị",
          "Học viên",
          "Đạt tiêu chí",
          "Trong nguồn",
          "Chỉ tiêu",
          "Tỷ lệ đạt chỉ tiêu",
        ],
        indicators.map((x) => [
          esc(x.NamHoc),
          esc(x.DonVi),
          esc(x.SoHocVien),
          esc(x.SoDuDieuKien),
          esc(x.SoTrongNguon),
          esc(x.ChiTieuNguon),
          x.ChiSoNguon == null ? "—" : `${Math.round(x.ChiSoNguon * 100)}%`,
        ]),
      ) +
      `<div class="table-head" style="margin-top:22px"><h2>Kế hoạch so với thực tế</h2></div>` +
      table(
        ["Học viên", "Công đoạn", "Mốc kế hoạch", "Thực tế", "Độ lệch", "Mức"],
        rows.map((x) => [
          `<a class="row-link" href="#" data-case="${esc(x.MaHV)}">${esc(x.MaHV)} · ${esc(x.HoTen)}</a>`,
          esc(x.CongDoan),
          dateText(x.MocKeHoach),
          dateText(x.NgayThucTe),
          `${x.DoLech} ngày`,
          pill(
            x.MucDo === 3
              ? "Quá hạn"
              : x.MucDo === 2
                ? "Cần theo dõi"
                : x.TrangThai,
          ),
        ]),
      ),
  );
}

async function renderEvents() {
  const rows = await api("/api/events");
  $("#content").innerHTML =
    heading(
      "Giám sát hệ thống",
      "Sự kiện đăng nhập bất thường, dữ liệu nhập lỗi, truy cập lý lịch hàng loạt và thao tác ngoài giờ.",
    ) +
    table(
      ["Thời gian", "Loại sự kiện", "Mức", "Tài khoản", "Nội dung"],
      rows.map((x) => [
        dateTimeText(x.ThoiGian),
        esc(x.LoaiSuKien),
        pill(x.MucDo === 3 ? "Cao" : x.MucDo === 2 ? "Vừa" : "Thấp"),
        esc(x.TenDangNhap || "Hệ thống"),
        esc(x.NoiDung),
      ]),
    );
}

async function renderReports() {
  await renderReportsCore();
  $("#content .page-actions").insertAdjacentHTML(
    "beforeend",
    `<a class="button secondary" href="/api/exports/admitted.csv">Xuất người mới kết nạp</a><a class="button secondary" href="/api/exports/pseudonymized.csv">Xuất thống kê giả danh</a>`,
  );
  const reports = await api("/api/reports");
  if (reports.length)
    $("#content").insertAdjacentHTML(
      "beforeend",
      `<p class="small-note" style="margin-top:12px">Báo cáo đã lưu: ${reports
        .slice(0, 8)
        .map(
          (x) =>
            `<a class="row-link" target="_blank" rel="noopener" href="/api/reports/${x.Id}/print">In #${x.Id}</a> · <a class="row-link" href="/api/reports/${x.Id}/csv">CSV #${x.Id}</a>`,
        )
        .join(" · ")}</p>`,
    );
}

async function renderSources() {
  const rows = await api("/api/source-lists");
  state.cache.sources = rows;
  $("#content").innerHTML =
    heading(
      "Danh sách nguồn",
      "Cán bộ lập danh sách theo tiêu chí; chi bộ thông qua sau khi kiểm tra.",
      state.user.MaNhom === "canbo"
        ? button("Đề xuất danh sách", "step:1.2", "primary")
        : "",
    ) +
    `<div class="filter-bar">${state.user.MaNhom === "canbo" ? button("Gợi ý học viên đủ điều kiện", "candidates") : ""}</div>` +
    table(
      ["Mã", "Tên đợt", "Đơn vị", "Năm học", "Học viên", "Trạng thái", ""],
      rows.map((x) => [
        esc(x.Id),
        esc(x.TenDot),
        esc(x.DonVi),
        esc(x.NamHoc),
        esc(x.MaHVList || "—"),
        pill(statusName[x.TrangThaiDuyet] || "Chờ xét"),
        `<a class="button small secondary" href="/api/source-lists/${x.Id}/print" target="_blank" rel="noopener">In danh sách</a>` +
          (state.user.MaNhom === "chiuy" && x.TrangThaiDuyet !== 3
            ? `<button class="button small" data-action="approve-source:${x.Id}">Xét duyệt</button>`
            : state.user.MaNhom === "canbo" && x.TrangThaiDuyet !== 3
              ? `<button class="button small" data-action="edit-source:${x.Id}">Điều chỉnh</button><button class="button small" data-action="delete-source:${x.Id}">Xóa</button>`
              : ""),
      ]),
    );
}
