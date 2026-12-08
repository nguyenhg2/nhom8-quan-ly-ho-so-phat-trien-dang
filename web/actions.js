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

async function handleExtendedAction(action) {
  const [name, arg, arg2, arg3] = action.split(":");
  if (name === "audit-user") {
    await openAuditUser(arg);
    return true;
  }
  if (name === "audit-session" || name === "audit-more") {
    await openAuditSession(arg, arg2, name === "audit-more" ? arg3 : null);
    return true;
  }
  if (name === "non-admission") {
    const code = state.selectedCase;
    modal(
      "Ghi nhận hồ sơ không kết nạp",
      "Ngày kết thúc là mốc tính 24 tháng lưu trữ trường nhạy cảm. Hãy ghi lý do theo quyết định thực tế.",
      [
        {
          name: "NgayKetThuc",
          label: "Ngày kết thúc",
          type: "date",
          value: localToday(),
        },
        { name: "LyDo", label: "Lý do", type: "textarea" },
      ],
      "Ghi nhận",
      (values) =>
        api(`/api/cases/${encodeURIComponent(code)}/non-admission`, {
          method: "POST",
          body: JSON.stringify(values),
        }),
    );
    return true;
  }
  if (name === "new-member") {
    simpleForm(
      "Thêm đảng viên chính thức",
      [
        { name: "MaDV", label: "Mã đảng viên" },
        { name: "HoTen", label: "Họ tên" },
        ...(state.user.MaNhom === "quantri"
          ? [{ name: "DonVi", label: "Đơn vị quản lý" }]
          : []),
        { name: "NgayChinhThuc", label: "Ngày chính thức", type: "date" },
        {
          name: "NgayBatDauCungHoc",
          label: "Bắt đầu cùng học tập",
          type: "date",
        },
      ],
      "/api/members",
    );
    return true;
  }
  if (name === "bulk-students" || name === "bulk-results") {
    const students = name === "bulk-students";
    modal(
      students ? "Nhập học viên theo lô" : "Nhập kết quả học tập theo lô",
      students
        ? "CSV UTF-8, tối đa 1.000 dòng. Cột bắt buộc: MaHV, HoTen; có thể thêm DonVi, Lop, KhoaHoc, NgaySinh, Email. Chỉ nhập học viên thuộc đơn vị của bạn."
        : "CSV UTF-8, tối đa 1.000 dòng. Cột: MaHV, NamHoc, HocKy, DiemTB, XepLoaiHT, XepLoaiRL; có thể thêm KyLuatDen, HinhThucKyLuat.",
      [
        {
          name: "csv",
          label: "Tệp CSV",
          type: "file",
          accept: ".csv,text/csv",
        },
      ],
      "Nhập dữ liệu",
      async (values) => {
        const rows = parseCsv(
          await values.csv.text(),
          students ? ["MaHV", "HoTen"] : undefined,
        );
        const result = await api(
          students ? "/api/students/bulk" : "/api/results/bulk",
          {
            method: "POST",
            body: JSON.stringify({ rows }),
          },
        );
        return {
          message: `Đã lưu ${result.saved} ${students ? "học viên" : "dòng"}${result.errors.length ? `; lỗi ở dòng ${result.errors.map((x) => x.row).join(", ")}` : ""}`,
          warning: !!result.errors.length,
        };
      },
    );
    return true;
  }
  if (name === "permission-all" || name === "permission-none") {
    document
      .querySelectorAll("#permission-list [data-permission-code]")
      .forEach((box) => {
        box.checked = name === "permission-all";
      });
    return true;
  }
  if (name === "save-permissions") {
    const group = $("#permission-role").value;
    const codes = [
      ...document.querySelectorAll(
        "#permission-list [data-permission-code]:checked",
      ),
    ].map((box) => box.value);
    await api(`/api/permissions/${encodeURIComponent(group)}`, {
      method: "PUT",
      body: JSON.stringify({ codes }),
    });
    state.cache.permissionRole = group;
    state.meta = await api("/api/meta");
    notify("Đã lưu phân quyền cho " + roleName[group]);
    await renderPage();
    return true;
  }
  if (name === "edit-source") {
    const source = (state.cache.sources || []).find(
      (x) => String(x.Id) === arg,
    );
    if (!source) throw new Error("Không tìm thấy danh sách nguồn");
    modal(
      "Điều chỉnh danh sách nguồn",
      `${source.TenDot} · ${source.DonVi}`,
      [
        {
          name: "MaHVList",
          label: "Danh sách mã học viên",
          type: "textarea",
          value: source.MaHVList,
        },
      ],
      "Lưu điều chỉnh",
      async (values) => {
        const data = { MaHVList: values.MaHVList, PhienBan: source.PhienBan };
        try {
          return await api(`/api/source-lists/${source.Id}`, {
            method: "PATCH",
            body: JSON.stringify(data),
          });
        } catch (error) {
          if (!navigator.onLine || error instanceof TypeError) {
            await queueAction("source-update", {
              DsNguonId: source.Id,
              ...data,
            });
            return { queued: true };
          }
          throw error;
        }
      },
    );
    return true;
  }
  if (name === "delete-source") {
    const source = (state.cache.sources || []).find(
      (x) => String(x.Id) === arg,
    );
    if (!source) throw new Error("Không tìm thấy danh sách nguồn");
    if (!confirm("Xóa danh sách nguồn chưa duyệt này?")) return true;
    await api(`/api/source-lists/${source.Id}`, {
      method: "DELETE",
      body: JSON.stringify({ PhienBan: source.PhienBan }),
    });
    notify("Đã xóa danh sách nguồn");
    await renderPage();
    return true;
  }
  if (name === "print-report") {
    window.print();
    return true;
  }
  if (name === "backup-now") {
    await api("/api/backups", { method: "POST" });
    notify("Đã sao lưu và kiểm tra bản mã hóa");
    await renderPage();
    return true;
  }
  if (name === "restore-test") {
    await api(`/api/backups/${arg}/restore-test`, { method: "POST" });
    notify("Đã phục hồi thử và kiểm tra CSDL");
    await renderPage();
    return true;
  }
  if (name === "sync-queue") {
    if (!state.offlineKey)
      throw new Error("Hãy đăng nhập lại để mở khóa hàng đợi");
    await syncOffline();
    return true;
  }
  if (name === "alert-seen") {
    await api(`/api/alerts/${encodeURIComponent(arg)}/seen`, {
      method: "PATCH",
    });
    await renderPage();
    return true;
  }
  if (name === "new-collection") {
    const warning = (state.cache.alerts || []).find(
      (x) => String(x.Id) === arg,
    );
    modal(
      "Lập yêu cầu thu thập bổ sung",
      "Chỉ ghi nhận phiếu dựa trên văn bản đã ký; hệ thống không tự gửi ra ngoài.",
      [
        {
          name: "MaHV",
          label: "Mã học viên",
          value: warning?.MaHV || state.selectedCase || "",
        },
        {
          name: "BangTruong",
          label: "Dữ liệu cần xác minh",
          type: "select",
          options: [
            { value: "KETQUAHTRL.DiemTB", label: "Điểm trung bình" },
            { value: "KETQUAHTRL.XepLoaiHT", label: "Xếp loại học tập" },
            { value: "KETQUAHTRL.XepLoaiRL", label: "Xếp loại rèn luyện" },
            { value: "KETQUAHTRL.DiemChiHuy", label: "Điểm năng lực chỉ huy" },
            { value: "KETQUAHTRL.KyLuatDen", label: "Thời hạn kỷ luật" },
            { value: "CT_PHIEUXACMINH.NoiDung", label: "Nội dung xác minh" },
            { value: "CT_PHIEUXACMINH.KetQua", label: "Kết quả xác minh" },
          ],
        },
        {
          name: "NoiDungDeNghi",
          label: "Thông tin cần thu thập",
          type: "textarea",
        },
        { name: "LyDo", label: "Lý do", type: "textarea" },
        { name: "SoVanBan", label: "Số văn bản đã ký" },
        {
          name: "HanTraLoi",
          label: "Hạn trả lời",
          type: "date",
          value: localToday(),
        },
      ],
      "Lưu yêu cầu",
      (values) => {
        const [BangDuLieu, TruongDuLieu] = values.BangTruong.split(".");
        delete values.BangTruong;
        return api("/api/collection-requests", {
          method: "POST",
          body: JSON.stringify({
            ...values,
            BangDuLieu,
            TruongDuLieu,
            CanhBaoId: warning?.Id,
          }),
        });
      },
    );
    return true;
  }
  if (name === "collection-result") {
    const request = (state.cache.collections || []).find(
      (x) => String(x.Id) === arg,
    );
    if (!request) throw new Error("Không tìm thấy yêu cầu thu thập");
    const results = await api(`/api/collection-requests/${request.Id}/results`);
    if (!results.length)
      throw new Error(
        `Chưa có kết quả cho học viên này; hãy nhập ở bước ${request.BangDuLieu === "KETQUAHTRL" ? "1.1" : "2.1"} trước`,
      );
    modal(
      "Ghi nhận kết quả thu thập",
      `${request.MaHV} · ${request.BangDuLieu}.${request.TruongDuLieu}. Chọn kết quả đã lưu ở bước nghiệp vụ.`,
      [
        {
          name: "KhoaKetQua",
          label: "Bản ghi kết quả",
          type: "select",
          options: results.map((x) => ({
            value: String(x.Id),
            label: x.Label,
          })),
        },
        { name: "LyDoXuLy", label: "Ghi chú đối chiếu", type: "textarea" },
      ],
      "Ghi nhận",
      (values) =>
        api(`/api/collection-requests/${request.Id}/result`, {
          method: "PATCH",
          body: JSON.stringify(values),
        }),
    );
    return true;
  }
  if (name === "review-conflict") {
    modal(
      "Xác nhận đã xem xét xung đột",
      "Thao tác cũ không được áp dụng. Nếu cần, hãy nhập lại trên dữ liệu mới nhất.",
      [{ name: "LyDoXuLy", label: "Lý do xử lý", type: "textarea" }],
      "Ghi nhận",
      (values) =>
        api(`/api/offline-conflicts/${encodeURIComponent(arg)}/review`, {
          method: "POST",
          body: JSON.stringify(values),
        }),
    );
    return true;
  }
  if (name === "discard-queue") {
    if (!confirm("Bỏ thao tác đã lưu trên thiết bị này?")) return true;
    saveQueue(queueItems().filter((item) => item.id !== arg));
    await renderPage();
    return true;
  }
  if (name === "change-password") {
    modal(
      "Đổi mật khẩu",
      "Mật khẩu mới cần ít nhất 12 ký tự.",
      [
        { name: "old_password", label: "Mật khẩu hiện tại", type: "password" },
        { name: "new_password", label: "Mật khẩu mới", type: "password" },
      ],
      "Đổi mật khẩu",
      async (values) => {
        const username = state.user.TenDangNhap;
        const oldKey =
          state.offlineKey ||
          (await deriveOfflineKey(username, values.old_password));
        const newKey = await deriveOfflineKey(username, values.new_password);
        const reencrypted = await reencryptQueue(username, oldKey, newKey);
        await api("/api/change-password", {
          method: "POST",
          body: JSON.stringify(values),
        });
        saveQueue(reencrypted);
        state.offlineKey = newKey;
      },
    );
    return true;
  }
  return false;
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
      notify(
        result?.queued
          ? "Đã mã hóa vào hàng đợi; sẽ đồng bộ khi có mạng"
          : result?.message || "Đã lưu thành công",
        !!result?.warning,
      );
      if (!result?.queued) await renderPage();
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

function planFields(item = {}) {
  return [
    { name: "TenKeHoach", label: "Tên kế hoạch", value: item.TenKeHoach },
    {
      name: "NamHoc",
      label: "Năm học",
      value: item.NamHoc || currentSchoolYear(),
    },
    { name: "DonVi", label: "Đơn vị", value: item.DonVi },
    {
      name: "ChiTieuNguon",
      label: "Chỉ tiêu nguồn",
      type: "number",
      value: item.ChiTieuNguon,
    },
    {
      name: "ChiTieuKetNap",
      label: "Chỉ tiêu kết nạp",
      type: "number",
      value: item.ChiTieuKetNap,
    },
  ];
}

function criteriaFields(item = {}) {
  return [
    { name: "TenDot", label: "Tên đợt", value: item.TenDot },
    {
      name: "NamHoc",
      label: "Năm học",
      value: item.NamHoc || currentSchoolYear(),
    },
    {
      name: "DiemToiThieu",
      label: "Điểm tối thiểu",
      type: "number",
      value: item.DiemToiThieu,
    },
    {
      name: "DiemChiHuyToiThieu",
      label: "Điểm năng lực chỉ huy tối thiểu",
      type: "number",
      value: item.DiemChiHuyToiThieu ?? 0,
    },
    {
      name: "XepLoaiRLToiThieu",
      label: "Rèn luyện tối thiểu",
      type: "select",
      options: ["Yếu", "Trung bình", "Khá", "Tốt", "Xuất sắc"],
      value: item.XepLoaiRLToiThieu,
    },
  ];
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
async function submitOrQueue(code, values) {
  try {
    return await api(`/api/actions/${encodeURIComponent(code)}`, {
      method: "POST",
      body: JSON.stringify(values),
    });
  } catch (error) {
    if (
      OFFLINE_ACTIONS.has(code) &&
      (!navigator.onLine || error instanceof TypeError)
    ) {
      await queueAction(code, values);
      return { queued: true };
    }
    throw error;
  }
}
async function openStep(code, extra = {}) {
  if (!state.meta) state.meta = await api("/api/meta");
  const step = state.meta.steps.find((x) => x.code === code);
  if (!step) {
    notify("Bạn không có quyền mở bước này", true);
    return;
  }
  const fields = step.fields.map((x) => ({
    ...x,
    value:
      extra[x.name] ??
      (x.name === "MaHV" ? state.selectedCase : null) ??
      ([
        "NgayLap",
        "NgayNop",
        "NgayCap",
        "NgayHop",
        "NgayQD",
        "NgayLe",
        "NgayGT",
        "NgayNQ",
        "NgayThamDinh",
        "NgayThamTra",
        "TuNgay",
        "DenNgay",
      ].includes(x.name)
        ? localToday()
        : null) ??
      (x.name === "NamHoc" ? currentSchoolYear() : null) ??
      (x.name === "DonVi" ? state.user.PhamViDonVi : null),
  }));
  modal(
    `${code} · ${step.title}`,
    "Dữ liệu được kiểm tra và lưu vào hồ sơ tương ứng.",
    fields,
    "Ghi nhận",
    async (values) => {
      const file = values.TepDinhKem;
      if (file instanceof File && file.name) {
        const student = values.MaHV;
        if (!student) throw new Error("Cần mã học viên để tải tệp");
        const form = new FormData();
        form.append("ma", student);
        form.append("file", file);
        const uploaded = await api("/api/files", {
          method: "POST",
          body: form,
        });
        values.TepDinhKem = uploaded.name;
      } else delete values.TepDinhKem;
      const result = await submitOrQueue(code, values);
      if (result.late)
        notify("Đã ghi nhận; hồ sơ đã quá thời hạn theo quy định", true);
      return result;
    },
  );
}

function simpleForm(title, fields, path, method = "POST", after) {
  modal(
    title,
    "Vui lòng kiểm tra thông tin trước khi lưu.",
    fields,
    "Lưu",
    async (values) => {
      await api(path, { method, body: JSON.stringify(values) });
      if (after) after();
    },
  );
}
async function handleAction(action) {
  const [name, arg, arg2] = action.split(":");
  if (name === "step") return openStep(arg, arg2 ? { DsNguonId: arg2 } : {});
  if (name === "edit-result") {
    const result = state.cache.case?.results.find((x) => String(x.Id) === arg);
    if (!result) throw new Error("Không tìm thấy kết quả; hãy tải lại hồ sơ");
    return openStep("1.1", { MaHV: state.selectedCase, ...result });
  }
  if (name === "delete-result") {
    if (!confirm("Xóa kết quả học tập chưa dùng trong danh sách nguồn?"))
      return;
    await api(`/api/results/${arg}`, { method: "DELETE" });
    notify("Đã xóa kết quả");
    return renderPage();
  }
  if (name === "goto-workflow") return navigate("workflow");
  if (name === "new-student")
    return simpleForm(
      "Thêm học viên",
      [
        { name: "MaHV", label: "Mã học viên (ví dụ 202301134)" },
        { name: "HoTen", label: "Họ tên" },
        ...(state.user.MaNhom === "quantri"
          ? [{ name: "DonVi", label: "Đơn vị quản lý" }]
          : []),
        { name: "Lop", label: "Lớp", required: false },
        { name: "KhoaHoc", label: "Khóa", required: false },
        { name: "NgaySinh", label: "Ngày sinh", type: "date", required: false },
        { name: "Email", label: "Email", type: "email", required: false },
      ],
      "/api/students",
    );
  if (name === "edit-student" || name === "edit-member") {
    const member = name === "edit-member";
    const record = (state.cache[member ? "members" : "students"] || []).find(
      (item) => item[member ? "MaDV" : "MaHV"] === arg,
    );
    if (!record) throw new Error("Không tìm thấy bản ghi; hãy tải lại trang");
    return simpleForm(
      member ? "Sửa đảng viên" : "Sửa học viên",
      [
        { name: "HoTen", label: "Họ tên", value: record.HoTen },
        ...(state.user.MaNhom === "quantri"
          ? [{ name: "DonVi", label: "Đơn vị quản lý", value: record.DonVi }]
          : []),
        ...(!member
          ? [
              { name: "Lop", label: "Lớp", value: record.Lop, required: false },
              {
                name: "KhoaHoc",
                label: "Khóa",
                value: record.KhoaHoc,
                required: false,
              },
              {
                name: "NgaySinh",
                label: "Ngày sinh",
                type: "date",
                value: record.NgaySinh,
                required: false,
              },
              {
                name: "Email",
                label: "Email",
                type: "email",
                value: record.Email,
                required: false,
              },
            ]
          : [
              {
                name: "NgayChinhThuc",
                label: "Ngày chính thức",
                type: "date",
                value: record.NgayChinhThuc,
              },
              {
                name: "NgayBatDauCungHoc",
                label: "Ngày bắt đầu cùng học tập",
                type: "date",
                value: record.NgayBatDauCungHoc,
              },
            ]),
      ],
      `/api/${member ? "members" : "students"}/${encodeURIComponent(arg)}`,
      "PATCH",
    );
  }
  if (name === "delete-student" || name === "delete-member") {
    if (!confirm("Xóa bản ghi này khỏi danh mục?")) return;
    const member = name === "delete-member";
    await api(
      `/api/${member ? "members" : "students"}/${encodeURIComponent(arg)}`,
      {
        method: "DELETE",
      },
    );
    notify("Đã xóa bản ghi");
    return renderPage();
  }
  if (name === "approve-source") return openStep("1.3", { DsNguonId: arg });
  if (name === "candidates") {
    const year = prompt("Năm học cần rà soát", currentSchoolYear());
    if (!year) return;
    const data = await api(`/api/candidates?year=${encodeURIComponent(year)}`);
    modal(
      "Gợi ý học viên vào nguồn",
      data.criteria
        ? `Tiêu chí: điểm ≥ ${data.criteria.DiemToiThieu}, năng lực chỉ huy ≥ ${data.criteria.DiemChiHuyToiThieu}, rèn luyện ≥ ${data.criteria.XepLoaiRLToiThieu}`
        : "Chưa có tiêu chí đã duyệt",
      [
        {
          name: "DanhSach",
          label: "Học viên đủ điều kiện (sao chép để lập danh sách)",
          type: "textarea",
          value: data.items
            .filter((x) => x.eligible)
            .map((x) => x.MaHV)
            .join(", "),
          required: false,
        },
      ],
      "Đóng",
      async () => {},
    );
    return;
  }
  if (name === "new-plan")
    return simpleForm("Lập kế hoạch", planFields(), "/api/plans");
  if (name === "new-criteria")
    return simpleForm("Thêm tiêu chí", criteriaFields(), "/api/criteria");
  if (name === "edit-plan" || name === "edit-criteria") {
    const plan = name === "edit-plan";
    const item = (state.cache[plan ? "plans" : "criteria"] || []).find(
      (x) => String(x.Id) === arg,
    );
    if (!item) throw new Error("Không tìm thấy bản ghi");
    return simpleForm(
      plan ? "Sửa kế hoạch" : "Sửa tiêu chí",
      plan ? planFields(item) : criteriaFields(item),
      `/api/${plan ? "plans" : "criteria"}/${arg}`,
      "PATCH",
    );
  }
  if (name === "delete-plan" || name === "delete-criteria") {
    if (!confirm("Xóa bản ghi chưa duyệt này?")) return;
    await api(`/api/${name === "delete-plan" ? "plans" : "criteria"}/${arg}`, {
      method: "DELETE",
    });
    notify("Đã xóa bản ghi");
    return renderPage();
  }
  if (name === "approve-plan" || name === "approve-criteria") {
    if (!confirm("Xác nhận duyệt bản ghi này?")) return;
    await api(
      `/api/${name === "approve-plan" ? "plans" : "criteria"}/${arg}/approve`,
      { method: "PATCH" },
    );
    notify("Đã duyệt");
    return renderPage();
  }
  if (name === "milestone")
    return simpleForm(
      "Thêm mốc kế hoạch",
      [
        { name: "MaHV", label: "Mã học viên" },
        {
          name: "CongDoan",
          label: "Công đoạn",
          type: "select",
          options: [
            "Bồi dưỡng",
            "Nộp đơn",
            "Thẩm tra",
            "Xét kết nạp",
            "Quyết định",
            "Công nhận",
          ],
        },
        { name: "MocKeHoach", label: "Ngày kế hoạch", type: "date" },
      ],
      `/api/plans/${arg}/milestones`,
    );
  if (name === "new-correction")
    return simpleForm(
      "Yêu cầu điều chỉnh",
      [
        {
          name: "MaHV",
          label: "Mã học viên",
          value: state.user.MaHV || state.selectedCase || "",
        },
        {
          name: "BangDuLieu",
          label: "Bảng dữ liệu",
          type: "select",
          options: [
            "HOCVIEN",
            "DSNGUON",
            "NQKETNAP",
            "NQDANGUYKN",
            "NQCHINHTHUC",
            "NQDANGUYCT",
          ],
        },
        {
          name: "KhoaBanGhi",
          label: "Mã bản ghi (mã HV; danh sách nguồn dùng ID)",
          value: state.user.MaHV || state.selectedCase || "",
        },
        {
          name: "TruongDuLieu",
          label: "Tên trường cần sửa (ví dụ: Lop, TenDot, SoNQ)",
        },
        {
          name: "NoiDungDeNghi",
          label: "Giá trị mới đề nghị",
          type: "textarea",
        },
        { name: "LyDo", label: "Lý do đề nghị", type: "textarea" },
      ],
      "/api/corrections",
    );
  if (name === "decide-correction")
    return simpleForm(
      "Xử lý yêu cầu",
      [
        {
          name: "TrangThai",
          label: "Kết quả",
          type: "select",
          options: ["Chấp thuận", "Từ chối"],
        },
        { name: "LyDoXuLy", label: "Lý do xử lý", type: "textarea" },
      ],
      `/api/corrections/${arg}`,
      "PATCH",
    );
  if (name === "new-user")
    return simpleForm(
      "Tạo tài khoản",
      [
        { name: "TenDangNhap", label: "Tên đăng nhập" },
        { name: "HoTen", label: "Họ tên" },
        { name: "MatKhau", label: "Mật khẩu ban đầu", type: "password" },
        {
          name: "MaNhom",
          label: "Vai trò",
          type: "select",
          options: Object.entries(roleName).map(([value, label]) => ({
            value,
            label,
          })),
        },
        { name: "PhamViDonVi", label: "Đơn vị", required: false },
        { name: "MaHV", label: "Mã học viên nếu là học viên", required: false },
      ],
      "/api/users",
    );
  if (name === "edit-user") {
    const account = (state.cache.users || []).find(
      (item) => String(item.Id) === arg,
    );
    if (!account)
      throw new Error("Không tìm thấy tài khoản; hãy tải lại trang");
    return simpleForm(
      `Sửa tài khoản ${account.TenDangNhap}`,
      [
        { name: "HoTen", label: "Họ tên", value: account.HoTen },
        {
          name: "MaNhom",
          label: "Vai trò",
          type: "select",
          value: account.MaNhom,
          options: Object.entries(roleName).map(([value, label]) => ({
            value,
            label,
          })),
        },
        {
          name: "PhamViDonVi",
          label: "Đơn vị của cán bộ/chi ủy",
          value: account.PhamViDonVi,
          required: false,
        },
        {
          name: "MaHV",
          label: "Mã học viên nếu là học viên",
          value: account.MaHV,
          required: false,
        },
        {
          name: "MatKhau",
          label: "Mật khẩu mới (để trống nếu giữ nguyên)",
          type: "password",
          required: false,
        },
      ],
      `/api/users/${account.Id}`,
      "PATCH",
    );
  }
  if (name === "toggle-user") {
    await api(`/api/users/${arg}/active`, {
      method: "PATCH",
      body: JSON.stringify({ active: arg2 === "1" }),
    });
    notify("Đã cập nhật tài khoản");
    return renderPage();
  }
  if (name === "logout") {
    await api("/api/logout", { method: "POST" });
    showLogin();
  }
}

const tableCollator = new Intl.Collator("vi", {
  numeric: true,
  sensitivity: "base",
});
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
async function loadDirectory(page) {
  const names = { cases: "case", students: "student", members: "member" };
  const name = names[page];
  const q = $(`#${name}-search`)?.value || "";
  const sort = $(`#${name}-sort`)?.value;
  const direction = $(`#${name}-direction`)?.value;
  const rows = await api(
    `/api/${page}?${new URLSearchParams({ q, sort, direction })}`,
  );
  if (
    state.page !== page ||
    $(`#${name}-search`)?.value !== q ||
    $(`#${name}-sort`)?.value !== sort ||
    $(`#${name}-direction`)?.value !== direction
  )
    return;
  state.cache[page] = rows;
  if (page === "cases") fillCaseTable(rows);
  else if (page === "students") fillStudentTable(rows);
  else fillMemberTable(rows);
}
document.addEventListener("click", async (event) => {
  const sorting = event.target.closest("[data-table-sort]");
  if (sorting) {
    const card = sorting.closest(".table-card");
    const column = Number(sorting.dataset.tableSort);
    const direction =
      sorting.closest("th").getAttribute("aria-sort") === "ascending"
        ? "descending"
        : "ascending";
    card
      .querySelectorAll("thead th")
      .forEach((head) => head.removeAttribute("aria-sort"));
    sorting.closest("th").setAttribute("aria-sort", direction);
    sorting.querySelector("span").textContent =
      direction === "ascending" ? "↑" : "↓";
    const body = card.querySelector("tbody");
    const compare = sorting.textContent.includes("Họ tên")
      ? comparePersonNames
      : tableCollator.compare;
    [...body.querySelectorAll("tr[data-table-row]")]
      .sort(
        (a, b) =>
          (direction === "ascending" ? 1 : -1) *
          compare(tableValue(a.cells[column]), tableValue(b.cells[column])),
      )
      .forEach((row) => body.append(row));
    return;
  }
  const close = event.target.closest("[data-close]");
  if (close) {
    $("#modal-root").innerHTML = "";
    return;
  }
  const page = event.target.closest("[data-page]");
  if (page) {
    event.preventDefault();
    return navigate(page.dataset.page);
  }
  const caseLink = event.target.closest("[data-case]");
  if (caseLink) {
    event.preventDefault();
    return navigate("case", caseLink.dataset.case);
  }
  const action = event.target.closest("[data-action]");
  if (action) {
    event.preventDefault();
    try {
      if (!(await handleExtendedAction(action.dataset.action)))
        await handleAction(action.dataset.action);
    } catch (error) {
      notify(error.message, true);
    }
  }
});
let searchTimer;
document.addEventListener("input", (event) => {
  if (event.target.matches("[data-table-search]"))
    return filterVisibleTable(event.target);
  const page =
    event.target.id === "case-search"
      ? "cases"
      : event.target.id === "student-search"
        ? "students"
        : event.target.id === "member-search"
          ? "members"
          : null;
  if (page) {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(async () => {
      try {
        await loadDirectory(page);
      } catch (error) {
        notify(error.message, true);
      }
    }, 250);
  }
});
document.addEventListener("change", async (event) => {
  if (event.target.id === "permission-role") {
    state.cache.permissionRole = event.target.value;
    renderPermissionList();
    return;
  }
  const page = event.target.id.startsWith("case-")
    ? "cases"
    : event.target.id.startsWith("student-")
      ? "students"
      : event.target.id.startsWith("member-")
        ? "members"
        : null;
  if (page && /-(sort|direction)$/.test(event.target.id)) {
    try {
      await loadDirectory(page);
    } catch (error) {
      notify(error.message, true);
    }
  }
});
$("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  $("#login-error").textContent = "";
  try {
    const values = Object.fromEntries(new FormData(form));
    values.username = values.username.trim();
    const data = await api("/api/login", {
      method: "POST",
      body: JSON.stringify(values),
    });
    try {
      state.offlineKey = await deriveOfflineKey(
        values.username,
        values.password,
      );
    } catch {
      state.offlineKey = null;
    }
    form.reset();
    showApp(data.user, data.csrf);
    state.meta = await api("/api/meta");
    if (data.user.PhaiDoiMatKhau)
      notify("Đây là mật khẩu ban đầu. Vui lòng đổi trong Tài khoản của tôi.");
    syncOffline();
  } catch (error) {
    $("#login-error").textContent = error.message;
  }
});
$("#menu-toggle").addEventListener("click", () =>
  $(".sidebar").classList.toggle("open"),
);
$("#account-button").addEventListener("click", () => navigate("account"));
(async () => {
  try {
    const data = await api("/api/me");
    showApp(data.user, data.csrf);
    state.meta = await api("/api/meta");
  } catch {
    showLogin();
  }
})();
window.addEventListener("online", syncOffline);
