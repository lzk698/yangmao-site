#!/usr/bin/env python3
"""薅羊毛信息站数据抓取脚本（只用 Python 标准库）。

抓公开免登录源，生成 data/deals.json：
  - Epic Games 免费游戏（官方接口，已核实）
  - GamerPower 免费游戏/福利聚合（聚合线报，待核实）
  - V2EX 优惠信息节点（社区线报，待核实）
  - scripts/config.json 里配置的 RSS 源（可选，默认空）

口径（与 deal_hunter / coupon_hunter / yangmao_tipoff 三个技能一致）：
  - 双轴分类：类目 × 获取方式（直接免费/有条件/抽奖/试用/推广/付费）
  - 真福利精选只收官方源已核实的直接免费或可领取福利（前端按
    verification=verified 且 obtain in (free, conditional) 过滤）
  - 绝不编造价格、优惠码、截止时间；不知道就写 null / 未知
  - 抓取失败如实记录来源状态（ok=false），不把失败说成「无好价」
  - 同款去重合并、过期清理、今日精选过五道闸最多 3 条
  - 全程只读：不下单、不领券、不登录、不带 cookie
"""
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "scripts" / "config.json"
OUT_PATH = ROOT / "data" / "deals.json"
TZ = timezone(timedelta(hours=8))  # Asia/Shanghai
UA = "yangmao-site/1.0 (+https://github.com/) deal aggregator, read-only"
TIMEOUT = 25

CATEGORIES = ["freebie", "shopping", "ai", "game", "bank", "software"]
OBTAINS = ["free", "conditional", "lottery", "trial", "promo", "paid"]


def now_iso():
    return datetime.now(TZ).isoformat(timespec="seconds")


def http_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.status, resp.read()


def http_json(url):
    status, body = http_get(url)
    return status, json.loads(body.decode("utf-8", "replace"))


def make_id(source, key):
    return hashlib.sha1(f"{source}:{key}".encode("utf-8")).hexdigest()[:16]


def base_item(**kw):
    item = {
        "id": "", "title": "", "category": "shopping", "obtain": "conditional",
        "source": "", "source_url": "", "url": "", "image": None,
        "price_text": "未知", "original_price_text": None,
        "price_value": None, "currency": None,
        "baseline": "待核实", "verification": "unverified",
        "verification_note": "待核实：请打开原文或商家官方页面确认价格、库存与截止时间。",
        "published_at": None, "starts_at": None, "expires_at": None,
        "collected_at": now_iso(),
        "conditions": {"need_bundle": None, "need_membership": None,
                       "need_payment": None, "note": None},
        "coupon": None, "quality": 50, "tags": [], "sources": [],
    }
    item.update(kw)
    if not item["sources"]:
        item["sources"] = [{"name": item["source"], "url": item["source_url"]}]
    return item


# ---------------------------------------------------------------- Epic
def fetch_epic():
    url = ("https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions"
           "?locale=zh-CN&country=CN&allowCountries=CN")
    _, data = http_json(url)
    elements = data["data"]["Catalog"]["searchStore"]["elements"]
    items = []
    for e in elements:
        title = (e.get("title") or "").strip()
        if not title:
            continue
        promos = e.get("promotions") or {}
        current = promos.get("promotionalOffers") or []
        upcoming = promos.get("upcomingPromotionalOffers") or []
        slug = None
        mappings = ((e.get("catalogNs") or {}).get("mappings") or [])
        if mappings:
            slug = mappings[0].get("pageSlug")
        slug = slug or e.get("productSlug") or e.get("urlSlug")
        page = f"https://store.epicgames.com/zh-CN/p/{slug}" if slug else "https://store.epicgames.com/zh-CN/free-games"
        image = None
        for img in e.get("keyImages") or []:
            if img.get("type") in ("OfferImageWide", "Thumbnail", "DieselStoreFrontWide"):
                image = img.get("url")
                break
        total = (e.get("price") or {}).get("totalPrice") or {}
        fmt = total.get("fmtPrice") or {}
        original = fmt.get("originalPrice")

        def offer_window(groups):
            for g in groups:
                for o in g.get("promotionalOffers") or []:
                    return o.get("startDate"), o.get("endDate")
            return None, None

        if current:
            start, end = offer_window(current)
            items.append(base_item(
                id=make_id("epic", title), title=title, category="game", obtain="free",
                source="Epic Games Store（官方）", source_url=page, url=page, image=image,
                price_text="免费领取", price_value=0, currency="CNY",
                original_price_text=(f"原价 {original}" if original and original != "0" else None),
                baseline="官方限免：限免期内免费领取，入库后永久保留",
                verification="verified",
                verification_note="已核实：Epic 官方接口显示当前限免，领取窗口见截止时间。",
                starts_at=start, expires_at=end, published_at=start, quality=90,
                tags=["Epic", "限免"],
                conditions={"need_bundle": False, "need_membership": False,
                            "need_payment": None, "note": "需要 Epic 账号领取，不需要付费"},
            ))
        elif upcoming:
            start, end = offer_window(upcoming)
            items.append(base_item(
                id=make_id("epic", title), title=title, category="game", obtain="conditional",
                source="Epic Games Store（官方）", source_url=page, url=page, image=image,
                price_text="即将限免", price_value=0, currency="CNY",
                baseline="官方预告：尚未开领，到开始时间后免费领取",
                verification="verified",
                verification_note="已核实：Epic 官方接口预告，尚未开领，不要提前当作可领福利。",
                starts_at=start, expires_at=end, published_at=None, quality=70,
                tags=["Epic", "即将开领"],
                conditions={"need_bundle": False, "need_membership": False,
                            "need_payment": None, "note": "尚未开领，需要 Epic 账号"},
            ))
    return items


