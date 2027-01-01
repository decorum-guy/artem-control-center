const title = "Открыть на ТВ";
const menu = "open-link-on-tv";
const voiceHint = chrome.runtime.getManifest().action.default_title.slice(title.length);
const voiceGroups = [
  ["Продолжить", ["Смотрим дальше", "Выключи паузу на телевизоре"]],
  ["Поставить на паузу", [
    "Стоп-кадр", "Пауза на телевизоре", "Пауза на телеке", "Кинопауза", "Пауза ТВ",
    "Телек на паузу", "Замри, телек", "Прервемся", "Останови просмотр", "Включи паузу на телевизоре"
  ]]
];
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
  // Read-only help belongs to the toolbar, never to the page or a link.
  const parentId = "alice-playback";
  chrome.contextMenus.create({id: parentId, title: "Команды Алисы", contexts: ["action"]});
  for (const [index, [label, phrases]] of voiceGroups.entries()) {
    const item = {parentId, contexts: ["action"], enabled: false};
    if (index) chrome.contextMenus.create({...item, id: "alice-divider", type: "separator"});
    chrome.contextMenus.create({...item, id: "alice-group-" + index, title: label});
    phrases.forEach((phrase, i) => chrome.contextMenus.create({
      ...item, id: "alice-" + index + "-" + i, title: "«Алиса, " + phrase[0].toLowerCase() + phrase.slice(1) + "»"
    }));
  }
});

function feedback(tabId, status) {
  const dispatched = status === "app-open" || status === "sent";
  const waiting = status === "pending";
  // A tab can disappear while the TV is responding.
  return Promise.allSettled([
    chrome.action.setBadgeBackgroundColor({ tabId, color: waiting ? "#3451AC" : dispatched ? "#236495" : "#B52828" }),
    chrome.action.setBadgeText({ tabId, text: waiting ? "…" : dispatched ? "↗" : "!" }),
    chrome.action.setTitle({ tabId, title: title + " — " + messages[status] + voiceHint })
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
