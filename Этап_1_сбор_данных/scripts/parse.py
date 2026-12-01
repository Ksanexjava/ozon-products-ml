"""Разбор сохранённой карточки Ozon в строку датасета.
Состав колонок — только то, что требует ТЗ, плюс согласованные дополнения.
"""
import json, re


def _w(ws, name):
    """Состояние виджета по ТОЧНОМУ имени (без суффиксов -123-default-1)."""
    for k, v in ws.items():
        if k.split("-")[0] == name:
            try:
                return json.loads(v)
            except Exception:
                return None
    return None


def _money(s):
    if not s:
        return None
    m = re.sub(r"[^\d]", "", str(s))
    return int(m) if m else None


def _num(s):
    """'39.7 K' -> 39700, '1.2 M' -> 1200000, '4.9' -> 4.9"""
    if not s:
        return None
    t = str(s).replace(" ", " ").replace(",", ".").strip()
    m = re.match(r"([\d.]+)\s*([KКMМ]?)", t)
    if not m:
        return None
    try:
        v = float(m.group(1))
    except ValueError:
        return None
    v *= {"K": 1e3, "К": 1e3, "M": 1e6, "М": 1e6}.get(m.group(2), 1)
    return int(v) if v == int(v) else v


def _rich_text(node, out):
    if isinstance(node, dict):
        if node.get("type") == "text" and "content" in node:
            out.append(str(node["content"]))
        for v in node.values():
            _rich_text(v, out)
    elif isinstance(node, list):
        for v in node:
            _rich_text(v, out)


def _count_imgs(node):
    """Сколько картинок в блочном описании."""
    n = 0
    if isinstance(node, dict):
        if "img" in node and isinstance(node["img"], dict) and node["img"].get("src"):
            n += 1
        for v in node.values():
            n += _count_imgs(v)
    elif isinstance(node, list):
        for v in node:
            n += _count_imgs(v)
    return n