# ---------------------------------------------------------------- GamerPower
def fetch_gamerpower():
    url = "https://www.gamerpower.com/api/giveaways?platform=pc"
    _, data = http_json(url)
    if not isinstance(data, list):
        raise ValueError("GamerPower 返回格式异常")
    # 游戏优先，礼包钥匙类（Loot）限量，避免软件会员频道被钥匙帖淹没
    data = sorted(data, key=lambda e: 0 if "game" in (e.get("type") or "").lower() else 1)
    items = []
    for e in data[:40]:
        title = (e.get("title") or "").strip()
        if not title or e.get("status") not in (None, "Active"):
            continue
        clean = re.sub(r"\s*\(.*?\)\s*Giveaway\s*$", "", title).strip() or title
        worth = (e.get("worth") or "").strip()
        price_value = None
        m = re.search(r"([\d.]+)", worth)
        if m:
            try:
                price_value = 0  # 领取价为 0；worth 是原价，只作基准展示
            except ValueError:
                price_value = None
        end = e.get("end_date")
        expires = None
        if end and end != "N/A":
            try:
                expires = datetime.strptime(end, "%Y-%m-%d %H:%M:%S").replace(tzinfo=TZ).isoformat(timespec="seconds")
            except ValueError:
                expires = None
        published = None
        pub = e.get("published_date")
        if pub:
            try:
                published = datetime.strptime(pub, "%Y-%m-%d %H:%M:%S").replace(tzinfo=TZ).isoformat(timespec="seconds")
            except ValueError:
                published = None
        typ = (e.get("type") or "").lower()
        category = "game" if "game" in typ else "software"
        items.append(base_item(
            id=make_id("gamerpower", str(e.get("id") or clean)), title=clean,
            category=category, obtain="free",
            source="GamerPower（聚合线报）",
            source_url=e.get("gamerpower_url") or "https://www.gamerpower.com/",
            url=e.get("open_giveaway_url") or e.get("gamerpower_url") or "https://www.gamerpower.com/",
            image=e.get("image") or e.get("thumbnail"),
            price_text="免费领取（聚合线报）", price_value=price_value, currency="USD",
            original_price_text=(f"标称价值 {worth}" if worth and worth != "N/A" else None),
            baseline=(f"聚合站标称价值 {worth}，未核对商店原价" if worth and worth != "N/A" else "待核实"),
            verification="unverified",
            verification_note="待核实：GamerPower 聚合线报，领取前请在目标商店官方页面确认仍可免费领取。",
            published_at=published, expires_at=expires,
            quality=60, tags=[t for t in [e.get("platforms"), e.get("type")] if t],
            conditions={"need_bundle": None, "need_membership": None,
                        "need_payment": None, "note": "通常需要对应平台账号领取"},
        ))
    return items


# ---------------------------------------------------------------- V2EX
AI_WORDS = ["ai", "gpt", "claude", "gemini", "token", "api", "模型", "额度", "openai", "deepseek", "cursor", "copilot"]
BANK_WORDS = ["银行", "话费", "立减", "红包", "充值", "银联", "信用卡", "支付", "支付宝", "微信支付", "云闪付"]
SOFTWARE_WORDS = ["会员", "网盘", "空间", "软件", "授权", "订阅", "vpn", "域名", "服务器", "vps", "流量", "115", "夸克"]


