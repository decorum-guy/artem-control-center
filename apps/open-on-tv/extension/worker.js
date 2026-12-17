const title = "Открыть на ТВ";
const menu = "open-link-on-tv";
const messages = {
  pending: "Отправляю ссылку…",
  "app-open": "Ссылка передана браузеру ТВ. Если видна старая адресная строка, закройте её кнопкой «Назад»",
  sent: "Ссылка отправлена. Проверьте экран ТВ",
  invalid: "Нужна ссылка HTTP или HTTPS без логина и пароля, до 2048 символов",
  offline: "Телевизор или его пульт недоступен",
  unavailable: "Нет связи с панелью. Проверьте подключение Mac к домашней сети и SSH",
  unauthorized: "Панель не разрешила управление телевизором",
  busy: "Пульт занят. Дождитесь окончания команды",
  unconfirmed: "Передача ссылки не подтверждена. Перед повтором проверьте экран ТВ",
  missing: "Не удалось запустить помощник «Открыть на ТВ» на Mac"
};

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: menu, title, contexts: ["link"], targetUrlPatterns: ["http://*/*", "https://*/*"]
  });
});

function feedback(tabId, status) {
  const dispatched = status === "app-open" || status === "sent";
  const waiting = status === "pending";
  // A tab can disappear while the TV is responding.
  return Promise.allSettled([
    chrome.action.setBadgeBackgroundColor({ tabId, color: waiting ? "#3451AC" : dispatched ? "#236495" : "#B52828" }),
    chrome.action.setBadgeText({ tabId, text: waiting ? "…" : dispatched ? "↗" : "!" }),
    chrome.action.setTitle({ tabId, title: title + " — " + messages[status] })
  ]);
}

let sendingTab = null;
async function send(tabId, url) {
  if (!Number.isInteger(tabId) || tabId < 0) return;
  if (sendingTab !== null) {
    if (sendingTab !== tabId) return feedback(tabId, "busy");
    return;
  }
  let parsed;
  try {
    parsed = new URL(url);
  } catch {
    return feedback(tabId, "invalid");
  }
  if (!["http:", "https:"].includes(parsed.protocol) || parsed.username || parsed.password || url.length > 2048) {
    return feedback(tabId, "invalid");
  }
  sendingTab = tabId;
  try {
    await feedback(tabId, "pending");
    const result = await chrome.runtime.sendNativeMessage("com.artem.open_on_tv", { url });
    await feedback(tabId, Object.hasOwn(messages, result?.status) && result.status !== "pending"
      ? result.status : "unconfirmed");
  } catch {
    await feedback(tabId, "missing");
  } finally {
    sendingTab = null;
  }
}

chrome.action.onClicked.addListener(tab => send(tab.id, tab.url));
chrome.contextMenus.onClicked.addListener((info, tab) => {
  if (info.menuItemId === menu) return send(tab?.id, info.linkUrl);
});
