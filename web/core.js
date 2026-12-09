const state = {
  user: null,
  csrf: null,
  page: "account",
  cache: {},
};
const $ = (selector) => document.querySelector(selector);
const esc = (value) =>
  String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
const dateText = (value) =>
  value
    ? new Intl.DateTimeFormat("vi-VN", {
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
      }).format(new Date(value.slice(0, 10) + "T00:00:00"))
    : "—";
const ageText = (birth) => {
  if (!birth) return "—";
  const [year, month, day] = birth.slice(0, 10).split("-").map(Number);
  const today = new Date();
  return (
    today.getFullYear() -
    year -
    (today.getMonth() + 1 < month ||
    (today.getMonth() + 1 === month && today.getDate() < day)
      ? 1
      : 0)
  );
};
const dateTimeText = (value) =>
  value
    ? new Intl.DateTimeFormat("vi-VN", {
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        timeZone: "Asia/Ho_Chi_Minh",
      }).format(new Date(value.endsWith("Z") ? value : value + "Z"))
    : "—";
const roleName = {
  canbo: "Cán bộ quản lý",
  chiuy: "Chi ủy",
  tochuc: "Cán bộ tổ chức",
  hocvien: "Học viên",
  quantri: "Quản trị",
  kiemtra: "Cán bộ kiểm tra",
};
const statusName = { 0: "Chờ xét", 2: "Cần điều chỉnh", 3: "Đã thông qua" };
const navItems = [
  [
    "account",
    "Tài khoản",
    "●",
    ["canbo", "chiuy", "tochuc", "hocvien", "quantri", "kiemtra"],
  ],
  [
    "students",
    "Danh mục học viên",
    "♙",
    ["canbo", "chiuy", "tochuc", "hocvien", "quantri", "kiemtra"],
  ],
  ["sources", "Nguồn phát triển Đảng", "◇", ["canbo", "chiuy", "tochuc"]],
  ["reports", "Báo cáo thống kê", "▥", ["canbo", "chiuy", "tochuc"]],
  ["inspections", "Kiểm tra, đối chiếu", "▣", ["kiemtra", "tochuc"]],
  ["audit", "Nhật ký", "▤", ["quantri", "kiemtra"]],
  [
    "privacy",
    "Yêu cầu điều chỉnh",
    "✦",
    ["canbo", "chiuy", "tochuc", "hocvien"],
  ],
];

async function api(path, options = {}) {
  const method = options.method || "GET";
  const headers = { ...(options.headers || {}) };
  if (method !== "GET" && state.csrf) headers["X-CSRF-Token"] = state.csrf;
  if (options.body && !(options.body instanceof FormData))
    headers["Content-Type"] = "application/json";
  const response = await fetch(path, {
    ...options,
    headers,
    credentials: "same-origin",
  });
  let data;
  const type = response.headers.get("content-type") || "";
  if (type.includes("application/json")) data = await response.json();
  else data = await response.text();
  if (!response.ok) {
    if (response.status === 401 && path !== "/api/login") showLogin();
    throw new Error(
      typeof data === "object"
        ? typeof data.detail === "string"
          ? data.detail
          : "Dữ liệu không hợp lệ; hãy kiểm tra các trường bắt buộc và kiểu dữ liệu"
        : data,
    );
  }
  return data;
}
function notify(message, error = false) {
  const box = $("#toast");
  box.textContent = message;
  box.classList.toggle("error", error);
  box.classList.remove("hidden");
  clearTimeout(notify.timer);
  notify.timer = setTimeout(() => box.classList.add("hidden"), 4200);
}
function showLogin() {
  document.querySelectorAll("dialog[open]").forEach((dialog) => dialog.close());
  state.user = null;
  state.csrf = null;
  state.cache = {};
  $("#app-view").classList.add("hidden");
  $("#login-view").classList.remove("hidden");
  $("#login-form input[name=username]").focus();
}
function showApp(user, csrf) {
  state.user = user;
  state.csrf = csrf;
  $("#login-view").classList.add("hidden");
  $("#app-view").classList.remove("hidden");
  $("#user-name").textContent = user.HoTen;
  $("#user-role").textContent = roleName[user.MaNhom];
  $("#avatar").textContent = user.HoTen.split(" ")
    .slice(-2)
    .map((x) => x[0])
    .join("")
    .toUpperCase();
  $("#today").textContent = new Intl.DateTimeFormat("vi-VN", {
    weekday: "long",
    day: "2-digit",
    month: "long",
    year: "numeric",
  }).format(new Date());
  renderNav();
  navigate("account");
}
const pageLabel = (id) => id === "students" && state.user.MaNhom === "hocvien"
  ? "Thông tin của tôi" : navItems.find((item) => item[0] === id)?.[1] || id;
function renderNav() {
  const nav = $("#nav");
  nav.innerHTML = navItems
    .filter((item) => item[3].includes(state.user.MaNhom))
    .map(
      ([id, , icon]) =>
        `<button class="nav-link ${state.page === id ? "active" : ""}" data-page="${id}" type="button"><span class="nav-icon">${icon}</span>${pageLabel(id)}</button>`,
    )
    .join("");
}
async function navigate(page) {
  state.page = page;
  renderNav();
  $(".sidebar").classList.remove("open");
  $("#page-crumb").textContent = pageLabel(page);
  $("#content").innerHTML = "<div class='empty'>Đang tải dữ liệu…</div>";
  try {
    await renderPage();
  } catch (error) {
    $("#content").innerHTML =
      `<div class="card empty"><div class="empty-icon">!</div>${esc(error.message)}</div>`;
    notify(error.message, true);
  }
}
function heading(title, actions = "") {
  return `<div class="page-heading"><h1>${esc(title)}</h1><div class="page-actions">${actions}</div></div>`;
}
function pill(value) {
  const type =
    value === statusName[3]
      ? "green"
      : value === statusName[2]
        ? "red"
        : "blue";
  return `<span class="pill ${type}">${esc(value)}</span>`;
}

function table(headers, rows, options = {}) {
  const searchable = options.search !== false && rows.length > 0;
  const sortable = options.sort !== false && rows.length > 0;
  return `<div class="card table-card">${searchable ? `<div class="table-tools"><input class="search-input" data-table-search aria-label="Tìm trong bảng" placeholder="Tìm kiếm…"></div>` : ""}<div class="table-wrap"><table class="data-table"><thead><tr>${headers.map((label, index) => `<th>${sortable && label ? `<button type="button" class="table-sort" data-table-sort="${index}" aria-label="Sắp xếp theo ${esc(label)}">${esc(label)} <span aria-hidden="true">↕</span></button>` : esc(label)}</th>`).join("")}</tr></thead><tbody>${rows.length ? rows.map((row, index) => `<tr data-table-row="${index}">${row.map((cell) => `<td>${cell}</td>`).join("")}</tr>`).join("") : `<tr data-table-empty><td colspan="${headers.length}"><div class="empty">Chưa có dữ liệu.</div></td></tr>`}</tbody></table></div></div>`;
}
function button(label, action, cls = "secondary") {
  return `<button type="button" class="button ${cls}" data-action="${esc(action)}">${esc(label)}</button>`;
}

async function renderPage() {
  const meta = await api("/api/meta");
  state.cache.steps = meta.steps;
  state.cache.currentPeriod = meta.current_period;
  await (
    {
      account: renderAccount,
      students: renderStudents,
      sources: renderSources,
      reports: renderReports,
      audit: renderAudit,
      privacy: renderPrivacy,
      inspections: renderInspections,
    }[state.page] || renderAccount
  )();
}