def classify_v2ex(title, content):
    text = f"{title} {content}".lower()
    if any(w in text for w in AI_WORDS):
        category = "ai"
    elif any(w in text for w in BANK_WORDS):
        category = "bank"
    elif any(w in text for w in SOFTWARE_WORDS):
        category = "software"
    else:
        category = "shopping"
    if "抽奖" in text:
        obtain = "lottery"
    elif "试用" in text or "体验" in text:
        obtain = "trial"
    elif "推广" in text or "返利" in text or "邀请" in text:
        obtain = "promo"
    elif "免费" in text or "白嫖" in text or "送" in text:
        obtain = "free"
    else:
        obtain = "conditional"
    return category, obtain


def fetch_v2ex():
    url = "https://www.v2ex.com/api/topics/show.json?node_name=deals"
    _, data = http_json(url)
    if not isinstance(data, list):
        raise ValueError("V2EX 返回格式异常")
    items = []
    for e in data:
        title = (e.get("title") or "").strip()
        if not title:
            continue
        category, obtain = classify_v2ex(title, e.get("content") or "")
        published = None
        if e.get("created"):
            published = datetime.fromtimestamp(e["created"], TZ).isoformat(timespec="seconds")
        items.append(base_item(
            id=make_id("v2ex", str(e.get("id") or title)), title=title,
            category=category, obtain=obtain,
            source="V2EX 优惠信息（社区线报）",
            source_url=e.get("url") or "https://www.v2ex.com/go/deals",
            url=e.get("url") or "https://www.v2ex.com/go/deals",
            price_text="见原文", baseline="待核实：社区线报，未核对官方活动页",
            verification="unverified",
            verification_note="待核实：社区线报，行动前请读原文回复确认是否已失效，并到官方页面核对。",
            published_at=published, expires_at=None,
            quality=45, tags=["V2EX"],
            conditions={"need_bundle": None, "need_membership": None,
                        "need_payment": None, "note": "条件见原文"},
        ))
    return items


# ---------------------------------------------------------------- RSS（可配置）
def fetch_rss(feed):
    _, body = http_get(feed["url"])
    root = ET.fromstring(body)
    items = []
    for node in root.iter("item"):
        def text(tag):
            el = node.find(tag)
            return (el.text or "").strip() if el is not None and el.text else ""
        title, link = text("title"), text("link")
        if not title or not link:
            continue
        items.append(base_item(
            id=make_id(feed["id"], link), title=title,
            category=feed.get("category", "shopping"),
            obtain=feed.get("obtain", "conditional"),
            source=feed.get("name", feed["id"]), source_url=link, url=link,
            price_text="见原文", baseline="待核实：RSS 线报，未核对商家页面",
            verification="unverified",
            verification_note="待核实：RSS 线报，行动前请到商家或官方页面核对价格与截止时间。",
            quality=40, tags=["RSS"],
        ))
        if len(items) >= int(feed.get("limit", 20)):
            break
    return items


# ---------------------------------------------------------------- 去重 / 过期 / 精选
def normalize_title(title):
    t = title.lower()
    t = re.sub(r"\(.*?\)", " ", t)
    t = re.sub(r"giveaway|免费领取|限时免费|限免", " ", t)
    t = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", " ", t)
    return " ".join(t.split())


def dedup(items):
    merged = {}
    for item in items:
        key = normalize_title(item["title"])
        if key not in merged:
            merged[key] = item
            continue
        keep, other = merged[key], item
        # 已核实的作主条目；同为已核实/未核实时保留质量分高的
        rank = lambda x: (x["verification"] == "verified", x["quality"])
        if rank(other) > rank(keep):
            keep, other = other, keep
            merged[key] = keep
        seen = {(s["name"], s["url"]) for s in keep["sources"]}
        for s in other["sources"]:
            if (s["name"], s["url"]) not in seen:
                keep["sources"].append(s)
        if len(keep["sources"]) > 1:
            keep["verification_note"] += f"（同款已合并 {len(keep['sources'])} 个来源）"
    return list(merged.values())


def drop_expired(items):
    now = datetime.now(TZ)
    kept, dropped = [], 0
    for item in items:
        exp = item.get("expires_at")
        if exp:
            try:
                if datetime.fromisoformat(exp.replace("Z", "+00:00")) < now:
                    dropped += 1
                    continue
            except ValueError:
                pass
        kept.append(item)
    return kept, dropped


