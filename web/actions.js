function parseCsv(
  text,
  required = ["MaHV", "NamHoc", "HocKy", "DiemTB", "XepLoaiHT", "XepLoaiRL"],
) {
  const lines = text
    .replace(/^\uFEFF/, "")
    .split(/\r?\n/)
    .filter((line) => line.trim());
  if (lines.length < 2)
    throw new Error("CSV cần dòng tiêu đề và ít nhất một dòng dữ liệu");
  const delimiter = lines[0].includes(";") ? ";" : ",";
  const parse = (line) => {
    const cells = [];
    let cell = "",
      quoted = false;
    for (let i = 0; i < line.length; i++) {
      const char = line[i];
      if (char === '"') {
        if (quoted && line[i + 1] === '"') {
          cell += '"';
          i++;
        } else quoted = !quoted;
      } else if (char === delimiter && !quoted) {
        cells.push(cell.trim());
        cell = "";
      } else cell += char;
    }
    cells.push(cell.trim());
    return cells;
  };
  const headers = parse(lines[0]);
  if (!required.every((name) => headers.includes(name)))
    throw new Error(`CSV cần cột ${required.join(", ")}`);
  return lines
    .slice(1)
    .map((line) =>
      Object.fromEntries(
        parse(line).map((value, index) => [headers[index], value]),
      ),
    );
}
function modal(title, subtitle, fields, submit, onSubmit) {
  const root = $("#modal-root");
  root.innerHTML = `<div class="modal-backdrop"><div class="modal" role="dialog" aria-modal="true" aria-label="${esc(title)}"><div class="modal-head"><div><h2>${esc(title)}</h2><p>${esc(subtitle)}</p></div><button class="icon-button" type="button" data-close aria-label="Đóng">✕</button></div><form id="modal-form"><div class="modal-body"><div class="form-grid">${fields.map(renderField).join("")}</div><div class="form-error inline" id="modal-error" role="alert"></div></div><div class="modal-foot"><button class="button" type="button" data-close>Hủy</button><button class="button primary" type="submit">${esc(submit)}</button></div></form></div></div>`;
  $("#modal-form").onsubmit = async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const save = form.querySelector("button[type=submit]");
    save.disabled = true;
    $("#modal-error").textContent = "";
    try {
      const values = {};
      for (const [key, val] of new FormData(form).entries())
        if (!(val instanceof File) || val.name) values[key] = val;
      const result = await onSubmit(values);
      root.innerHTML = "";
      notify(result?.message || "Saved", !!result?.warning);
      await renderPage();
    } catch (error) {
      const message = $("#modal-error");
      if (message) message.textContent = error.message;
      else notify(error.message, true);
      save.disabled = false;
    }
  };
  root.querySelector("[name]:not([type=hidden])")?.focus();
}
function localToday() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}
function currentSchoolYear() {
  const now = new Date();
  const firstYear = now.getFullYear() - (now.getMonth() < 8 ? 1 : 0);
  return `${firstYear}-${firstYear + 1}`;
}
function renderField(item) {
  const name = esc(item.name),
    label = esc(item.label),
    required = item.required !== false ? "required" : "",
    val = item.value != null ? esc(item.value) : "";
  let input = "";
  if (item.type === "select")
    input = `<select name="${name}" ${required}><option value="">Chọn…</option>${(
      item.options || []
    )
      .map((x) => {
        const optionValue = typeof x === "object" ? x.value : x;
        const optionLabel = typeof x === "object" ? x.label : x;
        return `<option value="${esc(optionValue)}" ${optionValue === item.value ? "selected" : ""}>${esc(optionLabel)}</option>`;
      })
      .join("")}</select>`;
  else if (["textarea", "json"].includes(item.type))
    input = `<textarea name="${name}" ${required} placeholder="${item.type === "json" ? 'Ví dụ: [{"QuanHe":"Bố","HoTen":"..."}]' : "Nhập nội dung"}">${val}</textarea>`;
  else
    input = `<input name="${name}" type="${item.type || "text"}" ${required} value="${item.type === "file" ? "" : val}" ${item.type === "number" ? "step=any" : ""} ${item.type === "file" ? `accept="${esc(item.accept || ".pdf,.png,.jpg,.jpeg")}"` : ""}>`;
  return `<div class="field ${["textarea", "json", "file"].includes(item.type) ? "full" : ""}"><label>${label}${item.required !== false ? " *" : ""}${input}</label></div>`;
}
function comparePersonNames(first, second) {
  const a = first.trim().split(/\s+/);
  const b = second.trim().split(/\s+/);
  return (
    tableCollator.compare(a.at(-1), b.at(-1)) ||
    tableCollator.compare(a[0], b[0]) ||
    tableCollator.compare(first, second)
  );
}
function tableValue(cell) {
  const value = cell?.textContent.trim() || "";
  const date = value.match(/^(\d{2})\/(\d{2})\/(\d{4})/);
  return date ? `${date[3]}-${date[2]}-${date[1]}${value.slice(10)}` : value;
}
function filterVisibleTable(input) {
  const card = input.closest(".table-card");
  const query = input.value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLocaleLowerCase("vi");
  const rows = card.querySelectorAll("tbody tr[data-table-row]");
  let count = 0;
  rows.forEach((row) => {
    const text = row.textContent
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLocaleLowerCase("vi");
    row.hidden = !text.includes(query);
    if (!row.hidden) count++;
  });
  card.querySelector("[data-table-count]").textContent =
    `${count}/${rows.length} dòng đang hiển thị`;
  card.querySelector("[data-table-empty]")?.remove();
  if (!count) {
    const columns = card.querySelectorAll("thead th").length;
    card
      .querySelector("tbody")
      .insertAdjacentHTML(
        "beforeend",
        `<tr data-table-empty><td colspan="${columns}"><div class="empty">Không có dòng phù hợp.</div></td></tr>`,
      );
  }
}

