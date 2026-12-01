"""Сборка датасета из сохранённых карточек в CSV + XLSX.
Характеристики разворачиваются в колонки spec__*, отсутствующие = пропуск.
"""
import json, pathlib, sys
import pandas as pd
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from parse import parse_product

ROOT = pathlib.Path(__file__).resolve().parent.parent
CARDS = ROOT / "dataset" / "raw_json"
OUT = ROOT / "dataset" / "tables"
OUT.mkdir(parents=True, exist_ok=True)
MIN_FILL = float(sys.argv[1]) if len(sys.argv) > 1 else 0.01  # порог для отдельной колонки
KEEP_CATEGORY = "Гири"   # в датасет идёт только эта категория (None — все)


def main():
    rows = []
    files = sorted(CARDS.glob("*.json"))
    print(f"карточек на диске: {len(files)}")
    for f in files:
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
            r = parse_product(rec["p1"], rec.get("p2"))
            r["src_category"] = rec.get("src_category")
            r["collected_at"] = rec.get("collected_at")
            r["region"] = rec.get("region")
            rows.append(r)
        except Exception as e:
            print(f"  ! {f.name}: {str(e)[:120]}")

    specs_all = [r.pop("specs", {}) for r in rows]
    df = pd.DataFrame(rows)

    # --- оставляем только выбранную категорию ---
    if KEEP_CATEGORY:
        keep = df["src_category"] == KEEP_CATEGORY
        print(f"фильтр категории «{KEEP_CATEGORY}»: {int(keep.sum())} из {len(df)} строк")
        specs_all = [sp for sp, k in zip(specs_all, keep) if k]
        df = df[keep].reset_index(drop=True)

    # --- снятые с продажи: Ozon отдаёт заглушку без цены и названия ---
    dead = df["price"].isna() & df["title"].isna()
    if dead.any():
        df.loc[dead, ["sku", "url"]].to_csv(OUT / "исключено_снято_с_продажи.csv",
                                            index=False, encoding="utf-8-sig")
        print(f"исключено снятых с продажи: {int(dead.sum())} "
              f"(список в исключено_снято_с_продажи.csv)")
        specs_all = [sp for sp, bad in zip(specs_all, dead) if not bad]
        df = df[~dead].reset_index(drop=True)

    # --- нет отзывов - это ноль, а не пропуск: товар существует, отзывов нет ---
    no_rev = df["reviews_count"].isna()
    df.loc[no_rev, "reviews_count"] = 0
    df["reviews_count"] = df["reviews_count"].astype("int64")
    df.loc[df["buyer_media_count"].isna(), "buyer_media_count"] = 0
    print(f"товаров без единого отзыва: {int(no_rev.sum())} -> reviews_count = 0")
    # rating при этом остаётся пустым: оценки у товара действительно нет

    # --- разворачиваем характеристики в колонки ---
    sdf = pd.DataFrame(specs_all)
    fill = sdf.notna().mean() if len(sdf) else pd.Series(dtype=float)
    keep = [c for c in sdf.columns if fill[c] >= MIN_FILL]
    drop = [c for c in sdf.columns if c not in keep]
    sdf = sdf[keep].add_prefix("spec__")
    df = pd.concat([df.reset_index(drop=True), sdf.reset_index(drop=True)], axis=1)

    # --- порядок колонок: таргеты вперёд ---
    head = ["sku", "url", "title", "src_category", "collected_at", "region",
            "price", "reviews_count",
            "cat_1", "cat_2", "cat_3", "brand",
            "price_card", "price_original", "has_discount", "discount_pct",
            "rating", "n_photos", "has_video",
            "seller_name", "seller_id", "seller_rating", "seller_orders", "seller_is_premium",
            "title_len", "title_words", "description", "description_len",
            "n_desc_images", "n_desc_blocks",
            "stock_left", "stock_sold_pct", "promo_title", "promo_days_left",
            "buyer_media_count",
            "variant_price_min", "variant_price_max", "n_weight_options",
            "hashtags", "seo_tags"]
    cols = [c for c in head if c in df.columns] + [c for c in df.columns if c not in head]
    df = df[cols]

    csv_p = OUT / "ozon_dataset.csv"
    xlsx_p = OUT / "ozon_dataset.xlsx"
    df.to_csv(csv_p, index=False, encoding="utf-8-sig")

    # XLSX: длинное описание режем, Excel не любит огромные ячейки
    x = df.copy()
    for c in ("description", "seo_tags", "hashtags"):
        if c in x.columns:
            x[c] = x[c].astype(str).str.slice(0, 2000)
    with pd.ExcelWriter(xlsx_p, engine="openpyxl") as w:
        x.to_excel(w, index=False, sheet_name="data")
        w.sheets["data"].freeze_panes = "A2"

    print(f"\nстрок: {len(df)}, колонок: {len(df.columns)}")
    print(f"характеристик развёрнуто: {len(keep)}; отброшено редких (<{MIN_FILL:.0%}): {len(drop)}")
    if drop:
        print("  редкие:", ", ".join(drop[:15]), "…" if len(drop) > 15 else "")
    print(f"\nCSV : {csv_p}")
    print(f"XLSX: {xlsx_p}")
    return df


if __name__ == "__main__":
    main()
