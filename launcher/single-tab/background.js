// Fullscreen hides the tab strip, so tabs that sites open (target=_blank links, etc.)
// pile up unseen and Ctrl+W lands on old pages. While a service is in use nothing is
// touched; when a tab arrives at the home screen, every other tab is closed.
// Popup windows (Sign in with Apple/Google, etc.) are never touched.

const HOME = "http://localhost:8080/";

async function closeAllBut(keepId) {
  const tabs = await chrome.tabs.query({ windowType: "normal" });
  const others = tabs.filter((t) => t.id !== keepId).map((t) => t.id);
  if (others.length) await chrome.tabs.remove(others);
}

chrome.tabs.onUpdated.addListener(async (tabId, change, tab) => {
  if (!change.url) return;
  // A blank "New tab" (Ctrl+T, or reached with Back) is useless here: show the home screen.
  if (change.url.startsWith("chrome://newtab")) {
    chrome.tabs.update(tabId, { url: HOME });
    return;
  }
  if (!change.url.startsWith(HOME)) return;
  const win = await chrome.windows.get(tab.windowId);
  if (win.type === "normal") closeAllBut(tabId);
});

// No cleanup on startup: Chromium already opens only the home screen (policy
// RestoreOnStartup), and onStartup/onInstalled fire lazily on the first tab event,
// which would close the tab the user is on.

// Watchdog: long-running sessions sometimes leave the home screen stuck (a blank white
// page whose script no longer runs). Every 30 s, ask the home tab whether it is alive;
// after 2 failed checks in a row reload it, and if 2 reloads don't help, ask the home
// server to restart Chromium. Only the home screen is checked, and only while visible:
// the services are never touched.
const STUCK_CHECKS = 2;
const RELOADS = 2;

chrome.alarms.create("watchdog", { periodInMinutes: 0.5 });

// Shows this extension's version in the home screen's corner: proof that Chromium runs
// the current copy (it keeps old service-worker code of unpacked extensions around).
const VERSION = chrome.runtime.getManifest().version;
function showVersion(tabId) {
  chrome.scripting
    .executeScript({
      target: { tabId },
      func: (v) => { const el = document.getElementById("ver-ext"); if (el) el.textContent = v; },
      args: [VERSION],
    })
    .catch(() => {});
}
chrome.tabs.onUpdated.addListener((tabId, change, tab) => {
  if (change.status === "complete" && tab.url && tab.url.startsWith(HOME)) showVersion(tabId);
});
// At browser start this worker wakes up after the home screen has already loaded
chrome.tabs.query({ url: HOME + "*" }).then((tabs) => tabs.forEach((t) => showVersion(t.id)));

async function probeHome(tabId) {
  // A stuck renderer never answers: treated as "stuck" after 5 s.
  const probe = chrome.scripting
    .executeScript({
      target: { tabId },
      func: () => ({ visible: document.visibilityState === "visible", ok: !!document.querySelector(".grid .tile") }),
    })
    .then(([r]) => r.result);
  const timeout = new Promise((resolve) => setTimeout(() => resolve({ visible: true, ok: false }), 5000));
  return Promise.race([probe, timeout]).catch(() => ({ visible: true, ok: false }));
}

chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name !== "watchdog") return;
  const { stuck = 0, reloads = 0 } = await chrome.storage.session.get(["stuck", "reloads"]);
  const reset = () => chrome.storage.session.set({ stuck: 0, reloads: 0 });

  const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true, windowType: "normal" });
  if (!tab || !tab.url || !tab.url.startsWith(HOME)) return reset();
  const win = await chrome.windows.get(tab.windowId);
  if (win.state === "minimized") return reset();

  const { visible, ok } = await probeHome(tab.id);
  if (ok) showVersion(tab.id);
  if (!visible || ok) return reset();  // hidden (projector off, etc.) or fine

  if (stuck + 1 < STUCK_CHECKS) return chrome.storage.session.set({ stuck: stuck + 1, reloads });
  if (reloads < RELOADS) {
    console.warn("home screen stuck: reloading");
    chrome.tabs.reload(tab.id, { bypassCache: true });
    return chrome.storage.session.set({ stuck: 0, reloads: reloads + 1 });
  }
  console.warn("home screen still stuck after reloads: asking for a Chromium restart");
  await reset();
  fetch(HOME + "api/browser/restart", { method: "POST" }).catch(() => {});
});