def pick_today(items):
    """五道闸：门槛 -> 新鲜度(12h) -> 同款合并(已做) -> 打分排序 -> 限额(最多3/单类最多2)。"""
    now = datetime.now(TZ)
    candidates = []
    for item in items:
        # 门槛：已核实 + 直接免费/可领取 + 已开领
        if item["verification"] != "verified":
            continue
        if item["obtain"] not in ("free", "conditional"):
            continue
        starts = item.get("starts_at")
        if starts:
            try:
                if datetime.fromisoformat(starts.replace("Z", "+00:00")) > now:
                    continue  # 尚未开领不进精选
            except ValueError:
                pass
        # 新鲜度：以开领/发布时间为准，12 小时内；无时间依据不进精选
        ref = item.get("starts_at") or item.get("published_at")
        if not ref:
            continue
        try:
            ref_dt = datetime.fromisoformat(ref.replace("Z", "+00:00"))
        except ValueError:
            continue
        if now - ref_dt > timedelta(hours=12):
            continue
        score = item["quality"]
        if item["obtain"] == "free":
            score += 10
        candidates.append((score, item))
    candidates.sort(key=lambda x: -x[0])
    picks, per_cat = [], {}
    for score, item in candidates:
        if len(picks) >= 3 or per_cat.get(item["category"], 0) >= 2:
            continue
        per_cat[item["category"]] = per_cat.get(item["category"], 0) + 1
        picks.append({
            "id": item["id"],
            "reason": f"官方源已核实、{('直接免费' if item['obtain'] == 'free' else '可领取')}、12 小时内新开领（评分 {score}）",
        })
    return picks


# ---------------------------------------------------------------- 主流程
def load_config():
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {"rss_feeds": [], "entry_cards": []}


def main():
    config = load_config()
    fetchers = [
        ("epic", "Epic Games Store（官方）", "https://store.epicgames.com/zh-CN/free-games",
         "官方接口，约每 6 小时刷新", fetch_epic),
        ("gamerpower", "GamerPower（聚合线报）", "https://www.gamerpower.com/",
         "聚合接口，约每 6 小时刷新", fetch_gamerpower),
        ("v2ex", "V2EX 优惠信息（社区线报）", "https://www.v2ex.com/go/deals",
         "社区节点，一天一到两次", fetch_v2ex),
    ]
    for feed in config.get("rss_feeds", []):
        if feed.get("enabled"):
            fetchers.append((feed["id"], feed.get("name", feed["id"]), feed["url"],
                             "RSS，约每 6 小时刷新", lambda f=feed: fetch_rss(f)))

    all_items, sources = [], []
    for sid, name, url, cadence, fn in fetchers:
        status = {"id": sid, "name": name, "url": url, "cadence": cadence,
                  "ok": False, "blocked": False, "count": 0,
                  "last_attempt_at": now_iso(), "last_success_at": None, "message": ""}
        try:
            items = fn()
            status.update(ok=True, count=len(items), last_success_at=now_iso(),
                          message=f"抓取成功 {len(items)} 条")
            all_items.extend(items)
        except urllib.error.HTTPError as e:
            status.update(blocked=e.code in (401, 403, 429),
                          message=f"抓取失败：HTTP {e.code}（{'疑似被拦/限流' if e.code in (401, 403, 429) else '接口异常'}），本轮无数据不等于无好价")
        except Exception as e:  # noqa: BLE001 - 如实记录任何失败
            status.update(message=f"抓取失败：{type(e).__name__}: {e}，本轮无数据不等于无好价")
        sources.append(status)
        print(f"[{sid}] {status['message']}")

    # 保留上一轮的 last_success_at（本轮失败时不抹掉历史）
    if OUT_PATH.exists():
        try:
            old = {s["id"]: s for s in json.loads(OUT_PATH.read_text(encoding="utf-8")).get("sources", [])}
            for s in sources:
                if not s["ok"] and old.get(s["id"], {}).get("last_success_at"):
                    s["last_success_at"] = old[s["id"]]["last_success_at"]
        except Exception:
            pass

    items = dedup(all_items)
    items, dropped = drop_expired(items)
    items.sort(key=lambda x: (x["verification"] != "verified", -x["quality"],
                              x.get("published_at") or ""))
    picks = pick_today(items)

    payload = {
        "generated_at": now_iso(),
        "timezone": "Asia/Shanghai",
        "note": "只读聚合公开线报，不下单不领券。价格、优惠码、截止时间以原文和商家官方页面为准；标待核实的条目行动前务必核对。",
        "items": items,
        "picks": picks,
        "entry_cards": config.get("entry_cards", []),
        "sources": sources,
        "stats": {"total": len(items), "expired_dropped": dropped, "picks": len(picks)},
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"写入 {OUT_PATH}：共 {len(items)} 条（去重后），过期清理 {dropped} 条，今日精选 {len(picks)} 条")
    # 全部源都失败时以非零退出，让 CI 能看见，但 deals.json 仍已如实落盘
    if sources and not any(s["ok"] for s in sources):
        print("警告：全部信息源本轮抓取失败", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