const tableCollator = new Intl.Collator("vi", {
  numeric: true,
  sensitivity: "base",
});
const send = (path, data, method = "POST") =>
  api(path, { method, body: JSON.stringify(data) });
function form(title, fields, path, method = "POST", extra = {}) {
  modal(title, "", fields, "Lưu", (values) =>
    send(path, { ...extra, ...values }, method),
  );
}
async function openStep(code, extra = {}) {
  const meta = await api("/api/meta");
  const step = meta.steps.find((x) => x.code === code);
  if (!step) throw Error("Vai trò chưa được cấp quyền này");
  const defaults = {
    NamHoc: queryYear(),
    NgayLap: localToday(),
    NgayCap: localToday(),
    DonVi: state.user.PhamViDonVi,
    ...extra,
  };
  form(
    step.title,
    step.fields.map((x) => ({ ...x, value: defaults[x.name] ?? "" })),
    "/api/actions/" + code,
  );
}
async function handleAction(action) {
  const [name, id, arg] = action.split(":");
  if (name === "print") return window.print();
  if (name === "filter") return fillCandidates(id);
  if (name === "audit-user") return openAuditUser(id);
  if (name === "audit-session" || name === "audit-more")
    return openAuditSession(id, arg, action.split(":")[3]);
  if (name === "step") return openStep(id, { MaHV: arg || "" });
  if (name === "results") return showResults(id);
  if (name === "result")
    return openStep(
      "1.1",
      state.cache.results.find((x) => String(x.Id) === id),
    );
  if (name === "logout") {
    await send("/api/logout", {});
    return showLogin();
  }
  if (name === "password")
    return form(
      "Đổi mật khẩu",
      [
        field("old_password", "Mật khẩu hiện tại", "password"),
        field("new_password", "Mật khẩu mới (ít nhất 12 ký tự)", "password"),
      ],
      "/api/change-password",
    );
  if (name === "delete") {
    if (!confirm("Xóa bản ghi này?")) return;
    const extra =
      id === "source-lists"
        ? {
            PhienBan: state.cache.sources.find((x) => String(x.Id) === arg)
              .PhienBan,
          }
        : {};
    await send(`/api/${id}/${arg}`, extra, "DELETE");
    notify("Đã xóa");
    return renderPage();
  }
  if (name === "student") {
    const x = state.cache.students.find((x) => x.MaHV === id) || {};
    return form(
      id === "new" ? "Thêm học viên" : "Sửa học viên",
      [
        ...(id === "new"
          ? [field("MaHV", "Mã học viên (ví dụ 202301134)")]
          : []),
        field("HoTen", "Họ tên", "text", x.HoTen),
        ...(can("quantri") ? [field("DonVi", "Đơn vị", "text", x.DonVi)] : []),
        field("NgaySinh", "Ngày sinh", "date", x.NgaySinh, false),
        field("Lop", "Lớp", "text", x.Lop, false),
        field("KhoaHoc", "Khóa", "text", x.KhoaHoc, false),
        field("Email", "Email", "email", x.Email, false),
      ],
      "/api/students" + (id === "new" ? "" : "/" + id),
      id === "new" ? "POST" : "PATCH",
    );
  }
  if (name === "source") {
    const x = state.cache.sources.find((x) => String(x.Id) === id);
    return form(
      "Sửa danh sách nguồn",
      [
        field(
          "MaHVList",
          "Mã học viên, cách nhau dấu phẩy",
          "textarea",
          x.MaHVList,
        ),
      ],
      "/api/source-lists/" + id,
      "PATCH",
      { PhienBan: x.PhienBan },
    );
  }
  if (name === "propose") {
    const codes = [
      ...document.querySelectorAll("[data-candidate]:checked"),
    ].map((x) => x.value);
    if (!codes.length) throw Error("Chọn ít nhất một học viên đủ điều kiện");
    return openStep("1.2", { MaHVList: codes.join(",") });
  }
  if (name === "approve-source") return openStep("1.3", { DsNguonId: id });
  if (name === "criteria" || name === "plan") {
    const isPlan = name === "plan",
      type = isPlan ? "plans" : "criteria";
    const x = (state.cache[type] || []).find((x) => String(x.Id) === id) || {};
    const fields = [
      field(
        isPlan ? "TenKeHoach" : "TenDot",
        isPlan ? "Tên kế hoạch" : "Tên đợt",
        "text",
        x.TenKeHoach || x.TenDot,
      ),
      field("NamHoc", "Năm học", "text", x.NamHoc || queryYear()),
    ];
    if (isPlan)
      fields.push(
        field("DonVi", "Đơn vị", "text", x.DonVi),
        field("ChiTieuNguon", "Chỉ tiêu nguồn", "number", x.ChiTieuNguon),
      );
    else
      fields.push(
        field(
          "DiemToiThieu",
          "Điểm học tập tối thiểu",
          "number",
          x.DiemToiThieu ?? 7,
        ),
        field(
          "DiemChiHuyToiThieu",
          "Điểm chỉ huy tối thiểu",
          "number",
          x.DiemChiHuyToiThieu ?? 0,
        ),
        field(
          "XepLoaiRLToiThieu",
          "Rèn luyện tối thiểu",
          "select",
          x.XepLoaiRLToiThieu || "Khá",
          true,
          ["Yếu", "Trung bình", "Khá", "Tốt", "Xuất sắc"],
        ),
      );
    return form(
      isPlan ? "Kế hoạch nguồn" : "Tiêu chí xét",
      fields,
      "/api/" + type + (id === "new" ? "" : "/" + id),
      id === "new" ? "POST" : "PATCH",
    );
  }
  if (name === "approve") {
    await send(`/api/${id}/${arg}/approve`, {}, "PATCH");
    return renderPage();
  }
  if (name === "user") {
    const x = state.cache.users.find((x) => String(x.Id) === id) || {};
    return form(
      "Tài khoản",
      [
        ...(id === "new" ? [field("TenDangNhap", "Tên đăng nhập")] : []),
        field("HoTen", "Họ tên", "text", x.HoTen),
        field(
          "MaNhom",
          "Vai trò",
          "select",
          x.MaNhom,
          true,
          Object.entries(roleName).map(([value, label]) => ({ value, label })),
        ),
        field(
          "PhamViDonVi",
          "Đơn vị (cán bộ, chi ủy)",
          "text",
          x.PhamViDonVi,
          false,
        ),
        field("MaHV", "Mã HV (tài khoản học viên)", "text", x.MaHV, false),
        field(
          "MatKhau",
          "Mật khẩu mới (ít nhất 12 ký tự)",
          "password",
          "",
          id === "new",
        ),
      ],
      "/api/users" + (id === "new" ? "" : "/" + id),
      id === "new" ? "POST" : "PATCH",
    );
  }
  if (name === "active") {
    await send(`/api/users/${id}/active`, { active: arg === "1" }, "PATCH");
    return renderPage();
  }
  if (name === "permissions") {
    const codes = [
      ...document.querySelectorAll(`[data-permission="${id}"]:checked`),
    ].map((x) => x.value);
    await send("/api/permissions/" + id, { codes }, "PUT");
    notify("Đã lưu phân quyền");
    return renderPage();
  }
  if (name === "correction") {
    if (id)
      return form(
        "Xử lý yêu cầu",
        [
          field("TrangThai", "Kết quả", "select", "", true, [
            "Chấp thuận",
            "Từ chối",
          ]),
          field("LyDoXuLy", "Lý do xử lý", "textarea"),
        ],
        "/api/corrections/" + id,
        "PATCH",
      );
    return form(
      "Gửi yêu cầu điều chỉnh",
      [
        field("MaHV", "Mã học viên", "text", state.user.MaHV || ""),
        field("BangDuLieu", "Bảng dữ liệu", "select", "HOCVIEN", true, [
          "HOCVIEN",
          "DSNGUON",
        ]),
        field("KhoaBanGhi", "Mã HV hoặc mã danh sách"),
        field("TruongDuLieu", "Trường cần sửa", "select", "", true, [
          "HoTen",
          "Lop",
          "KhoaHoc",
          "NgaySinh",
          "TenDot",
          "YKien",
        ]),
        field("NoiDungDeNghi", "Giá trị mới", "textarea"),
        field("LyDo", "Lý do", "textarea"),
      ],
      "/api/corrections",
    );
  }
  if (name === "import")
    return modal(
      "Nhập CSV",
      id === "students"
        ? "Cột: MaHV,HoTen,NgaySinh,DonVi,Lop,KhoaHoc,Email"
        : "Cột: MaHV,NamHoc,HocKy,DiemTB,XepLoaiHT,XepLoaiRL,DiemChiHuy,KyLuatDen",
      [{ ...field("csv", "Tệp CSV", "file"), accept: ".csv" }],
      "Nhập dữ liệu",
      async (values) => {
        const rows = parseCsv(
          await values.csv.text(),
          id === "students"
            ? ["MaHV", "HoTen"]
            : ["MaHV", "NamHoc", "HocKy", "DiemTB", "XepLoaiHT", "XepLoaiRL"],
        );
        const result = await send("/api/" + id + "/bulk", { rows });
        return {
          message: `Đã lưu ${result.saved} dòng${result.errors.length ? "; lỗi dòng " + result.errors.map((x) => x.row).join(", ") : ""}`,
          warning: !!result.errors.length,
        };
      },
    );
}
document.addEventListener("click", async (event) => {
  const target = event.target;
  if (target.closest("[data-close]")) {
    $("#modal-root").innerHTML = "";
    return;
  }
  const nav = target.closest("[data-page]");
  if (nav) return navigate(nav.dataset.page);
  const sort = target.closest("[data-table-sort]");
  if (sort) {
    const index = Number(sort.dataset.tableSort),
      body = sort.closest("table").tBodies[0];
    sort.dataset.desc = sort.dataset.desc === "1" ? "0" : "1";
    const cmp = sort.textContent.includes("Họ tên")
      ? comparePersonNames
      : tableCollator.compare;
    [...body.rows]
      .sort(
        (a, b) =>
          (sort.dataset.desc === "1" ? 1 : -1) *
          cmp(tableValue(a.cells[index]), tableValue(b.cells[index])),
      )
      .forEach((x) => body.append(x));
    return;
  }
  const action = target.closest("[data-action]");
  if (action)
    try {
      await handleAction(action.dataset.action);
    } catch (e) {
      notify(e.message, true);
    }
});
document.addEventListener("input", (event) => {
  if (event.target.matches("[data-table-search]"))
    filterVisibleTable(event.target);
});
document.addEventListener("submit", async (event) => {
  if (!["year-form", "student-search-form"].includes(event.target.id)) return;
  event.preventDefault();
  const data = Object.fromEntries(new FormData(event.target));
  if (data.year) state.cache.year = data.year;
  if ("search" in data) state.cache.search = data.search;
  await navigate(state.page);
});
$("#login-form").onsubmit = async (event) => {
  event.preventDefault();
  try {
    const data = await send(
      "/api/login",
      Object.fromEntries(new FormData(event.target)),
    );
    event.target.reset();
    showApp(data.user, data.csrf);
  } catch (e) {
    $("#login-error").textContent = e.message;
  }
};
$("#account-button").onclick = () => navigate("account");
$("#menu-toggle").onclick = () => $(".sidebar").classList.toggle("open");
(async () => {
  try {
    const data = await api("/api/me");
    showApp(data.user, data.csrf);
  } catch {
    showLogin();
  }
})();
