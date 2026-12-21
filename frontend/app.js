import { localValue, mountCalendar } from "./calendar.js";
import { api, setToken } from "./api.js";

const screen = document.querySelector("#screen");
const dialog = document.querySelector("#dialog");
const nav = document.querySelector("#nav");
const notice = document.querySelector("#notice");
const money = new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB" });
const date = new Intl.DateTimeFormat("ru-RU", { dateStyle: "medium", timeStyle: "short" });
const statusName = { pending: "Ожидает оплаты", confirmed: "Подтверждена", cancelled: "Отменена" };
const adminTabs = [["admin", "Помещения"], ["admin-branches", "Филиалы"], ["admin-types", "Типы помещений"], ["admin-equipment", "Оборудование"],
  ["admin-bookings", "Все брони"], ["admin-revenue", "Отчёт"]];
let selectedEquipment = [];
const equipmentSummary = items => items.length
  ? items.map(item => `${esc(item.name)} × ${esc(item.quantity)}`).join(", ")
  : "—";
const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
const names = new Map();
const sessionKey = "workspace-booking.access-token";
let user = null;
let screenVersion = 0;
let stopCatalogRefresh = null;
const search = { city: "Москва", starts_at: "", ends_at: "" };

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}
const rub = value => money.format(Number(value));
const when = value => date.format(new Date(value));
const field = (label, name, type = "text", value = "", attributes = "") =>
  `<label>${label}<input type="${type}" name="${name}" value="${esc(value)}" ${attributes}></label>`;
const intervalFields = (values = {}, required = true, step = 1800) =>
  field("Начало", "starts_at", "datetime-local", values.starts_at, `step="${step}" ${required ? "required" : ""}`) +
  field("Конец", "ends_at", "datetime-local", values.ends_at, `step="${step}" ${required ? "required" : ""}`);

function interval(values, optional = false) {
  const { starts_at, ends_at } = values;
  if (optional && !starts_at && !ends_at) return {};
  const start = new Date(starts_at);
  const end = new Date(ends_at);
  if (!Number.isFinite(+start) || !Number.isFinite(+end) || start >= end) {
    throw new Error("Укажи начало и конец. Конец должен быть позже начала.");
  }
  return { starts_at: start.toISOString(), ends_at: end.toISOString() };
}

function flash(message = "", error = false) {
  notice.textContent = message;
  notice.hidden = !message;
  notice.classList.toggle("error", error);
}

function showError(error, target) {
  if (error.status === 401 && user) {
    logout();
    location.hash = "login";
    flash("Срок сеанса истёк. Войди снова.", true);
  } else if (target) {
    target.textContent = error.message;
  } else {
    flash(error.message, true);
  }
}

function logout() {
  sessionStorage.removeItem(sessionKey);
  setToken(null);
  user = null;
  dialog.close();
}

function wireForm(form, fn) {
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(form));
    const controls = Array.from(form.querySelectorAll("input,button,select"))
      .filter(control => !control.disabled);
    const feedback = form.querySelector(".feedback");
    if (feedback) feedback.textContent = "";
    controls.forEach(control => { control.disabled = true; });
    try {
      await fn(values);
    } catch (error) {
      showError(error, feedback);
    } finally {
      controls.forEach(control => { control.disabled = false; });
    }
  });
}

function modal(title, content, submitLabel, fn, followup) {
  dialog.classList.remove("with-calendar");
  dialog.innerHTML = `<form class="stack"><h2 id="modal-title">${title}</h2>${content}
    <div class="feedback" role="alert"></div><div class="actions">
    <button>${submitLabel}</button><button type="button" class="secondary" data-close>Закрыть</button></div></form>`;
  dialog.querySelector("[data-close]").onclick = () => dialog.close();
  wireForm(dialog.querySelector("form"), async values => {
    await fn(values);
    dialog.close();
    if (followup) await followup();
  });
  dialog.showModal();
}

function navigation(page) {
  const link = (id, label) => `<a href="#${id}" ${page === id ? 'aria-current="page"' : ""}>${label}</a>`;
  nav.innerHTML = link("catalog", "Помещения") + (user
    ? link("bookings", "Мои брони") + (user.role === "admin" ? link("admin", "Управление") : "")
      + `<button class="secondary" id="logout" title="${esc(user.full_name)}">Выйти</button>`
    : link("login", "Войти"));
  nav.querySelector("#logout")?.addEventListener("click", () => {
    logout();
    if (location.hash === "#catalog") render();
    else location.hash = "catalog";
  });
}

