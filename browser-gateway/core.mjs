// Pure routing and envelope checks. No access to chat content.
const ID = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;
export function chatRoute(value) {
  const u = new URL(value);
  if (u.origin !== "https://chatgpt.com" || u.username || u.password)
    throw Error("Нужен адрес chatgpt.com");
  const m = u.pathname.match(/^(?:\/g\/(g-p-[A-Za-z0-9_-]+))?\/c\/([A-Za-z0-9_-]{8,128})\/?$/);
  if (!m) throw Error("Откройте существующий чат, не главную страницу");
  return {url: u.origin + u.pathname.replace(/\/$/, ""), project: m[1] || null};
}
export function register(routes, alias, url, confirmed) {
  if (!ID.test(alias) || !confirmed) throw Error("Подтвердите проект и чат");
  const r = chatRoute(url);
  if (routes[alias] || Object.values(routes).some(x => x.url === r.url))
    throw Error("Маршрут уже зарегистрирован; смена сессии пока не поддерживается");
  return {...routes, [alias]: {...r, generation: 1}};
}
export function validate(c) {
  const keys = ["command_id","issue_number","kind","pr_number","project_id","session_generation","task_id"];
  if (!c || typeof c !== "object" || Object.keys(c).sort().join() !== keys.join() ||
      c.kind !== "ack_smoke" || c.project_id !== "autoLoop" ||
      c.task_id !== "AL-502" || c.command_id !== "SMOKE-WEB-003" ||
      c.session_generation !== 1 || c.issue_number !== 5 || c.pr_number !== 6)
    throw Error("Неизвестный формат или команда");
  return c;
}
export function message(c) {
  validate(c);
  return "AUTOLOOP " + c.command_id + ": команда получена через расширение. Прочитай Issue #5 репозитория Dannymor94/autoLoop, проверь CI PR #6 и запиши ACK для SMOKE-WEB-003 в Issue #5. Не выполняй merge.";
}
export function authorize(c, routes, currentUrl, receipts) {
  validate(c);
  const route = routes[c.project_id];
  if (!route || route.generation !== c.session_generation ||
      chatRoute(currentUrl).url !== route.url)
    throw Error("Неверный чат или поколение сессии");
  if (Object.hasOwn(receipts, c.command_id))
    throw Error("Команда уже зарезервирована; повтор запрещён");
  return message(c);
}
