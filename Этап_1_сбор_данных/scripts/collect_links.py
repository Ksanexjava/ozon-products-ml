"""Сбор ссылок на карточки по категориям. Запуск: python scripts/collect_links.py [страниц_на_категорию]"""
import json, re, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from ozon import Ozon

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "dataset" / "links.json"

# порядок важен: при докачке бюджет ссылок достаётся тем,
# кто идёт первым, поэтому отстающие категории ставим вперёд
CATEGORIES = {
    "Гири": "/category/giri-11643/",
    "Гантели": "/category/ganteli-11641/",
    "Блины для штанг": "/category/diski-dlya-shtang-11644/",
    "Грифы для штанг": "/category/grify-dlya-shtang-11645/",
}
MAX_PAGES = int(sys.argv[1]) if len(sys.argv) > 1 else 400
TARGET    = int(sys.argv[2]) if len(sys.argv) > 2 else 3000   # сколько ссылок достаточно

found = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
print(f"уже в файле: {len(found)}", flush=True)

o = Ozon()
try:
    for cat, base in CATEGORIES.items():
        if len(found) >= TARGET:
            break
        print(f"\n=== {cat} ===", flush=True)
        before = len(found)
        stale = 0
        for i in range(1, MAX_PAGES + 1):
            d = o.get(f"{base}?page={i}")
            if d is None:
                print(f"  стр.{i}: пусто/ошибка", flush=True)
                stale += 1
                if stale >= 4:
                    break
                continue
            blob = json.dumps(d, ensure_ascii=False)
            slugs = set(re.findall(r'/product/([a-z0-9\-]+-\d+)/', blob))
            new = 0
            for slug in slugs:
                path = f"/product/{slug}/"
                if path not in found:
                    found[path] = cat
                    new += 1
            if i % 10 == 0 or not slugs:
                print(f"  стр.{i:3d}: товаров {len(slugs):2d}, новых {new:2d}  "
                      f"в категории {len(found)-before:4d}  всего {len(found):4d}", flush=True)
            # исчерпанием считаем ТОЛЬКО пустую выдачу: при докачке
            # первые страницы законно дают 0 новых, это не конец категории
            stale = stale + 1 if not slugs else 0
            if stale >= 3:
                print("    (выдача закончилась — категория исчерпана)", flush=True)
                break
            if i % 20 == 0:
                OUT.write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
            if len(found) >= TARGET:
                print(f"    (набрано {len(found)} ссылок — цель достигнута)", flush=True)
                break
        print(f"  ИТОГО {cat}: {len(found)-before}", flush=True)
        OUT.write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
finally:
    o.close()
    OUT.write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")

from collections import Counter
print("\n===== ИТОГ =====")
for c, n in Counter(found.values()).most_common():
    print(f"  {c:20} {n:5d}")
print(f"  {'ВСЕГО УНИКАЛЬНЫХ':20} {len(found):5d}")