async function catalog() {
  screen.innerHTML = `<div class="hero"><h1>Найди своё рабочее пространство</h1>
    <p>Выбери переговорную или кабинет и забронируй помещение целиком.</p></div>
    <form class="panel toolbar" id="search"><label>Город
      <select name="city" required><option value="">Загрузка…</option></select></label>
    ${intervalFields(search, false)}<button>Найти</button>
    <details class="equipment-filter"><summary>Фильтр по оборудованию</summary><div id="equipment-filter"></div></details><div class="feedback" role="alert"></div></form>
    <p class="muted">Время показывается в часовом поясе ${esc(zone)}.</p><div id="results"></div>`;
  const form = screen.querySelector("#search");
  const results = screen.querySelector("#results");
  const filter = form.querySelector("#equipment-filter");
  const details = filter.closest("details");
  const cityInput = form.elements.namedItem("city");
  const submit = form.querySelector('button');
  let displayedCities = "";
  let displayedEquipment = "";
  let refreshing = false;

  async function refreshOptions() {
    if (refreshing || !form.isConnected) return;
    refreshing = true;
    try {
      const [cities, inventory] = await Promise.all([
        api("/cities", { cache: "no-store" }),
        api("/equipment", { cache: "no-store" }),
      ]);
      if (!form.isConnected) return;

      const citySignature = JSON.stringify(cities);
      if (citySignature !== displayedCities) {
        const previous = cityInput.value || search.city;
        cityInput.replaceChildren(...cities.map(city => new Option(city, city)));
        if (cities.includes(previous)) cityInput.value = previous;
        if (!cities.length) cityInput.add(new Option("Нет доступных городов", ""));
        displayedCities = citySignature;
      }

      const equipmentSignature = JSON.stringify(inventory);
      if (equipmentSignature !== displayedEquipment) {
        const checked = displayedEquipment ? checkedEquipment() : selectedEquipment;
        const focused = document.activeElement?.closest("#equipment-filter input")?.value;
        selectedEquipment = selectedEquipment.filter(id => inventory.some(item => item.id === id));
        filter.innerHTML = inventory.length ? inventory.map(item =>
          `<label class="check"><input type="checkbox" name="equipment" value="${item.id}"
            ${checked.includes(item.id) ? "checked" : ""}> ${esc(item.name)}</label>`
        ).join("") : '<p class="muted">Справочник оборудования пуст.</p>';
        if (focused) Array.from(filter.querySelectorAll("input")).find(input => input.value === focused)?.focus();
        displayedEquipment = equipmentSignature;
      }
    } finally {
      refreshing = false;
    }
  }

  function checkedEquipment() {
    return Array.from(filter.querySelectorAll("input:checked"), input => Number(input.value));
  }

  function refreshVisibleOptions() {
    if (document.hidden) return;
    refreshOptions().catch(() => {
      // Keep the last working options. Refresh again on the next visit or timer tick.
    });
  }

  submit.disabled = true;
  await refreshOptions();
  if (!form.isConnected) return;
  submit.disabled = false;
  if (selectedEquipment.length) details.open = true;
  details.addEventListener("toggle", () => { if (details.open) refreshVisibleOptions(); });
  window.addEventListener("focus", refreshVisibleOptions);
  document.addEventListener("visibilitychange", refreshVisibleOptions);
  const refreshTimer = setInterval(refreshVisibleOptions, 5000);
  stopCatalogRefresh = () => {
    clearInterval(refreshTimer);
    window.removeEventListener("focus", refreshVisibleOptions);
    document.removeEventListener("visibilitychange", refreshVisibleOptions);
  };

  async function load(values, offset = 0) {
    const wanted = interval(values, true);
    const city = values.city.trim();
    if (!city) throw new Error("Укажи город.");
    Object.assign(search, values, { city });
    const limit = 12;
    const rooms = await api("/rooms", { query: new URLSearchParams([
      ...Object.entries({ city, ...wanted, offset, limit }),
      ...selectedEquipment.map(id => ["equipment_id", id]),
    ]) });
    rooms.forEach(room => names.set(room.id, room.name));
    results.innerHTML = rooms.length ? `<div class="cards">${rooms.map(room => `
      <article class="card room-card"><div class="room-art">${esc(room.room_type)}</div>
      <div class="room-body"><h2>${esc(room.name)}</h2>
      <p class="muted">${esc(room.coworking)} · до ${esc(room.capacity)} чел.</p>
      <p class="money">${rub(room.hourly_rate)} / ч</p>
      ${room.equipment.length ? `<p class="muted">Оснащение · ${equipmentSummary(room.equipment)}</p>` : ""}
      <button data-room="${room.id}">Забронировать</button></div></article>`).join("")}</div>`
      : '<p class="panel">Подходящих помещений нет. Измени город или время.</p>';
    results.querySelectorAll("[data-room]").forEach(button => {
      button.onclick = () => {
        const room = rooms.find(item => item.id === Number(button.dataset.room));
        modal(esc(room.name), intervalFields(values) + '<section class="booking-calendar" aria-label="Доступность на неделю"></section>', user ? "Создать бронь" : "Войти для бронирования", async values => {
          if (!user) return;
          await api("/bookings", { method: "POST", data: { room_id: room.id, ...interval(values) } });
        }, () => {
          if (!user) { location.hash = "login"; return; }
          flash("Бронь создана.");
          location.hash = "bookings";
        });
        if (!user) dialog.querySelectorAll('input[required]').forEach(input => { input.required = false; });
        dialog.classList.add("with-calendar");
        mountCalendar(dialog.querySelector("form"), room.id);
      };
    });
    pager(results, offset, limit, rooms.length, next => load(values, next));
  }
  wireForm(form, values => {
    selectedEquipment = checkedEquipment();
    return load(values);
  });
  if (!cityInput.value) {
    results.innerHTML = '<p class="panel">Каталог пока пуст. Города появятся после добавления филиалов.</p>';
    return;
  }
  try { await load({ ...search, city: cityInput.value }); }
  catch (error) { showError(error, form.querySelector(".feedback")); }
}

