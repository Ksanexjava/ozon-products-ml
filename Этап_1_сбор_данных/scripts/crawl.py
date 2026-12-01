"""Обход карточек: сырой JSON (оба куска) на каждый товар. Докачка поддерживается.
Запуск: python scripts/crawl.py [сколько]"""
import json, time, random, pathlib, sys, datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from ozon import Ozon, next_page

ROOT = pathlib.Path(__file__).resolve().parent.parent
CARDS = ROOT / "dataset" / "raw_json"
CARDS.mkdir(parents=True, exist_ok=True)
LINKS = ROOT / "dataset" / (sys.argv[2] if len(sys.argv) > 2 else "links.json")
LIMIT = int(sys.argv[1]) if len(sys.argv) > 1 else 10**9
ONLY_CATEGORY = "Гири"   # обходим только эту категорию (None — все)


def sku_of(path):
    return path.rstrip("/").rsplit("-", 1)[-1]


links = json.loads(LINKS.read_text(encoding="utf-8"))
todo = [(p, c) for p, c in links.items()
        if (ONLY_CATEGORY is None or c == ONLY_CATEGORY)
        and not (CARDS / f"{sku_of(p)}.json").exists()]
in_cat = sum(1 for c in links.values() if ONLY_CATEGORY is None or c == ONLY_CATEGORY)
done_before = in_cat - len(todo)
todo = todo[:LIMIT]
print(f"ссылок в категории {ONLY_CATEGORY}: {in_cat} | уже собрано: {done_before} | в работе: {len(todo)}", flush=True)

ok = fail = 0
t0 = time.time()
o = Ozon()
try:
    for i, (path, cat) in enumerate(todo, 1):
        sku = sku_of(path)
        p1 = o.get(path)
        if p1 is None:
            fail += 1
            continue
        p2 = None
        nxt = next_page(p1)
        if nxt:
            p2 = o.get(nxt)
        rec = {
            "src_category": cat,
            "product_path": path,
            "collected_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "region": (p1.get("location") or {}).get("current", {}).get("city"),
            "p1": p1, "p2": p2,
        }
        (CARDS / f"{sku}.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        ok += 1
        if i % 5 == 0 or i <= 3:
            el = time.time() - t0
            speed = i / el if el else 0
            left = (len(todo) - i) / speed / 60 if speed else 0
            print(f"  [{i}/{len(todo)}] ok={ok} fail={fail}  {speed*60:.0f} тов/мин  осталось ~{left:.0f} мин", flush=True)
        if i % 80 == 0:
            time.sleep(random.uniform(15, 30))
finally:
    o.close()

print(f"\nГОТОВО: собрано {ok}, ошибок {fail}, карточек на диске {len(list(CARDS.glob('*.json')))}", flush=True)
