"""Общий модуль доступа к Ozon.
Браузер (настоящий Chrome, отдельный профиль, без авторизации) открывается один раз.
Запросы идут навигацией на публичный JSON-адрес страницы — он отдаётся
самим сайтом и содержит ровно те данные, что видит пользователь.
"""
import json, time, random, pathlib, urllib.parse
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
API = "https://www.ozon.ru/api/entrypoint-api.bx/page/json/v2?url="


class Ozon:
    RECYCLE_EVERY = 40        # через столько запросов вкладка пересоздаётся

    def __init__(self, headless=False, pause=(0.5, 1.1)):
        self.pause = pause
        self.n_ok = self.n_403 = self.n_fail = 0
        self._since_recycle = 0
        self._pw = sync_playwright().start()
        self.ctx = self._pw.chromium.launch_persistent_context(
            user_data_dir=str(ROOT / "data" / "profile"),
            channel="chrome", headless=headless,
            viewport={"width": 1440, "height": 900},
            locale="ru-RU", timezone_id="Asia/Novosibirsk",
            args=["--disable-blink-features=AutomationControlled",
                  "--disable-background-timer-throttling",
                  "--disable-renderer-backgrounding",
                  "--disable-backgrounding-occluded-windows",
                  "--disable-features=CalculateNativeWinOcclusion"])
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        self.page.goto("https://www.ozon.ru/", wait_until="domcontentloaded", timeout=60000)
        time.sleep(1.5)

    def get(self, path, tries=3):
        """path — внутренний путь Ozon: /product/xxx/ или /category/yyy/?page=2"""
        url = API + urllib.parse.quote(path, safe="")
        self._since_recycle += 1
        if self._since_recycle >= self.RECYCLE_EVERY:
            self._recycle()
        for t in range(tries):
            try:
                self.page.goto(url, wait_until="domcontentloaded", timeout=25000)
                txt = self.page.evaluate("() => document.body.innerText")
                time.sleep(random.uniform(*self.pause))
                d = json.loads(txt)
                if isinstance(d, dict) and "widgetStates" in d:
                    self.n_ok += 1
                    return d
                self.n_fail += 1
                return None
            except json.JSONDecodeError:
                # не JSON — скорее всего нас притормаживают, ждём и пробуем снова
                self.n_403 += 1
                time.sleep(random.uniform(10, 25))
                self._revive()
            except Exception:
                if t == tries - 1:
                    break
                time.sleep(random.uniform(3, 8))
                self._revive()
        self.n_fail += 1
        return None

    def _recycle(self):
        """Свежая вкладка: Chrome заметно замедляется после сотни навигаций."""
        self._since_recycle = 0
        try:
            new = self.ctx.new_page()
            old = self.page
            self.page = new
            old.close()
            self.page.goto("https://www.ozon.ru/", wait_until="domcontentloaded", timeout=45000)
            time.sleep(1.0)
        except Exception:
            self._revive()

    def _revive(self):
        try:
            self.page.goto("https://www.ozon.ru/", wait_until="domcontentloaded", timeout=60000)
            time.sleep(1.5)
        except Exception:
            pass

    def close(self):
        try:
            self.ctx.close()
        finally:
            self._pw.stop()


def next_page(d):
    for k, v in (d or {}).get("widgetStates", {}).items():
        if k.split("-")[0] in ("paginator", "infiniteVirtualPaginator"):
            try:
                return json.loads(v).get("nextPage")
            except Exception:
                pass
    return None