function auth(register) {
  screen.innerHTML = `<form class="panel narrow stack"><h1>${register ? "Регистрация" : "Вход"}</h1>
    ${register ? field("Имя", "full_name", "text", "", "required maxlength=200 autocomplete=name") : ""}
    ${field("Email", "email", "email", "", "required maxlength=254 autocomplete=email")}
    ${field("Пароль", "password", "password", "", `required minlength=8 maxlength=128 autocomplete=${register ? "new-password" : "current-password"}`)}
    <div class="feedback" role="alert"></div><button>${register ? "Создать аккаунт" : "Войти"}</button>
    <a href="#${register ? "login" : "register"}">${register ? "Уже есть аккаунт" : "Зарегистрироваться"}</a></form>`;
  wireForm(screen.querySelector("form"), async values => {
    if (register) await api("/auth/register", { method: "POST", data: values });
    const token = await api("/auth/login", { method: "POST", data: { email: values.email, password: values.password } });
    setToken(token.access_token);
    try { user = await api("/users/me"); }
    catch (error) { setToken(null); throw error; }
    sessionStorage.setItem(sessionKey, token.access_token);
    location.hash = "catalog";
  });
}

function pager(root, offset, limit, count, load) {
  if (!offset && count < limit) return;
  const element = document.createElement("div");
  element.className = "actions pager";
  element.innerHTML = `<button class="secondary" ${offset ? "" : "disabled"}>Назад</button>
    <button class="secondary" ${count < limit ? "disabled" : ""}>Дальше</button>`;
  Array.from(element.children).forEach((button, index) => {
    button.onclick = async () => {
      button.disabled = true;
      try { await load(offset + (index ? limit : -limit)); }
      catch (error) { showError(error); }
      finally { button.disabled = false; }
    };
  });
  root.append(element);
}

