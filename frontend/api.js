let token = null;

const messages = {
  booking_overlap: "Это время уже занято. Выбери другой интервал.",
  booking_not_payable: "Эту бронь уже нельзя оплатить.",
  booking_cannot_be_moved: "Перенести можно только будущую неоплаченную бронь.",
  booking_already_started: "Бронь уже началась.",
  booking_not_found: "Бронь недоступна.",
  payment_not_found: "Платёж пока не найден.",
  payment_declined: "Демо-банк отклонил платёж. Сними галочку и попробуй снова.",
  room_not_found: "Комната недоступна.",
  room_unavailable: "Комната больше недоступна.",
  room_has_bookings: "У комнаты есть история. Её можно архивировать.",
  room_type_name_in_use: "Тип помещения с таким названием уже есть.",
  equipment_in_use: "Оборудование назначено комнатам. Сначала убери его из их оснащения.",
  equipment_name_in_use: "Оборудование с таким названием уже есть.",
  equipment_not_found: "Вид оборудования больше недоступен. Обнови список.",
  room_name_in_use: "В этом филиале уже есть комната с таким названием.",
  email_in_use: "Этот email уже зарегистрирован.",
  admin_required: "Нужны права администратора.",
  invalid_branch_timezone: "Укажи часовой пояс, например Europe/Moscow.",
  invalid_report_interval: "Конец периода должен быть позже начала.",
};

export function setToken(value) {
  token = value;
}

export async function api(path, { method = "GET", data, query, cache } = {}) {
  const params = query ? "?" + new URLSearchParams(query) : "";
  const headers = {};
  if (token) headers.Authorization = "Bearer " + token;
  if (data !== undefined) headers["Content-Type"] = "application/json";
  let response;
  try {
    response = await fetch("/api/v1" + path + params, {
      method, headers, cache, body: data === undefined ? undefined : JSON.stringify(data),
    });
  } catch {
    throw new Error("Сервер недоступен. Попробуй ещё раз.");
  }
  if (response.status === 204) return null;
  const body = await response.json().catch(() => ({}));
  if (response.ok) return body;
  const detail = body.detail;
  const message = messages[detail] ?? (
    Array.isArray(detail) ? detail.map(item => item.msg).join(". ") :
    typeof detail === "string" ? detail : "Не удалось выполнить запрос."
  );
  const error = new Error(message);
  error.status = response.status;
  error.code = detail;
  throw error;
}
