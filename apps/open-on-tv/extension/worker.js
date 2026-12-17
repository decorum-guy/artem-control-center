const title = "Открыть на ТВ";
const menu = "open-link-on-tv";
const messages = {
  pending: "Отправляю ссылку…",
  "app-open": "Ссылка отправлена. Браузер ТВ открыт",
  sent: "Ссылка отправлена. Проверьте экран ТВ",
  invalid: "Нужна ссылка HTTP или HTTPS без логина и пароля, до 2048 символов",
  offline: "Телевизор или его пульт недоступен",
  unavailable: "Нет связи с панелью. Проверьте подключение Mac к домашней сети и SSH",
  unauthorized: "Панель не разрешила управление телевизором",
  busy: "Пульт занят. Дождитесь окончания команды",
  unconfirmed: "Ответ не получен. Перед повтором проверьте экран ТВ",
  missing: "Не удалось запустить помощник «Открыть на ТВ» на Mac"
};

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: menu, title, contexts: ["link"], targetUrlPatterns: ["http://*/*", "https://*/*"]
  });
});

function feedback(tabId, status) {
  const ok = status === "app-open" || status === "sent";
  const waiting = status === "pending";
  // A tab can disappear while the TV is responding.
  return Promise.allSettled([
    chrome.action.setBadgeBackgroundColor({ tabId, color: waiting ? "#3451AC" : ok ? "#08764D" : "#B52828" }),
    chrome.action.setBadgeText({ tabId, text: waiting ? "…" : ok ? "✓" : "!" }),
    chrome.action.setTitle({ tabId, title: title + " — " + messages[status] })
  ]);
}

let sending = false;
async function send(tabId, url) {
  if (!Number.isInteger(tabId) || tabId < 0 || sending) return;
  let parsed;
  try {
    parsed = new URL(url);
  } catch {
    return feedback(tabId, "invalid");
  }
  if (!["http:", "https:"].includes(parsed.protocol) || parsed.username || parsed.password || url.length > 2048) {
    return feedback(tabId, "invalid");
  }
  sending = true;
  try {
    await feedback(tabId, "pending");
    const result = await chrome.runtime.sendNativeMessage("com.artem.open_on_tv", { url });
    await feedback(tabId, Object.hasOwn(messages, result?.status) ? result.status : "unconfirmed");
  } catch {
    await feedback(tabId, "missing");
  } finally {
    sending = false;
  }
}

chrome.action.onClicked.addListener(tab => send(tab.id, tab.url));
chrome.contextMenus.onClicked.addListener((info, tab) => {
  if (info.menuItemId === menu) return send(tab?.id, info.linkUrl);
});