def parse_product(p1: dict, p2: dict | None = None) -> dict:
    ws1 = p1.get("widgetStates", {})
    ws2 = (p2 or {}).get("widgetStates", {})
    r = {}

    # ===== служебное (не признаки) =====
    r["sku"] = ((p1.get("pageInfo") or {}).get("analyticsInfo") or {}).get("sku")
    r["url"] = (p1.get("pageInfo") or {}).get("url", "").split("?")[0]

    # ===== название и описание =====
    head = _w(ws1, "webProductHeading") or {}
    r["title"] = head.get("title")
    r["title_len"] = len(r["title"] or "")
    r["title_words"] = len((r["title"] or "").split())

    desc = _w(ws2, "webDescription") or {}
    parts = []
    rich = desc.get("richAnnotationJson")
    if rich:
        _rich_text(rich, parts)
    for c in desc.get("characteristics", []) or []:
        parts.append(f'{c.get("title","")}: {c.get("content","")}')
    text = re.sub(r"\s+", " ", " ".join(parts)).strip()
    r["description"] = text
    r["description_len"] = len(text)
    # (4) насыщенность описания
    r["n_desc_images"] = _count_imgs(rich) if rich else 0
    blocks = 0
    if isinstance(rich, dict):
        for c in rich.get("content", []) or []:
            blocks += len(c.get("blocks", []) or []) or 1
    r["n_desc_blocks"] = blocks

    # ===== цена (таргет регрессии) и скидка =====
    pr = _w(ws1, "webPrice") or {}
    r["price"] = _money(pr.get("price"))
    r["price_card"] = _money(pr.get("cardPrice"))
    r["price_original"] = _money(pr.get("originalPrice"))
    if r["price"] and r["price_original"] and r["price_original"] > r["price"]:
        r["has_discount"] = True
        r["discount_pct"] = round(100 * (1 - r["price"] / r["price_original"]), 2)
    else:
        r["has_discount"] = False
        r["discount_pct"] = 0.0

    # ===== отзывы (таргет классификации) и рейтинг =====
    rev = _w(ws1, "webReviewProductScore") or {}
    r["reviews_count"] = rev.get("reviewsCount")
    r["rating"] = rev.get("totalScore")

    # ===== категория и подкатегория =====
    bc = _w(ws1, "breadCrumbs") or {}
    crumbs = [c.get("text") for c in bc.get("breadcrumbs", []) if c.get("text")]
    for i in range(3):
        r[f"cat_{i+1}"] = crumbs[i] if i < len(crumbs) else None

    # ===== продавец =====
    sel = _w(ws1, "webCurrentSeller") or {}
    cell = sel.get("sellerCell") or {}
    r["seller_name"] = ((cell.get("centerBlock") or {}).get("title") or {}).get("text")
    ms = re.search(r'"sellerId"\s*:\s*"?(\d+)"?', json.dumps(sel, ensure_ascii=False))
    r["seller_id"] = ms.group(1) if ms else None
    r["seller_rating"] = _num(((sel.get("rating") or {}).get("title") or {}).get("text"))
    r["seller_is_premium"] = "premium" in json.dumps(cell.get("centerBlock", {}), ensure_ascii=False).lower()
    r["seller_orders"] = None
    for tf in sel.get("trustFactors", []) or []:
        if "Заказ" in (tf.get("title") or {}).get("text", ""):
            r["seller_orders"] = _num((tf.get("badge") or {}).get("text", ""))

    # ===== количество фотографий =====
    g = _w(ws1, "webGallery") or {}
    r["n_photos"] = len(g.get("images", []) or [])
    r["has_video"] = bool(g.get("videoCover") or g.get("video"))

    # ===== (1) остаток склада и распроданность =====
    promo = _w(ws1, "bigPromoPDP") or {}
    r["stock_left"] = _num((promo.get("stockNumber") or {}).get("text"))
    pct = (promo.get("counter") or {}).get("percentage")
    r["stock_sold_pct"] = round(float(pct) * 100, 1) if pct is not None else None

    # ===== (2) акция =====
    r["promo_title"] = (promo.get("title") or {}).get("text")
    timer = ((promo.get("timerBadge") or {}).get("timerText") or {}).get("text")
    r["promo_days_left"] = _num(re.sub(r"[^\d]", " ", timer).strip()) if timer and "дн" in timer else None

    # ===== (3) фото и видео покупателей =====
    lp = _w(ws1, "webListPhotos") or {}
    r["buyer_media_count"] = (lp.get("moreMedia") or {}).get("mediaCount")

    # ===== (5) варианты товара и их цены =====
    asp = _w(ws1, "webAspects") or {}
    prices, n_weight = [], None
    for a in asp.get("aspects", []) or []:
        vs = a.get("variants", []) or []
        for v in vs:
            p = v.get("price")
            if isinstance(p, (int, float)) and p > 0:
                prices.append(p)
        name = (a.get("aspectName") or "").lower()
        if "вес" in name or "размер" in name or a.get("aspectKey") == "Size":
            n_weight = len(vs)
    r["variant_price_min"] = min(prices) if prices else None
    r["variant_price_max"] = max(prices) if prices else None
    r["n_weight_options"] = n_weight

    # ===== (6) теги =====
    hl = _w(ws2, "webHashtags") or {}
    tags = [b.get("text") for b in hl.get("badges", []) or [] if b.get("text")]
    r["hashtags"] = "; ".join(tags)
    tl = _w(ws2, "tagList") or {}
    seo = [it.get("name") for it in tl.get("items", []) or [] if it.get("name")]
    r["seo_tags"] = "; ".join(seo[:15])

    # ===== технические характеристики =====
    specs = {}
    ch = _w(ws2, "webCharacteristics") or {}
    for sec in ch.get("characteristics", []) or []:
        for item in sec.get("short", []) or []:
            name = item.get("name")
            vals = " | ".join(x.get("text", "") for x in item.get("values", []) or [])
            if name:
                specs[name.strip()] = vals.strip()
    if not specs:
        sc = _w(ws1, "webShortCharacteristics") or {}
        for item in sc.get("characteristics", []) or []:
            name = "".join(x.get("content", "") for x in item["title"]["textRs"])
            vals = " | ".join(x.get("text", "") for x in item.get("values", []) or [])
            if name:
                specs[name.strip()] = vals.strip()
    specs.pop("Артикул", None)          # дублирует sku
    r["brand"] = specs.get("Бренд") or (crumbs[3] if len(crumbs) > 3 else None)
    r["specs"] = specs
    return r
