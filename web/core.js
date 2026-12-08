const state = {
  user: null,
  csrf: null,
  page: "dashboard",
  selectedCase: null,
  meta: null,
  cache: {},
  offlineKey: null,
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
};
const statusName = { 0: "Chờ xét", 2: "Cần điều chỉnh", 3: "Đã thông qua" };
const navItems = [
  ["dashboard", "Tổng quan", "▦", ["canbo", "chiuy", "tochuc", "hocvien"]],
  ["cases", "Hồ sơ học viên", "▤", ["canbo", "chiuy", "tochuc", "hocvien"]],
  [
    "students",
    "Danh mục học viên",
    "♙",
    ["canbo", "chiuy", "tochuc", "quantri"],
  ],
  ["members", "Danh mục đảng viên", "♧", ["chiuy", "tochuc", "quantri"]],
  ["sources", "Danh sách nguồn", "◇", ["canbo", "chiuy", "tochuc"]],
  ["workflow", "Nghiệp vụ hồ sơ", "☷", ["canbo", "chiuy", "tochuc"]],
  ["plans", "Kế hoạch & tiêu chí", "◫", ["canbo", "chiuy", "tochuc"]],
  ["alerts", "Cảnh báo thời hạn", "◉", ["chiuy", "tochuc"]],
  ["collections", "Thu thập bổ sung", "✦", ["chiuy", "tochuc"]],
  ["events", "Giám sát hệ thống", "◌", ["tochuc", "quantri"]],
  ["reports", "Báo cáo thống kê", "▥", ["tochuc"]],
  [
    "corrections",
    "Yêu cầu điều chỉnh",
    "✎",
    ["canbo", "chiuy", "tochuc", "hocvien"],
  ],
  ["admin", "Quản trị hệ thống", "⚙", ["quantri"]],
  [
    "account",
    "Tài khoản của tôi",
    "●",
    ["canbo", "chiuy", "tochuc", "hocvien", "quantri"],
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
      typeof data === "object" ? data.detail || "Có lỗi xảy ra" : data,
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
const OFFLINE_ACTIONS = new Set([
  "1.2",
  "1.4",
  "1.5",
  "1.6",
  "2.1",
  "2.3",
  "2.5",
  "2.8",
  "3.1",
  "3.2",
  "3.3",
]);
const QUEUE_KEY = "httt_offline_queue_v1";
const utf8 = new TextEncoder();
const bytesToBase64 = (bytes) => {
  let result = "";
  for (let offset = 0; offset < bytes.length; offset += 8192)
    result += String.fromCharCode(...bytes.slice(offset, offset + 8192));
  return btoa(result);
};
const base64ToBytes = (text) =>
  Uint8Array.from(atob(text), (char) => char.charCodeAt(0));
function queueItems() {
  try {
    return JSON.parse(localStorage.getItem(QUEUE_KEY) || "[]");
  } catch {
    return [];
  }
}
function saveQueue(items) {
  localStorage.setItem(QUEUE_KEY, JSON.stringify(items));
}
async function deriveOfflineKey(username, password) {
  const key = `httt_offline_salt_${username}`;
  let salt = localStorage.getItem(key);
  if (!salt) {
    salt = bytesToBase64(crypto.getRandomValues(new Uint8Array(16)));
    localStorage.setItem(key, salt);
  }
  const base = await crypto.subtle.importKey(
    "raw",
    utf8.encode(password),
    "PBKDF2",
    false,
    ["deriveKey"],
  );
  return crypto.subtle.deriveKey(
    {
      name: "PBKDF2",
      salt: base64ToBytes(salt),
      iterations: 250000,
      hash: "SHA-256",
    },
    base,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"],
  );
}
async function queueAction(code, data) {
  if (!state.offlineKey)
    throw new Error(
      "Hãy đăng nhập lại khi có mạng để bảo vệ hàng đợi ngoại tuyến",
    );
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ciphertext = new Uint8Array(
    await crypto.subtle.encrypt(
      { name: "AES-GCM", iv },
      state.offlineKey,
      utf8.encode(JSON.stringify({ code, data })),
    ),
  );
  const items = queueItems();
  items.push({
    id: crypto.randomUUID(),
    user: state.user.TenDangNhap,
    iv: bytesToBase64(iv),
    ciphertext: bytesToBase64(ciphertext),
    status: "queued",
    created: new Date().toISOString(),
  });
  saveQueue(items);
}
async function syncOffline() {
  if (!state.user || !state.offlineKey || !navigator.onLine) return;
  const items = queueItems();
  let synced = 0,
    conflicts = 0;
  for (const item of items.filter(
    (x) => x.user === state.user.TenDangNhap && x.status === "queued",
  )) {
    try {
      const bytes = await crypto.subtle.decrypt(
        { name: "AES-GCM", iv: base64ToBytes(item.iv) },
        state.offlineKey,
        base64ToBytes(item.ciphertext),
      );
      const payload = JSON.parse(new TextDecoder().decode(bytes));
      await api("/api/offline-sync", {
        method: "POST",
        body: JSON.stringify({
          id: item.id,
          code: payload.code,
          data: payload.data,
        }),
      });
      item.status = "done";
      synced++;
    } catch (error) {
      if (!state.user || !navigator.onLine || error instanceof TypeError) break;
      item.status = "conflict";
      item.error = error.message;
      conflicts++;
    }
    saveQueue(items);
  }
  if (synced || conflicts) {
    saveQueue(items.filter((x) => x.status !== "done"));
    notify(
      `Đồng bộ ${synced} thao tác; ${conflicts} cần xem lại`,
      conflicts > 0,
    );
    if (state.page === "account") renderPage();
  }
}
async function reencryptQueue(username, oldKey, newKey) {
  const items = queueItems();
  for (const item of items.filter((x) => x.user === username)) {
    const plain = await crypto.subtle.decrypt(
      { name: "AES-GCM", iv: base64ToBytes(item.iv) },
      oldKey,
      base64ToBytes(item.ciphertext),
    );
    const iv = crypto.getRandomValues(new Uint8Array(12));
    item.iv = bytesToBase64(iv);
    item.ciphertext = bytesToBase64(
      new Uint8Array(
        await crypto.subtle.encrypt({ name: "AES-GCM", iv }, newKey, plain),
      ),
    );
  }
  return items;
}
function showLogin() {
  state.user = null;
  state.csrf = null;
  state.offlineKey = null;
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
  navigate(user.MaNhom === "quantri" ? "admin" : "dashboard");
}
function renderNav() {
  const nav = $("#nav");
  nav.innerHTML = navItems
    .filter((item) => item[3].includes(state.user.MaNhom))
    .map(
      ([id, label, icon]) =>
        `<button class="nav-link ${state.page === id ? "active" : ""}" data-page="${id}" type="button"><span class="nav-icon">${icon}</span>${label}</button>`,
    )
    .join("");
}
async function navigate(page, selectedCase = null) {
  state.page = page;
  state.selectedCase = selectedCase;
  renderNav();
  $(".sidebar").classList.remove("open");
  $("#page-crumb").textContent =
    page === "case"
      ? "Chi tiết hồ sơ"
      : navItems.find((item) => item[0] === page)?.[1] || page;
  $("#content").innerHTML = "<div class='empty'>Đang tải dữ liệu…</div>";
  try {
    await renderPage();
  } catch (error) {
    $("#content").innerHTML =
      `<div class="card empty"><div class="empty-icon">!</div>${esc(error.message)}</div>`;
    notify(error.message, true);
  }
}
function heading(title, subtitle, actions = "") {
  return `<div class="page-heading"><div><p class="eyebrow">HỆ THỐNG QUẢN LÝ HỒ SƠ</p><h1>${esc(title)}</h1><p>${esc(subtitle)}</p></div><div class="page-actions">${actions}</div></div>`;
}
function pill(value) {
  let type = "blue";
  if (["Đã thông qua", "Đã chính thức", "Đạt", "Chấp thuận"].includes(value))
    type = "green";
  else if (
    [
      "Chờ xét",
      "Chờ duyệt",
      "Đang xét kết nạp",
      "Trong nguồn",
      "Đang dự bị",
    ].includes(value)
  )
    type = "amber";
  else if (
    [
      "Cần điều chỉnh",
      "Bổ sung",
      "Quá hạn",
      "Từ chối",
      "Không kết nạp",
    ].includes(value)
  )
    type = "red";
  return `<span class="pill ${type}">${esc(value)}</span>`;
}
function table(headers, rows, options = {}) {
  const searchable = options.search !== false && rows.length > 0;
  const sortable = options.sort !== false && rows.length > 0;
  return `<div class="card table-card">${searchable ? `<div class="table-tools"><input class="search-input" data-table-search aria-label="Tìm trong bảng" placeholder="Tìm trong bảng (${rows.length} dòng)"><span class="small-note" data-table-count>${rows.length} dòng đang hiển thị</span></div>` : ""}<div class="table-wrap"><table class="data-table"><thead><tr>${headers.map((label, index) => `<th>${sortable && label ? `<button type="button" class="table-sort" data-table-sort="${index}" aria-label="Sắp xếp theo ${esc(label)}">${esc(label)} <span aria-hidden="true">↕</span></button>` : esc(label)}</th>`).join("")}</tr></thead><tbody>${rows.length ? rows.map((row, index) => `<tr data-table-row="${index}">${row.map((cell) => `<td>${cell}</td>`).join("")}</tr>`).join("") : `<tr data-table-empty><td colspan="${headers.length}"><div class="empty">Chưa có dữ liệu phù hợp.</div></td></tr>`}</tbody></table></div></div>`;
}
function button(label, action, cls = "secondary") {
  return `<button type="button" class="button ${cls}" data-action="${esc(action)}">${esc(label)}</button>`;
}

async function renderPage() {
  switch (state.page) {
    case "dashboard":
      return renderDashboard();
    case "cases":
      return renderCases();
    case "case":
      return renderCase();
    case "students":
      return renderStudents();
    case "members":
      return renderMembers();
    case "sources":
      return renderSources();
    case "workflow":
      return renderWorkflow();
    case "plans":
      return renderPlans();
    case "alerts":
      return renderAlerts();
    case "collections":
      return renderCollectionRequests();
    case "events":
      return renderEvents();
    case "reports":
      return renderReports();
    case "corrections":
      return renderCorrections();
    case "admin":
      return renderAdmin();
    case "account":
      return renderAccount();
  }
}