async function bookings(offset = 0, version = screenVersion) {
  const limit = 20;
  const rows = await api("/bookings", { query: { offset, limit } });
  if (version !== screenVersion) return;
  const reload = () => bookings(offset, version);
  screen.innerHTML = `<h1>Мои брони</h1><p class="muted">Время в часовом поясе ${esc(zone)}.</p>
  ${rows.length ? `<div class="cards">${rows.map(b => {
    const future = Date.parse(b.starts_at) > Date.now();
    const pending = b.status === "pending";
    return `<article class="card stack"><h2>${esc(names.get(b.room_id) || `Комната №${b.room_id}`)}</h2>
    <div><span class="badge">${esc(statusName[b.status])}</span></div>
    <div>${when(b.starts_at)} — ${when(b.ends_at)}</div><strong>${rub(b.total_amount)}</strong>
    <div class="actions" data-booking="${b.id}">
      ${pending && future ? '<button data-action="pay">Оплатить</button><button class="secondary" data-action="move">Перенести</button>' : ""}
      ${future && b.status !== "cancelled" ? '<button class="danger" data-action="cancel">Отменить бронь</button>' : ""}
      ${b.status !== "pending" ? '<button class="secondary" data-action="receipt">Платёж</button>' : ""}
    </div></article>`;
  }).join("")}</div>` : '<p class="panel">У тебя пока нет броней. <a href="#catalog">Открыть каталог</a></p>'}`;
  screen.querySelectorAll("[data-action]").forEach(button => {
    button.onclick = async () => {
      const row = rows.find(item => item.id === Number(button.closest("[data-booking]").dataset.booking));
      const path = "/bookings/" + row.id;
      if (button.dataset.action === "pay") {
        modal("Демонстрационная оплата", `<p>К оплате <strong>${rub(row.total_amount)}</strong></p>
          <label class="check"><input type="checkbox" name="decline"> Сымитировать отказ банка</label>`,
          "Оплатить", values => api(path + "/payments/mock", {
            method: "POST", query: { outcome: values.decline ? "declined" : "approved" },
          }), async () => { flash("Оплата прошла. Бронь подтверждена."); await reload(); });
      } else if (button.dataset.action === "move") {
        modal("Перенос брони", intervalFields({ starts_at: localValue(row.starts_at), ends_at: localValue(row.ends_at) }),
          "Сохранить", values => api(path, { method: "PATCH", data: interval(values) }), reload);
      } else if (button.dataset.action === "cancel") {
        modal("Отменить бронь?", "<p>Время снова станет доступным. Для оплаченной брони будет оформлен демонстрационный возврат.</p>",
          "Отменить бронь", () => api(path + "/cancel", { method: "POST" }), reload);
      } else {
        try {
          const payment = await api(path + "/payment");
          if (version !== screenVersion) return;
          dialog.classList.remove("with-calendar");
          dialog.innerHTML = `<h2 id="modal-title">Платёж №${esc(payment.id)}</h2>
            <p>${rub(payment.amount)} · ${payment.status === "refunded" ? "Возвращён" : "Оплачен"}</p>
            <p>Оплата · ${when(payment.paid_at)}</p>${payment.refunded_at ? `<p>Возврат · ${when(payment.refunded_at)}</p>` : ""}
            <form method="dialog"><button>Закрыть</button></form>`;
          dialog.showModal();
        } catch (error) { showError(error); }
      }
    };
  });
  pager(screen, offset, limit, rows.length, next => bookings(next, version));
}

