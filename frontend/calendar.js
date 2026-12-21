import { api } from "./api.js";

const refreshInterval = 5000;
const halfHour = 30 * 60 * 1000;
const dayLabel = new Intl.DateTimeFormat("ru-RU", { weekday: "short", day: "numeric", month: "short" });
const dateLabel = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short", year: "numeric" });
const timeLabel = new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" });

export function localValue(value) {
  const time = new Date(value);
  return new Date(+time - time.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function addDays(date, count) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() + count);
}

function monday(date) {
  return addDays(date, -((date.getDay() + 6) % 7));
}

export function mountCalendar(form, roomId) {
  const dialog = form.closest("dialog");
  const start = form.elements.namedItem("starts_at");
  const end = form.elements.namedItem("ends_at");
  const root = form.querySelector(".booking-calendar");
  root.innerHTML = `
    <div class="calendar-heading">
      <button type="button" class="secondary" data-week="-7" aria-label="Предыдущая неделя">‹</button>
      <strong data-week-label></strong>
      <button type="button" class="secondary" data-week="7" aria-label="Следующая неделя">›</button>
    </div>
    <p class="calendar-legend"><span>Свободно</span><span class="busy">Занято</span><span class="selected">Выбрано</span></p>
    <p class="muted">Первый слот задаёт начало, второй расширяет интервал. Время твоего устройства.</p>
    <p data-message role="status" aria-live="polite"></p>
    <div class="calendar-scroll"><div class="calendar-days"></div></div>`;

  const label = root.querySelector("[data-week-label]");
  const message = root.querySelector("[data-message]");
  const days = root.querySelector(".calendar-days");
  const viewport = root.querySelector(".calendar-scroll");
  let week = monday(new Date(start.value || end.value || Date.now()));
  let anchor = null;
  let busy = [];
  let generation = 0;
  let loading = false;
  let slots = [];
  let activeSlot = null;

  function paint() {
    const left = +new Date(start.value);
    const right = +new Date(end.value);
    for (const slot of slots) {
      const selected = slot.time < right && slot.time + halfHour > left;
      slot.button.classList.toggle("selected", selected);
      slot.button.setAttribute("aria-pressed", String(selected));
    }
  }

  function focusSlot(slot, moveFocus = true) {
    if (!slot) return;
    if (activeSlot) activeSlot.button.tabIndex = -1;
    activeSlot = slot;
    slot.button.tabIndex = 0;
    if (moveFocus) slot.button.focus();
  }

  function updateSlot(slot) {
    const { button, time } = slot;
    const occupied = busy.some(item => item.start < time + halfHour && item.end > time);
    const past = time <= Date.now();
    const state = occupied ? "Занято" : past ? "Прошедшее время" : "Свободно";
    slot.unavailable = occupied || past;
    button.classList.toggle("busy", occupied);
    button.classList.toggle("past", past && !occupied);
    button.setAttribute("aria-label", `${dayLabel.format(time)}, ${button.textContent}, ${state}`);
    button.setAttribute("aria-disabled", String(slot.unavailable));
  }

  function choose(slot) {
    if (slot.unavailable) return;
    const left = anchor === null ? slot.time : Math.min(anchor, slot.time);
    const right = (anchor === null ? slot.time : Math.max(anchor, slot.time)) + halfHour;
    if (busy.some(item => item.start < right && item.end > left)) {
      message.textContent = "Между выбранными слотами есть занятое время.";
      return;
    }
    start.value = localValue(left);
    end.value = localValue(right);
    anchor = anchor === null ? slot.time : null;
    message.textContent = anchor === null ? "Интервал выбран." : "Выбери ещё один слот, чтобы расширить интервал.";
    paint();
  }

  async function load({ background = false } = {}) {
    if (background && (loading || !dialog.open || document.hidden)) return;
    const request = ++generation;
    loading = true;
    const next = addDays(week, 7);
    if (!background) {
      label.textContent = `${dateLabel.format(week)} — ${dateLabel.format(addDays(week, 6))}`;
      message.textContent = "Загружаем занятость…";
      days.replaceChildren();
      slots = [];
      activeSlot = null;
    }
    try {
      const rows = await api(`/rooms/${roomId}/availability`, {
        query: { starts_at: week.toISOString(), ends_at: next.toISOString() },
        cache: "no-store",
      });
      if (request !== generation || !root.isConnected || !dialog.open) return;
      busy = rows.map(row => ({ start: Date.parse(row.starts_at), end: Date.parse(row.ends_at) }));
      if (background && slots.length) {
        slots.forEach(updateSlot);
        return;
      }
      for (let day = 0; day < 7; day++) {
        const date = addDays(week, day);
        const column = document.createElement("section");
        const heading = document.createElement("h3");
        heading.textContent = dayLabel.format(date);
        column.append(heading);
        for (let time = +date, row = 0; time < +addDays(week, day + 1); time += halfHour, row++) {
          const button = document.createElement("button");
          const slot = { time, row, day, button, unavailable: false };
          button.type = "button";
          button.className = "calendar-slot";
          button.tabIndex = -1;
          button.textContent = timeLabel.format(time);
          updateSlot(slot);
          button.onclick = () => { focusSlot(slot, false); choose(slot); };
          button.onkeydown = event => {
            const delta = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
            if (!delta) return;
            event.preventDefault();
            focusSlot(slots.find(other => other.day === day + delta[0] && other.row === row + delta[1]));
          };
          slots.push(slot);
          column.append(button);
        }
        days.append(column);
      }
      paint();
      const initial = slots.find(slot => slot.button.getAttribute("aria-pressed") === "true")
        ?? slots.find(slot => !slot.unavailable) ?? slots[0];
      focusSlot(initial, false);
      if (initial) viewport.scrollTop = Math.max(0, initial.button.offsetTop - viewport.offsetTop - 65);
      message.textContent = "";
    } catch (error) {
      if (request !== generation || !root.isConnected || !dialog.open || (background && slots.length)) return;
      message.textContent = error.message + " ";
      const retry = document.createElement("button");
      retry.type = "button";
      retry.className = "secondary";
      retry.textContent = "Повторить";
      retry.onclick = () => load();
      message.append(retry);
    } finally {
      if (request === generation) loading = false;
    }
  }

  for (const button of root.querySelectorAll("[data-week]")) {
    button.onclick = () => { week = addDays(week, Number(button.dataset.week)); load(); };
  }
  for (const input of [start, end]) {
    input.addEventListener("change", () => {
      anchor = null;
      const entered = new Date(start.value || end.value);
      if (Number.isFinite(+entered)) {
        const target = monday(entered);
        if (+target !== +week) { week = target; load(); return; }
      }
      paint();
    });
  }
  const refresh = () => load({ background: true });
  const timer = setInterval(refresh, refreshInterval);
  window.addEventListener("focus", refresh);
  document.addEventListener("visibilitychange", refresh);
  dialog.addEventListener("close", () => {
    generation++;
    clearInterval(timer);
    window.removeEventListener("focus", refresh);
    document.removeEventListener("visibilitychange", refresh);
  }, { once: true });
  load();
}
