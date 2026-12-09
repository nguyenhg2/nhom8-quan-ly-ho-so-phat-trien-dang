function parseCsv(
  text,
  required = ["MaHV", "NamHoc", "HocKy", "DiemTB", "XepLoaiRL"],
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
    if (quoted) throw Error("CSV có dấu ngoặc kép chưa đóng");
    cells.push(cell.trim());
    return cells;
  };
  const headers = parse(lines[0]);
  if (headers.some((x) => !x) || new Set(headers).size !== headers.length)
    throw Error("CSV có tên cột trống hoặc trùng");
  if (!required.every((name) => headers.includes(name)))
    throw new Error(`CSV cần cột ${required.join(", ")}`);
  return lines.slice(1).map((line, index) => {
    const cells = parse(line);
    if (cells.length !== headers.length)
      throw Error(`Dòng dữ liệu ${index + 1} có số cột không khớp tiêu đề`);
    return Object.fromEntries(headers.map((name, i) => [name, cells[i]]));
  });
}
function openDialog(title, content, { wide = false, onClose } = {}) {
  const opener = document.activeElement;
  const dialog = document.createElement("dialog");
  dialog.className = "modal" + (wide ? " modal-wide" : "");
  dialog.setAttribute("aria-label", title);
  dialog.innerHTML = `<div class="modal-head"><h2>${esc(title)}</h2><button class="icon-button" type="button" data-close aria-label="Đóng hộp thoại">✕</button></div>${content}`;
  $("#modal-root").append(dialog);
  dialog.addEventListener(
    "close",
    () => {
      dialog.remove();
      document.body.classList.toggle(
        "has-dialog",
        !!document.querySelector("dialog[open]"),
      );
      onClose?.();
      if (!opener?.isConnected) {
        const replacement = [
          ...document.querySelectorAll("[data-action]"),
        ].find((x) => x.dataset.action === opener?.dataset.action);
        (replacement || $("#content"))?.focus({ preventScroll: true });
      }
    },
    { once: true },
  );
  document.body.classList.add("has-dialog");
  dialog.showModal();
  return dialog;
}
function details(title, body, { back = false, onClose } = {}) {
  return openDialog(
    title,
    `<div class="modal-body">${body}</div><div class="modal-foot"><button class="button" type="button" data-close>${back ? "Quay lại" : "Đóng"}</button></div>`,
    { wide: true, onClose },
  );
}
function modal(title, subtitle, fields, submit, onSubmit) {
  const dialog = openDialog(
    title,
    `<form id="modal-form">${subtitle ? `<p class="form-context">${esc(subtitle)}</p>` : ""}<div class="modal-body"><div class="form-grid">${fields.map(renderField).join("")}</div><div class="form-error inline" id="modal-error" role="alert"></div></div><div class="modal-foot"><button class="button" type="button" data-close>Hủy</button><button class="button primary" type="submit">${esc(submit)}</button></div></form>`,
  );
  dialog.querySelector("form").onsubmit = async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const save = form.querySelector("button[type=submit]");
    save.disabled = true;
    dialog.querySelector("#modal-error").textContent = "";
    try {
      const values = {};
      for (const [key, val] of new FormData(form).entries())
        if (!(val instanceof File) || val.name) values[key] = val;
      for (const item of fields.filter((x) => x.type === "checklist")) {
        values[item.name] = new FormData(form).getAll(item.name).join(",");
        if (item.required !== false && !values[item.name])
          throw Error("Chọn ít nhất một học viên");
      }
      const result = await onSubmit(values);
      await renderPage();
      await refreshDetails();
      dialog.close();
      notify(result?.message || "Đã lưu", !!result?.warning);
      if (result?.errors?.length)
        details(
          "Các dòng CSV chưa được lưu",
          table(
            ["Dòng dữ liệu", "Mã học viên", "Lý do"],
            result.errors.map((x) => [x.row, esc(x.MaHV), esc(x.error)]),
          ),
        );
    } catch (error) {
      const message = dialog.querySelector("#modal-error");
      if (dialog.open && message) message.textContent = error.message;
      else notify(error.message, true);
      save.disabled = false;
    }
  };
  dialog.querySelector("[name]:not([type=hidden])")?.focus();
  return dialog;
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
  if (item.type === "hidden")
    return `<input type="hidden" name="${name}" value="${val}">`;
  if (item.type === "checklist") {
    const checked = String(item.value || "").split(",");
    return `<fieldset class="field full student-picker"><legend>${label}</legend><div class="picker-tools"><input type="search" data-picker-search placeholder="Tìm theo tên hoặc mã" aria-label="Tìm học viên trong danh sách"><span data-picker-count>${checked.filter(Boolean).length} đã chọn</span></div><div class="picker-list">${(
      item.options || []
    )
      .map((x) => {
        const parts = x.label.split(" · ");
        return `<label class="student-option"><input type="checkbox" name="${name}" value="${esc(x.value)}" ${checked.includes(x.value) ? "checked" : ""}><span><strong>${esc(parts[0])}</strong><small>${esc(x.value)}</small></span></label>`;
      })
      .join(
        "",
      )}</div><div class="picker-tools">${button("Chọn các dòng đang hiện", "picker:select")}${button("Bỏ chọn", "picker:clear")}</div></fieldset>`;
  }
  const limits = { ...inputLimits[item.name], ...item };
  if (item.type === "date" && item.name !== "KyLuatDen")
    limits.max = localToday();
  const attributes = ["min", "max", "step", "minlength", "maxlength", "pattern"]
    .filter((key) => limits[key] != null)
    .map((key) => `${key}="${esc(limits[key])}"`)
    .join(" ");
  if (item.type === "select")
    input = `<select name="${name}" ${required}><option value="">Chọn…</option>${(
      item.options || []
    )
      .map((x) => {
        const optionValue = typeof x === "object" ? x.value : x;
        const optionLabel = typeof x === "object" ? x.label : x;
        return `<option value="${esc(optionValue)}" ${String(optionValue) === String(item.value) ? "selected" : ""}>${esc(optionLabel)}</option>`;
      })
      .join("")}</select>`;
  else if (item.type === "textarea")
    input = `<textarea name="${name}" ${required} ${attributes} placeholder="Nhập nội dung">${val}</textarea>`;
  else
    input = `<input name="${name}" type="${item.type || "text"}" ${required} ${attributes} value="${item.type === "file" ? "" : val}" ${item.suggestions ? `list="suggestions-${name}"` : ""} ${item.type === "file" ? `accept="${esc(item.accept || ".csv")}"` : ""}>`;
  if (item.suggestions)
    input += `<datalist id="suggestions-${name}">${item.suggestions.map((value) => `<option value="${esc(value)}"></option>`).join("")}</datalist>`;
  return `<div class="field ${["textarea", "file"].includes(item.type) ? "full" : ""}"><label>${label}${item.required !== false ? " *" : ""}${input}</label></div>`;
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
  const query = searchText(input.value);
  const rows = card.querySelectorAll("tbody tr[data-table-row]");
  let count = 0;
  rows.forEach((row) => {
    row.hidden = !searchText(row.textContent).includes(query);
    if (!row.hidden) count++;
  });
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
  return modal(title, "", fields, "Lưu", (values) =>
    send(path, { ...extra, ...values }, method),
  );
}
function resultYears(studentCode, lastYear) {
  if (!studentCode) return [];
  const first = Number(studentCode.slice(0, 4)),
    last = Number(lastYear.slice(0, 4));
  return Array.from(
    { length: Math.max(0, last - first + 1) },
    (_, i) => `${first + i}-${first + i + 1}`,
  );
}
async function openStep(code, extra = {}) {
  const meta = await api("/api/meta");
  const step = meta.steps.find((x) => x.code === code);
  if (!step) throw Error("Vai trò chưa được cấp quyền này");
  const defaults = {
    NamHoc: queryYear(),
    HocKyXet: String(querySemester()),
    NgayLap: localToday(),
    NgayCap: localToday(),
    DonVi: state.user.PhamViDonVi,
    ...extra,
  };
  const boundCode = extra.MaHV || null;
  const editingResult = code === "1.1" && extra.Id;
  let students = ["1.1", "1.4"].includes(code)
    ? await api(
        "/api/students" +
          (boundCode ? "?q=" + encodeURIComponent(boundCode) : ""),
      )
    : [];
  if (code === "1.4") {
    const [lists, certificates] = await Promise.all([
      api("/api/source-lists"),
      api("/api/certificates"),
    ]);
    const source = new Set(
      lists
        .filter((x) => x.TrangThaiDuyet === 3)
        .flatMap((x) => (x.MaHVList || "").split(",")),
    );
    const completed = new Set(certificates.map((x) => x.MaHV));
    students = students.filter(
      (x) => source.has(x.MaHV) && !completed.has(x.MaHV),
    );
    if (!students.length)
      throw Error("Không có học viên trong nguồn chờ ghi nhận bồi dưỡng");
  }
  const student = boundCode ? students.find((x) => x.MaHV === boundCode) : null;
  if (boundCode && !student)
    throw Error("Không tìm thấy học viên đang thao tác");
  const fields = step.fields.map((x) => {
    const item = { ...x, value: defaults[x.name] ?? "" };
    if (x.name === "MaHV") {
      item.type = boundCode ? "hidden" : "select";
      item.options = students.map((x) => ({
        value: x.MaHV,
        label: `${x.HoTen} · ${x.MaHV}`,
      }));
    }
    if (code === "1.1" && x.name === "NamHoc" && !editingResult) {
      item.type = "select";
      item.options = resultYears(boundCode, meta.completed_period.NamHoc);
      item.value = item.options.includes(item.value)
        ? item.value
        : item.options.at(-1) || "";
    }
    if (editingResult && ["NamHoc", "HocKy"].includes(x.name))
      item.type = "hidden";
    if (code === "1.2" && ["NamHoc", "HocKyXet"].includes(x.name))
      item.type = "hidden";
    if (x.name === "DonVi" || x.name === "DsNguonId") item.type = "hidden";
    if (x.name === "MaHVList")
      Object.assign(item, {
        label: "Học viên",
        type: "checklist",
        options: studentOptions(
          state.cache.assessment.items.filter(
            (x) => x.eligible && !x.TrongNguon,
          ),
        ),
      });
    return item;
  });
  const source =
    code === "1.3"
      ? state.cache.sources.find(
          (x) => String(x.Id) === String(extra.DsNguonId),
        )
      : null;
  const dialog = modal(
    student ? `${step.title} của ${student.HoTen}` : step.title,
    source?.TenDot || "",
    fields,
    "Lưu",
    async (values) => {
      const path =
        code === "1.1"
          ? editingResult
            ? `/api/results/${extra.Id}`
            : `/api/students/${boundCode || values.MaHV}/results`
          : "/api/actions/" + code;
      const result = await send(path, values, editingResult ? "PATCH" : "POST");
      if (code === "1.2") state.cache.sourceTab = "lists";
      if (code === "1.4") state.cache.sourceTab = "training";
      return result;
    },
  );
  if (code === "1.1" && !editingResult) {
    const studentInput = dialog.querySelector("[name=MaHV]");
    const yearInput = dialog.querySelector("[name=NamHoc]");
    const semesterInput = dialog.querySelector("[name=HocKy]");
    const updateSemesters = () => {
      const previous = semesterInput.value;
      const max =
        yearInput.value === meta.completed_period.NamHoc
          ? meta.completed_period.HocKy
          : 2;
      semesterInput.innerHTML =
        '<option value="">Chọn học kỳ…</option>' +
        Array.from(
          { length: max },
          (_, i) => `<option value="${i + 1}">Học kỳ ${i + 1}</option>`,
        ).join("");
      semesterInput.value = Number(previous) <= max ? previous : "";
    };
    const updateYears = () => {
      const previous = yearInput.value,
        years = resultYears(studentInput.value, meta.completed_period.NamHoc);
      yearInput.innerHTML =
        '<option value="">Chọn năm học…</option>' +
        years
          .map((year) => `<option value="${year}">${year}</option>`)
          .join("");
      yearInput.value = years.includes(previous)
        ? previous
        : years.at(-1) || "";
      yearInput.disabled = !years.length;
      dialog.querySelector("button[type=submit]").disabled = !years.length;
      dialog.querySelector("#modal-error").textContent =
        studentInput.value && !years.length
          ? "Học viên chưa có học kỳ đã kết thúc để nhập kết quả."
          : "";
      updateSemesters();
    };
    studentInput.addEventListener("change", updateYears);
    yearInput.addEventListener("change", updateSemesters);
    updateYears();
  }
  if (code === "1.2")
    dialog.querySelector(".modal-body").insertAdjacentHTML(
      "afterbegin",
      detailList([
        ["Kỳ xét", `HK${querySemester()} · ${queryYear()}`],
        ["Đơn vị", state.user.PhamViDonVi],
      ]),
    );
  if (editingResult)
    dialog.querySelector(".modal-body").insertAdjacentHTML(
      "afterbegin",
      detailList([
        ["Năm học", extra.NamHoc],
        ["Học kỳ", extra.HocKy],
      ]),
    );
  if (source) {
    dialog.querySelector(".modal-body").insertAdjacentHTML(
      "afterbegin",
      detailList([
        ["Đơn vị", source.DonVi],
        ["Năm học", source.NamHoc],
        ["Số học viên", source.SoHocVien],
      ]) + sourceMemberTable(source),
    );
    const decision = dialog.querySelector("[name=KetQua]");
    const opinion = dialog.querySelector("[name=YKien]");
    decision.onchange = () => {
      opinion.required = decision.value === "Yêu cầu điều chỉnh";
    };
  }
}
async function handleAction(action) {
  const [name, id, arg] = action.split(":");
  if (name === "inspection-detail") {
    const x = state.cache.inspections.find((x) => String(x.Id) === id);
    return details("Kết quả đối chiếu", detailList([
      ["Đợt xét", x.TenDot], ["Đơn vị", x.DonVi], ["Người kiểm tra", x.NguoiKiemTra],
      ["Ngày ghi", dateTimeText(x.NgayTao)], ["Kết quả", x.KetQua], ["Nội dung", x.NoiDung],
    ]));
  }
  if (name === "inspection") {
    const x = state.cache.sources.find((x) => String(x.Id) === id);
    return form(`Đối chiếu · ${x.TenDot}`, [
      field("DsNguonId", "Mã danh sách", "hidden", id),
      field("KetQua", "Kết quả", "select", "", true, ["Khớp dữ liệu", "Có sai lệch"]),
      field("NoiDung", "Nội dung đối chiếu", "textarea"),
    ], "/api/inspections");
  }
  if (name === "print") return window.print();
  if (name === "page") return changeTablePage(id, arg);
  if (name === "picker") {
    const picker = document.querySelector("dialog:last-child .student-picker");
    picker.querySelectorAll(".student-option").forEach((row) => {
      if (id === "clear" || !row.hidden)
        row.querySelector("input").checked = id === "select";
    });
    return updatePickerCount(picker);
  }
  if (name === "academic-period") {
    const current = state.cache.currentPeriod;
    const next =
      current.HocKy === 1
        ? { NamHoc: current.NamHoc, HocKy: 2 }
        : {
            NamHoc: `${Number(current.NamHoc.slice(0, 4)) + 1}-${Number(current.NamHoc.slice(5)) + 1}`,
            HocKy: 1,
          };
    return modal(
      "Chọn học kỳ hiện tại",
      "",
      [
        field(
          "KyHoc",
          "Học kỳ",
          "select",
          `${current.NamHoc}:${current.HocKy}`,
          true,
          [current, next].map((p) => ({
            value: `${p.NamHoc}:${p.HocKy}`,
            label: `Học kỳ ${p.HocKy} · ${p.NamHoc}`,
          })),
        ),
      ],
      "Áp dụng",
      (values) => {
        const [NamHoc, HocKy] = values.KyHoc.split(":");
        return send("/api/academic-period", { NamHoc, HocKy }, "PUT");
      },
    );
  }
  if (name === "filter") return fillCandidates(id);
  if (name === "source-tab") return selectSourceTab(id);
  if (name === "candidate-detail") return showCandidate(id);
  if (name === "source-detail") return showSource(id);
  if (name === "correction-detail") return showCorrection(id);
  if (name === "active-criteria") {
    const x = state.cache.assessment.criteria;
    return details(
      x.TenDot,
      detailList([
        ["Năm học", x.NamHoc],
        ["Kết quả học tập tối thiểu (thang 4)", x.DiemToiThieu],
        ["Đánh giá 508 tối thiểu (thang 10)", x.DiemChiHuyToiThieu],
        ["Rèn luyện tối thiểu", x.XepLoaiRLToiThieu],
      ]),
    );
  }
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
    let subject = "bản ghi này";
    if (id === "students") {
      const student = state.cache.students.find((x) => x.MaHV === arg);
      if (!student) throw Error("Không tìm thấy học viên đang chọn");
      subject = `học viên ${student.HoTen} (${student.MaHV})`;
    } else if (id === "results") {
      const result = state.cache.results.find((x) => String(x.Id) === arg);
      if (!result) throw Error("Không tìm thấy kết quả đang chọn");
      const student = state.cache.students?.find((x) => x.MaHV === result.MaHV);
      subject = `kết quả học kỳ ${result.HocKy}, năm học ${result.NamHoc} của ${student?.HoTen || result.MaHV}`;
    } else {
      const record = state.cache[id === "source-lists" ? "sources" : id]?.find(
        (x) => String(x.Id) === arg,
      );
      if (record) subject = record.TenDot || record.TenKeHoach || subject;
    }
    if (!confirm(`Xóa ${subject}?`)) return;
    const extra =
      id === "source-lists"
        ? {
            PhienBan: state.cache.sources.find((x) => String(x.Id) === arg)
              .PhienBan,
          }
        : {};
    await send(`/api/${id}/${arg}`, extra, "DELETE");
    notify("Đã xóa");
    await renderPage();
    return refreshDetails();
  }
  if (name === "student") {
    if (!can("canbo")) throw Error("Chỉ cán bộ quản lý được cập nhật học viên");
    const x = state.cache.students.find((x) => x.MaHV === id) || {};
    const catalog = await api("/api/classes");
    const dialog = form(
      id === "new" ? "Thêm học viên" : `Sửa thông tin của ${x.HoTen}`,
      [
        ...(id === "new"
          ? [field("MaHV", "Mã học viên (ví dụ 202301134)")]
          : []),
        field("HoTen", "Họ tên", "text", x.HoTen),
        field("NgaySinh", "Ngày sinh", "date", x.NgaySinh),
        field("KhoaHoc", "Khóa", "select", x.KhoaHoc),
        field("Lop", "Lớp", "select", x.Lop),
        field("Email", "Email", "email", x.Email, false),
      ],
      "/api/students" + (id === "new" ? "" : "/" + id),
      id === "new" ? "POST" : "PATCH",
    );
    const courseInput = dialog.querySelector("[name=KhoaHoc]");
    const classInput = dialog.querySelector("[name=Lop]");
    const unit = state.user.PhamViDonVi;
    const updateClasses = () => {
      const names = classNames(catalog, unit, courseInput.value);
      const previous = classInput.value || x.Lop;
      classInput.innerHTML = filterOptions(
        names,
        names.includes(previous) ? previous : "",
        "Chọn lớp…",
      );
      classInput.disabled = !names.length;
      dialog.querySelector("button[type=submit]").disabled = !names.length;
    };
    const updateCourses = () => {
      const courses = [
        ...new Set(
          catalog.filter((x) => x.DonVi === unit).map((x) => x.KhoaHoc),
        ),
      ];
      const previous = courseInput.value || x.KhoaHoc;
      courseInput.innerHTML = filterOptions(
        courses,
        courses.includes(previous)
          ? previous
          : courses.length === 1
            ? courses[0]
            : "",
        "Chọn khóa…",
      );
      updateClasses();
    };
    courseInput.addEventListener("change", updateClasses);
    updateCourses();
    return dialog;
  }
  if (name === "source") {
    const x = state.cache.sources.find((x) => String(x.Id) === id);
    const data = await api(
      "/api/candidates?" +
        new URLSearchParams({ year: x.NamHoc, semester: x.HocKyXet }),
    );
    return form(
      `Sửa danh sách nguồn · ${x.TenDot}`,
      [
        field(
          "MaHVList",
          "Học viên",
          "checklist",
          x.MaHVList,
          true,
          studentOptions(
            data.items.filter(
              (item) =>
                item.eligible ||
                (x.MaHVList || "").split(",").includes(item.MaHV),
            ),
          ),
        ),
      ],
      "/api/source-lists/" + id,
      "PATCH",
      { PhienBan: x.PhienBan },
    );
  }
  if (name === "propose") {
    const codes = [...state.cache.selectedCandidates];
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
    if (isPlan) {
      const units = await api("/api/units");
      fields.push(
        field("DonVi", "Đơn vị", "select", x.DonVi, true, [
          ...new Set([...units, ...(x.DonVi ? [x.DonVi] : [])]),
        ]),
        field("ChiTieuNguon", "Chỉ tiêu nguồn", "number", x.ChiTieuNguon),
      );
    } else
      fields.push(
        field(
          "DiemToiThieu",
          "Kết quả học tập tối thiểu (thang 4)",
          "number",
          x.DiemToiThieu ?? 2.5,
        ),
        field(
          "DiemChiHuyToiThieu",
          "Đánh giá 508 tối thiểu (thang 10)",
          "number",
          x.DiemChiHuyToiThieu ?? 6.25,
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
      id === "new"
        ? isPlan
          ? "Kế hoạch nguồn"
          : "Tiêu chí xét"
        : `Sửa ${isPlan ? x.TenKeHoach : x.TenDot}`,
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
    const [units, students] = await Promise.all([api("/api/units"), api("/api/students")]);
    const dialog = form(
      id === "new" ? "Tạo tài khoản" : `Sửa tài khoản · ${x.TenDangNhap}`,
      [
        ...(id === "new" ? [field("TenDangNhap", "Tên đăng nhập")] : []),
        field("HoTen", "Họ tên", "text", x.HoTen),
        field(
          "MaNhom",
          "Vai trò",
          "select",
          x.MaNhom || "canbo",
          true,
          Object.entries(roleName).map(([value, label]) => ({ value, label })),
        ),
        field(
          "PhamViDonVi", "Đơn vị quản lý", "select", x.PhamViDonVi, false, units,
        ),
        field("MaHV", "Học viên", "select", x.MaHV, false, studentOptions(students)),
        field("HetHanTaiKhoan", "Ngày hết hạn tài khoản", "date", x.HetHanTaiKhoan, false),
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
    const updateFields = () => {
      const group = dialog.querySelector("[name=MaNhom]").value;
      for (const [name, visible] of [
        ["PhamViDonVi", ["canbo", "chiuy"].includes(group)],
        ["MaHV", group === "hocvien"], ["HetHanTaiKhoan", group === "kiemtra"],
      ]) {
        const input = dialog.querySelector(`[name=${name}]`);
        input.closest(".field").hidden = !visible;
        input.disabled = !visible;
        input.required = visible;
      }
    };
    dialog.querySelector("[name=HetHanTaiKhoan]").min = localToday();
    dialog.querySelector("[name=MaNhom]").onchange = updateFields;
    updateFields();
    return;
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
    return openCorrectionForm();
  }
  if (name === "import") {
    const dialog = modal(
      "Nhập CSV",
      "",
      [{ ...field("csv", "Tệp CSV", "file"), accept: ".csv" }],
      "Nhập dữ liệu",
      async (values) => {
        const rows = parseCsv(
          await values.csv.text(),
          id === "students"
            ? ["MaHV", "HoTen", "NgaySinh", "Lop", "KhoaHoc"]
            : ["MaHV", "NamHoc", "HocKy", "DiemTB", "XepLoaiRL"],
        );
        const result = await send("/api/" + id + "/bulk", { rows });
        return {
          message: `Đã lưu ${result.saved} dòng${result.errors.length ? "; lỗi dòng " + result.errors.map((x) => x.row).join(", ") : ""}`,
          warning: !!result.errors.length,
          errors: result.errors,
        };
      },
    );
    dialog
      .querySelector(".modal-body")
      .insertAdjacentHTML(
        "afterbegin",
        button("Tải mẫu CSV", `csv-template:${id}`),
      );
    return;
  }
  if (name === "csv-template") {
    const meta = await api("/api/meta");
    const sample =
      id === "students"
        ? "MaHV,HoTen,NgaySinh,Lop,KhoaHoc,Email\r\n202301134,Nguyễn Minh Anh,2004-05-20,CNTT3,K59,hv202301134@example.test\r\n"
        : `MaHV,NamHoc,HocKy,DiemTB,XepLoaiRL,DiemChiHuy,KyLuatDen\r\n202301201,${meta.completed_period.NamHoc},${meta.completed_period.HocKy},3.2,Tốt,7.75,\r\n`;
    const url = URL.createObjectURL(
      new Blob(["\ufeff" + sample], { type: "text/csv;charset=utf-8" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = id === "students" ? "mau-hoc-vien.csv" : "mau-ket-qua.csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
document.addEventListener("click", async (event) => {
  const target = event.target;
  if (target.closest("[data-close]")) {
    target.closest("dialog").close();
    return;
  }
  const nav = target.closest("[data-page]");
  if (nav) return navigate(nav.dataset.page);
  const sort = target.closest("[data-table-sort]");
  if (sort) {
    const index = Number(sort.dataset.tableSort);
    const paged = sort.closest("[data-paged]");
    const body = sort.closest("table").tBodies[0];
    const data = paged ? state.cache.tables[paged.dataset.paged] : null;
    const desc = data
      ? data.sortIndex === index && !data.desc
      : sort.dataset.desc === "false";
    const rows = data ? data.rows : [...body.rows];
    const compare = sort.textContent.includes("Họ tên")
      ? comparePersonNames
      : tableCollator.compare;
    const cell = document.createElement("td");
    const value = (row) => {
      if (row.cells) return tableValue(row.cells[index]);
      cell.innerHTML = String(row[index]);
      return tableValue(cell);
    };
    rows.sort((a, b) => (desc ? -1 : 1) * compare(value(a), value(b)));
    if (data) {
      data.sortIndex = index;
      data.desc = desc;
      changeTablePage(paged.dataset.paged, 1);
    } else {
      sort.dataset.desc = String(desc);
      body.append(...rows);
    }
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
const classNames = (catalog, unit, course) =>
  catalog
    .filter((x) => x.DonVi === unit && x.KhoaHoc === course)
    .map((x) => x.Lop);
async function openCorrectionForm() {
  const [students, classes] = await Promise.all([
    api("/api/students"),
    api("/api/classes"),
  ]);
  const dialog = modal(
    "Gửi yêu cầu điều chỉnh",
    "",
    [
      field(
        "MaHV",
        "Học viên",
        can("hocvien") ? "hidden" : "select",
        students[0]?.MaHV || "",
        true,
        studentOptions(students),
      ),
      field("target", "Nội dung cần sửa", "select"),
      field("NoiDungDeNghi", "Giá trị mới"),
      field("LyDo", "Lý do", "textarea"),
    ],
    "Gửi yêu cầu",
    (values) => {
      const [kind, key, column] = values.target.split(":");
      return send("/api/corrections", {
        MaHV: values.MaHV,
        BangDuLieu: kind === "student" ? "HOCVIEN" : "DSNGUON",
        KhoaBanGhi: key,
        TruongDuLieu: column,
        NoiDungDeNghi: values.NoiDungDeNghi,
        LyDo: values.LyDo,
      });
    },
  );
  dialog.classCatalog = classes;
  dialog.querySelector("[name=MaHV]").onchange = () =>
    loadCorrectionTargets(dialog);
  dialog.querySelector("[name=target]").onchange = () =>
    showCorrectionValue(dialog);
  await loadCorrectionTargets(dialog);
}
async function loadCorrectionTargets(dialog) {
  const code = dialog.querySelector("[name=MaHV]").value;
  const select = dialog.querySelector("[name=target]");
  select.innerHTML = '<option value="">Chọn…</option>';
  dialog.correctionTargets = null;
  showCorrectionValue(dialog);
  if (!code) return;
  try {
    const data = await api(
      "/api/correction-targets?student=" + encodeURIComponent(code),
    );
    if (
      !dialog.isConnected ||
      dialog.querySelector("[name=MaHV]").value !== code
    )
      return;
    dialog.correctionTargets = data;
    const options = ["HoTen", "Lop", "KhoaHoc", "NgaySinh"].map((key) => ({
      value: `student:${code}:${key}`,
      label: correctionFieldName(key),
    }));
    for (const source of data.sources)
      for (const key of ["TenDot", "YKien"])
        options.push({
          value: `source:${source.Id}:${key}`,
          label: `${source.TenDot} · ${correctionFieldName(key)}`,
        });
    select.innerHTML =
      '<option value="">Chọn…</option>' +
      options
        .map((x) => `<option value="${esc(x.value)}">${esc(x.label)}</option>`)
        .join("");
    showCorrectionValue(dialog);
  } catch (e) {
    if (dialog.isConnected)
      dialog.querySelector("#modal-error").textContent = e.message;
  }
}
function showCorrectionValue(dialog) {
  const select = dialog.querySelector("[name=target]");
  const [kind, id, key] = select.value.split(":");
  const record =
    kind === "student"
      ? dialog.correctionTargets?.student
      : dialog.correctionTargets?.sources.find((x) => String(x.Id) === id);
  dialog.querySelector(".current-value")?.remove();
  if (record)
    select.insertAdjacentHTML(
      "afterend",
      `<span class="current-value">Hiện tại: ${esc(key === "NgaySinh" ? dateText(record[key]) : record[key] || "Chưa có")}</span>`,
    );
  const previous = dialog.querySelector("[name=NoiDungDeNghi]");
  const holder = document.createElement("div");
  const options =
    key === "Lop" && record
      ? classNames(dialog.classCatalog || [], record.DonVi, record.KhoaHoc)
      : [];
  holder.innerHTML = renderField(
    field(
      "NoiDungDeNghi",
      "Giá trị mới",
      key === "Lop" ? "select" : key === "NgaySinh" ? "date" : "text",
      "",
      true,
      options,
    ),
  );
  previous.closest(".field").replaceWith(holder.firstElementChild);
  const input = dialog.querySelector("[name=NoiDungDeNghi]");
  input.maxLength =
    { TenDot: 100, HoTen: 100, Lop: 40, KhoaHoc: 3 }[key] || 500;
  input.pattern = key === "KhoaHoc" ? "K[0-9]{2}" : "";
  if (key === "NgaySinh") {
    input.min = "1900-01-01";
    input.max = localToday();
  }
}
document.addEventListener("input", (event) => {
  if (event.target.matches("[data-picker-search]")) {
    const picker = event.target.closest(".student-picker"),
      query = searchText(event.target.value);
    picker
      .querySelectorAll(".student-option")
      .forEach(
        (row) => (row.hidden = !searchText(row.textContent).includes(query)),
      );
  }
  if (event.target.matches("[data-table-search]"))
    filterVisibleTable(event.target);
});
document.addEventListener("change", (event) => {
  if (event.target.closest(".student-picker"))
    updatePickerCount(event.target.closest(".student-picker"));
  if (event.target.matches("[data-candidate]")) {
    const selected = state.cache.selectedCandidates;
    if (event.target.checked) selected.add(event.target.value);
    else selected.delete(event.target.value);
    $("[data-action=propose]").textContent = selected.size
      ? `Lập danh sách (${selected.size})`
      : "Lập danh sách đã chọn";
  }
});
document.addEventListener("keydown", (event) => {
  if (
    event.target.matches("[role=tab]") &&
    ["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)
  ) {
    const tabs = [...document.querySelectorAll("[role=tab]")];
    const index = tabs.indexOf(event.target);
    const next =
      event.key === "Home"
        ? 0
        : event.key === "End"
          ? tabs.length - 1
          : (index + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) %
            tabs.length;
    event.preventDefault();
    tabs[next].click();
    tabs[next].focus();
  }
});
document.addEventListener("submit", async (event) => {
  if (
    !["year-form", "student-search-form", "candidate-search-form"].includes(
      event.target.id,
    )
  )
    return;
  event.preventDefault();
  const data = Object.fromEntries(new FormData(event.target));
  if (event.target.id === "candidate-search-form") {
    Object.assign(state.cache, data);
    return fillCandidates();
  }
  if (data.year) {
    state.cache.year = data.year;
    state.cache.semester = Number(data.semester);
  }
  if ("search" in data) Object.assign(state.cache, data);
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

function searchText(value) {
  return String(value)
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replaceAll("đ", "d")
    .replaceAll("Đ", "D")
    .toLocaleLowerCase("vi");
}
function updatePickerCount(picker) {
  picker.querySelector("[data-picker-count]").textContent =
    `${picker.querySelectorAll("input[type=checkbox]:checked").length} đã chọn`;
}