function table(columns, rows) {
  if (!rows.length) return '<p class="panel">Нет записей.</p>';
  return `<div class="panel table-wrap"><table><thead><tr>${columns.map(c => `<th scope="col">${c}</th>`).join("")}</tr></thead>
  <tbody>${rows.map(row => `<tr>${row.map(c => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}

async function admin(page, offset = 0, version = screenVersion) {
  const limit = 20;
  screen.innerHTML = `<h1>Управление</h1><div class="actions toolbar" aria-label="Разделы управления">
    ${adminTabs.map(([id, label]) => `<a href="#${id}" ${id === page ? 'aria-current="page"' : ""}>${label}</a>`).join("")}</div>
    <div id="admin-content" aria-live="polite"></div>`;
  const content = screen.querySelector("#admin-content");
  if (page === "admin-branches" || page === "admin-types") {
    const isBranch = page === "admin-branches";
    const path = isBranch ? "/admin/coworkings" : "/admin/room-types";
    const items = await api(path);
    if (version !== screenVersion) return;
    const columns = isBranch ? ["Название", "Город", "Адрес", "Часовой пояс"] : ["Название", "Описание"];
    const rows = items.map(item => isBranch
      ? [item.name, item.city, item.address, item.timezone].map(esc)
      : [item.name, item.description || "—"].map(esc));
    const label = isBranch ? "Добавить филиал" : "Добавить тип";
    content.innerHTML = `<div class="section-head"><h2>${isBranch ? "Филиалы" : "Типы помещений"}</h2>
      <button id="new-reference">${label}</button></div>` + table(columns, rows);
    content.querySelector("#new-reference").onclick = () => {
      const fields = field("Название", "name", "text", "", "required maxlength=200") + (isBranch
        ? field("Город", "city", "text", "", "required maxlength=200")
          + field("Адрес", "address", "text", "", "required maxlength=300")
          + field("Часовой пояс IANA", "timezone", "text", zone, "required maxlength=100")
        : field("Описание", "description", "text", "", "maxlength=1000"));
      modal(label, fields, "Создать", values => api(path, { method: "POST", data: values }),
        () => admin(page, 0, version));
    };
    return;
  }
  if (page === "admin-equipment") {
    const items = await api("/equipment");
    if (version !== screenVersion) return;
    const reloadEquipment = () => admin(page, 0, version);
    const equipmentField = name => field("Название", "name", "text", name, "required maxlength=200");
    content.innerHTML = '<div class="section-head"><h2>Оборудование</h2><button id="new-equipment">Добавить вид</button></div>'
      + table(["Вид", "Действия"], items.map(item => [esc(item.name), `<div class="actions">
        <button class="secondary" data-rename="${item.id}">Переименовать</button>
        <button class="danger" data-delete="${item.id}">Удалить</button></div>`]));
    content.querySelector("#new-equipment").onclick = () => modal("Добавить вид оборудования", equipmentField(""),
      "Создать", values => api("/admin/equipment", { method: "POST", data: values }), reloadEquipment);
    for (const item of items) {
      const path = "/admin/equipment/" + item.id;
      content.querySelector(`[data-rename="${item.id}"]`).onclick = () => modal("Переименовать оборудование",
        equipmentField(item.name), "Сохранить", values => api(path, { method: "PATCH", data: values }), reloadEquipment);
      content.querySelector(`[data-delete="${item.id}"]`).onclick = () => modal("Удалить вид оборудования?",
        `<p>${esc(item.name)}</p>`, "Удалить", () => api(path, { method: "DELETE" }), reloadEquipment);
    }
    return;
  }
  if (page === "admin-revenue") {
    content.innerHTML = `<form class="panel toolbar">${intervalFields({}, true, 60)}<button>Показать отчёт</button></form>
      <p class="muted">Начало периода включается, конец исключается. Часовой пояс ${esc(zone)}.</p><div id="report"></div>`;
    wireForm(content.querySelector("form"), async values => {
      const rows = await api("/admin/reports/revenue", { query: interval(values) });
      content.querySelector("#report").innerHTML = table(["Филиал", "Оплат", "Поступления", "Возвраты", "Итог"],
        rows.map(r => [esc(r.coworking_name), esc(r.payment_count), rub(r.receipts), rub(r.refunds), rub(r.net)]));
    });
    return;
  }
  const reload = next => admin(page, next ?? offset, version);
  if (page === "admin-bookings") {
    const rows = await api("/admin/bookings", { query: { limit, offset } });
    if (version !== screenVersion) return;
    content.innerHTML = table(["№", "Клиент", "Комната и филиал", "Интервал", "Статус", "Стоимость"],
      rows.map(b => [esc(b.id), esc(b.full_name), esc(b.room_name + " · " + b.coworking),
        `${when(b.starts_at)} — ${when(b.ends_at)}`, esc(statusName[b.status]), rub(b.total_amount)]));
    pager(content, offset, limit, rows.length, reload);
    return;
  }
  const rooms = await api("/admin/rooms", { query: { limit, offset } });
  if (version !== screenVersion) return;
  content.innerHTML = '<div class="section-head"><h2>Помещения</h2><button id="new-room">Добавить помещение</button></div>'
    + table(["Комната", "Филиал", "Мест", "Тариф", "Статус", "Оснащение", "Действия"], rooms.map(r => [
      esc(r.name), esc(r.coworking), esc(r.capacity), rub(r.hourly_rate), r.is_active ? "Активна" : "Архив", equipmentSummary(r.equipment),
      `<div class="actions" data-id="${r.id}"><button class="secondary" data-admin="edit">Изменить</button>
      <button class="secondary" data-admin="equipment">Оснащение</button>
      <button class="secondary" data-admin="archive">${r.is_active ? "Архивировать" : "Восстановить"}</button>
      <button class="danger" data-admin="delete">Удалить</button></div>`,
    ]));
  const fields = (r = {}) => field("Название", "name", "text", r.name, "required maxlength=200")
    + field("Вместимость", "capacity", "number", r.capacity, "required min=1")
    + field("Цена за час, ₽", "hourly_rate", "number", r.hourly_rate, "required min=0.01 step=0.01");
  const choices = (label, name, items) => `<label>${label}<select name="${name}" required>
    <option value="">Выбери из списка</option>${items.map(item => `<option value="${item.id}">${esc(
      item.address ? item.name + " · " + item.city + ", " + item.address : item.name
    )}</option>`).join("")}</select></label>`;
  content.querySelector("#new-room").onclick = async () => {
    try {
      const [branches, types] = await Promise.all([api("/admin/coworkings"), api("/admin/room-types")]);
      if (version !== screenVersion) return;
      modal("Новое помещение", fields() + choices("Филиал", "coworking_id", branches)
        + choices("Тип", "room_type_id", types), "Создать",
      values => api("/admin/rooms", { method: "POST", data: values }), () => reload());
    } catch (error) { showError(error); }
  };
  content.querySelectorAll("[data-admin]").forEach(button => {
    button.onclick = async () => {
      const room = rooms.find(r => r.id === Number(button.closest("[data-id]").dataset.id));
      const path = "/admin/rooms/" + room.id;
      if (button.dataset.admin === "edit") {
        modal("Изменить помещение", fields(room), "Сохранить",
          values => api(path, { method: "PATCH", data: values }), () => reload());
      } else if (button.dataset.admin === "equipment") {
        try {
          const [choices, equipped] = await Promise.all([api("/equipment"), api(path + "/equipment")]);
          if (version !== screenVersion) return;
          const fields = choices.map(item => field(esc(item.name), `quantity-${item.id}`, "number",
            equipped.find(entry => entry.equipment_id === item.id)?.quantity ?? 0,
            "required min=0 step=1 max=2147483647")).join("");
          if (!fields) {
            flash("Сначала добавь виды в разделе «Оборудование».");
            return;
          }
          modal(`Оснащение · ${esc(room.name)}`, '<p class="muted">Укажи количество. Ноль убирает вид из комнаты.</p>' + fields,
            "Сохранить", values => api(path + "/equipment", { method: "PUT", data: {
              items: choices.map(item => ({
                equipment_id: item.id,
                quantity: Number(values[`quantity-${item.id}`]),
              })).filter(item => item.quantity > 0),
            } }), () => reload());
        } catch (error) { showError(error); }
      } else if (button.dataset.admin === "archive") {
        modal(room.is_active ? "Архивировать помещение?" : "Восстановить помещение?",
          `<p>${esc(room.name)}</p>`, "Подтвердить",
          () => api(path, { method: "PATCH", data: { is_active: !room.is_active } }), () => reload());
      } else {
        modal("Удалить помещение?", `<p>${esc(room.name)}</p>`, "Удалить",
          () => api(path, { method: "DELETE" }), () => reload(rooms.length === 1 && offset ? offset - limit : offset));
      }
    };
  });
  pager(content, offset, limit, rooms.length, reload);
}

async function render() {
  const version = ++screenVersion;
  stopCatalogRefresh?.();
  stopCatalogRefresh = null;
  dialog.close();
  const page = location.hash.slice(1) || "catalog";
  const adminPage = adminTabs.some(([id]) => id === page);
  if ((page === "bookings" || adminPage) && !user) { location.hash = "login"; return; }
  if (adminPage && user.role !== "admin") { location.hash = "catalog"; return; }
  navigation(adminPage ? "admin" : page);
  screen.innerHTML = '<p class="muted" role="status">Загрузка…</p>';
  try {
    if (page === "bookings") await bookings(0, version);
    else if (adminPage) await admin(page, 0, version);
    else if (page === "login" || page === "register") auth(page === "register");
    else await catalog();
  } catch (error) {
    if (version !== screenVersion) return;
    screen.innerHTML = '<button class="secondary" id="retry">Повторить загрузку</button>';
    screen.querySelector("#retry").onclick = () => { flash(); render(); };
    showError(error);
  }
}

async function start() {
  const saved = sessionStorage.getItem(sessionKey);
  if (saved) {
    setToken(saved);
    try {
      user = await api("/users/me");
    } catch (error) {
      if (error.status === 401) {
        logout();
        flash("Срок сеанса истёк. Войди снова.", true);
      } else {
        setToken(null);
        flash("Не удалось проверить сеанс. Попробуй ещё раз.", true);
        screen.innerHTML = '<button class="secondary" id="retry-session">Повторить</button>';
        screen.querySelector("#retry-session").onclick = () => { flash(); start(); };
        return;
      }
    }
  }
  // Restore the active session before rendering protected routes.
  addEventListener("hashchange", render);
  await render();
}

start();
