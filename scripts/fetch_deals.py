#!/usr/bin/env python3
"""薅羊毛信息站数据抓取脚本（只用 Python 标准库）。

抓公开免登录源，生成 data/deals.json（2026-12-26 参考 PerkRadar、
wool-gathering、deal-radar、lootscraper、Frapp、let-deals-radar 等
GitHub 项目的数据源清单扩源，只借鉴公开源与组织方式，不复制代码）：
  - 官方接口：Epic 免费游戏、Steam 特惠、OpenRouter 免费模型（已核实）
  - 游戏聚合：GamerPower、LootScraper 分平台限免 RSS
  - 购物好价：Slickdeals / Ben's Bargains RSS（海外好价，待核实）
  - 中文线报：V2EX 优惠+推广、NodeSeek、小众软件、异次元、果核剥壳
    （按关键词分到 AI/银行话费/软件/购物，待核实）
  - 软件限免：Giveaway of the Day、SharewareOnSale、LowEndTalk VPS 优惠
  - VPN：Slickdeals VPN 搜索 RSS、StackSocial/LowEndBox 关键词过滤、
    Reddit r/VPNDeals（实测 404，如实标状态）；现有中文线报源按
    VPN 关键词（机场/梯子/品牌名等）分流进 VPN 频道
  - LINUX DO 福利羊毛（经 Jina Reader，被拦时如实标状态）
  - AI 价格/额度：OpenAI、Google AI、DeepMind、Claude 官方博客 RSS，
    标题命中价格/订阅/额度/限额/重置等关键词才收（防纯技术发布刷屏）；
    Codex/Gemini/Claude 官方定价页与限额说明走 config.json 入口卡片，
    个人额度重置时间需登录各自用量页查看，本站不伪造倒计时
  - scripts/config.json 里配置的 RSS 源（可选）

口径（与 deal_hunter / coupon_hunter / yangmao_tipoff 三个技能一致）：
  - 双轴分类：类目 × 获取方式（直接免费/有条件/抽奖/试用/推广/付费）
  - 真福利精选只收官方源已核实的直接免费或可领取福利（前端按
    verification=verified 且 obtain in (free, conditional) 过滤）
  - 绝不编造价格、优惠码、截止时间；不知道就写 null / 未知
  - 抓取失败如实记录来源状态（ok=false），不把失败说成「无好价」
  - 同款去重合并、过期清理、今日精选过五道闸最多 3 条
  - 全程只读：不下单、不领券、不登录、不带 cookie
"""
import gzip
import hashlib
import html as html_mod
import json
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "scripts" / "config.json"
OUT_PATH = ROOT / "data" / "deals.json"
TZ = timezone(timedelta(hours=8))  # Asia/Shanghai
# 部分公开源会拦带爬虫标识的 UA（如 NodeSeek），用普通浏览器 UA 只读抓取公开页面
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36"
TIMEOUT = 25

CATEGORIES = ["freebie", "shopping", "ai", "game", "bank", "software", "vpn"]
OBTAINS = ["free", "conditional", "lottery", "trial", "promo", "paid"]


def now_iso():
    return datetime.now(TZ).isoformat(timespec="seconds")


def http_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        body = resp.read()
        if body[:2] == b"\x1f\x8b":  # 个别源（如 DeepMind）未协商也返回 gzip
            body = gzip.decompress(body)
        return resp.status, body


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
    for e in data[:25]:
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
AI_WORDS = ["ai", "gpt", "claude", "gemini", "token", "api", "模型", "额度", "openai",
            "deepseek", "cursor", "copilot", "codex", "chatgpt", "anthropic",
            # 额度重置/限额动态：确保这类线报进 AI 频道
            "额度重置", "限额重置", "重置额度", "quota reset", "rate limit reset",
            "rate limit", "usage limit", "额度恢复", "限额放宽", "临时额度",
            "bonus credit", "限额", "扩额"]
# 官方博客标题过滤词：只收价格/订阅/额度/限额/重置类公告，
# 品牌名本身不算（每篇都提品牌，会把纯技术发布灌进 AI 频道）
AI_PRICE_WORDS = ["pricing", "subscription", "quota", "rate limit", "usage limit",
                  "free tier", "free plan", "credits", "bonus credit", "billing",
                  "discount", "price drop", "price cut", "lower price", "new price",
                  "ultra plan", "pro plan", "max plan", "plus plan", "team plan",
                  "enterprise plan", "额度", "限额", "重置", "降价", "涨价",
                  "价格调整", "价格", "订阅", "优惠", "额度恢复", "限额放宽",
                  "临时额度", "扩额"]
BANK_WORDS = ["银行", "话费", "立减金", "红包", "银联", "信用卡", "借记卡", "支付宝", "微信支付", "云闪付", "数字人民币"]
SOFTWARE_WORDS = ["会员", "网盘", "空间", "软件", "授权", "订阅", "域名", "服务器", "vps", "流量", "115", "夸克"]
# VPN 频道关键词：品牌名 + 机场/梯子等中文线报黑话；「节点」太泛（VPS 帖也常用），
# 只认「vpn节点/代理节点」这类组合，避免软件频道被 VPS 帖冲进 VPN 频道
VPN_WORDS = ["vpn", "机场", "梯子", "wireguard", "openvpn", "shadowsocks", "v2ray",
             "xray", "trojan", "翻墙", "科学上网", "vpn节点", "代理节点",
             "proton vpn", "mullvad", "nordvpn", "surfshark", "expressvpn",
             "ivpn", "windscribe", "privado", "tunnelbear", "adguard vpn"]


def classify_v2ex(title, content):
    text = f"{title} {content}".lower()
    if any(w in text for w in VPN_WORDS):
        category = "vpn"
    elif any(w in text for w in AI_WORDS):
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


# ---------------------------------------------------------------- 通用分类
GAME_WORDS = ["游戏", "steam", "epic", "gog", "喜加一", "限免游戏", "game"]
DEAL_WORDS = ["限免", "免费", "优惠", "折扣", "羊毛", "红包", "领取", "特价",
              "史低", "立减", "白嫖", "送", "会员", "额度", "抽奖", "秒杀",
              "free", "deal", "sale", "discount", "giveaway", "coupon"]
PIRACY_WORDS = ["破解", "直装", "免激活", "绿色版破解", "注册机", "keygen", "crack"]


def classify_text(title, content="", default="shopping"):
    """双轴分类：先类目后获取方式。关键词规则，不做真伪判定。"""
    text = f"{title} {content}".lower()
    if any(w in text for w in VPN_WORDS):
        category = "vpn"
    elif any(w in text for w in AI_WORDS):
        category = "ai"
    elif any(w in text for w in BANK_WORDS):
        category = "bank"
    elif any(w in text for w in GAME_WORDS):
        category = "game"
    elif any(w in text for w in SOFTWARE_WORDS):
        category = "software"
    else:
        category = default
    if "抽奖" in text or "lottery" in text:
        obtain = "lottery"
    elif "试用" in text or "trial" in text:
        obtain = "trial"
    elif "推广" in text or "返利" in text or "邀请" in text:
        obtain = "promo"
    elif "免费" in text or "白嫖" in text or "限免" in text or "free" in text:
        obtain = "free"
    elif "折扣" in text or "特价" in text or "史低" in text or "sale" in text or "discount" in text:
        obtain = "paid"
    else:
        obtain = "conditional"
    return category, obtain


def strip_html(text):
    return html_mod.unescape(re.sub(r"<[^>]+>", " ", text or "")).strip()


def parse_rss_date(value):
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ)
        return dt.astimezone(TZ).isoformat(timespec="seconds")
    except (TypeError, ValueError):
        pass
    try:  # Atom 的 ISO8601 时间
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ)
        return dt.astimezone(TZ).isoformat(timespec="seconds")
    except ValueError:
        return None


def fetch_rss_items(url):
    """解析 RSS 2.0 / Atom，返回 [{title, link, desc, published, image}]。"""
    _, body = http_get(url)
    root = ET.fromstring(body)
    out = []
    atom = "{http://www.w3.org/2005/Atom}"
    nodes = root.findall(".//item") or root.findall(f".//{atom}entry")
    for node in nodes:
        def text(*tags):
            for tag in tags:
                el = node.find(tag)
                if el is not None and el.text and el.text.strip():
                    return el.text.strip()
            return ""
        title = strip_html(text("title", f"{atom}title"))
        link = text("link", "guid")
        if not link:
            el = node.find(f"{atom}link")
            link = el.get("href", "") if el is not None else ""
        if not title or not link:
            continue
        desc = strip_html(text("description", f"{atom}summary", f"{atom}content"))
        image = None
        enc = node.find("enclosure")
        if enc is not None and (enc.get("type") or "").startswith("image"):
            image = enc.get("url")
        if not image:
            m = re.search(r'<img[^>]+src="([^"]+)"', text("description", f"{atom}content"))
            image = m.group(1) if m else None
        out.append({"title": title, "link": link, "desc": desc,
                    "published": parse_rss_date(text("pubDate", f"{atom}published", f"{atom}updated")),
                    "image": image})
    return out


def rss_source(url, *, source_name, default_category, limit, quality,
               deal_filter=False, default_obtain=None, price_currency=None,
               baseline="待核实：线报源，未核对商家或官方页面",
               note="待核实：线报源，行动前请打开原文并到商家/官方页面核对价格、库存与截止时间。",
               max_age_days=None, require_title_words=None, force_category=None,
               exclude_title_words=None):
    items = []
    for e in fetch_rss_items(url):
        text = f"{e['title']} {e['desc']}".lower()
        if any(w in text for w in PIRACY_WORDS):
            continue  # 不收录破解类内容
        if deal_filter and not any(w in text for w in DEAL_WORDS):
            continue
        if require_title_words and not any(w in e["title"].lower() for w in require_title_words):
            continue
        if exclude_title_words and any(w in e["title"].lower() for w in exclude_title_words):
            continue  # 如 VPN 路由器/杀毒软件捆绑，不算 VPN 订阅优惠
        if max_age_days and e["published"]:
            try:
                if datetime.now(TZ) - datetime.fromisoformat(e["published"]) > timedelta(days=max_age_days):
                    continue
            except ValueError:
                pass
        category, obtain = classify_text(e["title"], e["desc"], default_category)
        if force_category:
            category = force_category
        if default_obtain:
            obtain = default_obtain
        price_text, price_value = "见原文", None
        if price_currency == "USD":
            m = re.search(r"\$\s?([\d,]+(?:\.\d{1,2})?)", f"{e['title']} {e['desc']}")
            if m:
                price_text = f"${m.group(1)}（线报标价）"
                try:
                    price_value = float(m.group(1).replace(",", ""))
                except ValueError:
                    price_value = None
        items.append(base_item(
            id=make_id(source_name, e["link"]), title=e["title"],
            category=category, obtain=obtain,
            source=source_name, source_url=e["link"], url=e["link"],
            image=e["image"], price_text=price_text, price_value=price_value,
            currency=price_currency, baseline=baseline,
            verification="unverified", verification_note=note,
            published_at=e["published"], quality=quality,
            tags=[source_name.split("（")[0]],
            conditions={"need_bundle": None, "need_membership": None,
                        "need_payment": None, "note": "条件见原文"},
        ))
        if len(items) >= limit:
            break
    return items


# ---------------------------------------------------------------- Steam 特惠（官方）
def fetch_steam():
    url = "https://store.steampowered.com/api/featuredcategories?cc=cn&l=schinese"
    _, data = http_json(url)
    specials = (data.get("specials") or {}).get("items") or []
    items = []
    for e in specials:
        name = (e.get("name") or "").strip()
        if not name or not e.get("id"):
            continue
        final = e.get("final_price")
        original = e.get("original_price")
        discount = e.get("discount_percent") or 0
        page = f"https://store.steampowered.com/app/{e['id']}"
        free = final == 0
        items.append(base_item(
            id=make_id("steam", str(e["id"])), title=name, category="game",
            obtain="free" if free else "paid",
            source="Steam 商店（官方）", source_url=page, url=page,
            image=e.get("header_image") or e.get("large_capsule_image"),
            price_text="免费领取" if free else f"¥{final / 100:.2f}",
            price_value=0 if free else final / 100, currency="CNY",
            original_price_text=(f"原价 ¥{original / 100:.2f}" if original else None),
            baseline=f"Steam 官方特惠：-{discount}%，以商店页面实时价格为准",
            verification="verified",
            verification_note="已核实：Steam 官方接口特惠价，截止时间接口未公布，下单前在商店页确认。",
            quality=75, tags=["Steam", f"-{discount}%"],
            conditions={"need_bundle": False, "need_membership": False,
                        "need_payment": None, "note": "需要 Steam 账号，国区价格"},
        ))
    return items


# ---------------------------------------------------------------- OpenRouter 免费模型（官方接口）
def fetch_openrouter():
    _, data = http_json("https://openrouter.ai/api/v1/models")
    items = []
    for m in data.get("data") or []:
        pricing = m.get("pricing") or {}
        is_free = m.get("id", "").endswith(":free") or (
            pricing.get("prompt") == "0" and pricing.get("completion") == "0")
        if not is_free:
            continue
        name = (m.get("name") or m.get("id") or "").strip()
        page = f"https://openrouter.ai/{m['id']}"
        items.append(base_item(
            id=make_id("openrouter", m["id"]), title=f"{name} 免费模型",
            category="ai", obtain="free",
            source="OpenRouter（官方接口）", source_url=page, url=page,
            price_text="免费（官方接口标价 0）", price_value=0, currency="USD",
            baseline="官方接口显示该模型 prompt/completion 价格为 0；免费额度与限速以官方页面为准",
            verification="verified",
            verification_note="已核实：OpenRouter 官方模型接口标价为 0。需要注册账号领取 API Key，免费层有速率限制，额度口径以官方为准，不把理论上限当到账。",
            quality=65, tags=["OpenRouter", "免费模型", "API"],
            conditions={"need_bundle": False, "need_membership": True,
                        "need_payment": None, "note": "需注册 OpenRouter 账号获取 API Key，免费层限速"},
        ))
        if len(items) >= 6:  # 免费模型很多，只留 6 条避免真福利精选被刷屏
            break
    return items


# ---------------------------------------------------------------- LINUX DO 福利羊毛（经 Jina Reader）
def fetch_linuxdo():
    # linux.do 直连 RSS 被 Cloudflare 拦，PerkRadar/deal-radar 的做法是经
    # Jina Reader 转发；该通道也可能要求 key，被拦时如实标状态。
    url = "https://r.jina.ai/https://linux.do/c/welfare/36.rss"
    req = urllib.request.Request(url, headers={"User-Agent": UA, "X-Return-Format": "html"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        body = resp.read()
    # Jina 返回的可能是 RSS 原文或 HTML，两种都试着解析
    try:
        root = ET.fromstring(body)
        entries = root.findall(".//item")
        pairs = [((i.findtext("title") or "").strip(), (i.findtext("link") or "").strip())
                 for i in entries]
    except ET.ParseError:
        text = body.decode("utf-8", "replace")
        pairs = [(strip_html(t), href) for href, t in
                 re.findall(r'<a[^>]+href="(https://linux\.do/t/[^"]+)"[^>]*>(.*?)</a>', text, re.S)]
    items, seen = [], set()
    for title, link in pairs:
        if not title or not link or link in seen:
            continue
        seen.add(link)
        category, obtain = classify_text(title, "", "ai")
        items.append(base_item(
            id=make_id("linuxdo", link), title=title, category=category, obtain=obtain,
            source="LINUX DO 福利羊毛（社区线报）", source_url=link, url=link,
            price_text="见原文", baseline="待核实：社区线报，未核对官方活动页",
            verification="unverified",
            verification_note="待核实：LINUX DO 社区线报，领取前核对官方活动页的额度、有效期与条件；注册送/邀请送/签到额度分开看，不把理论上限当到账。",
            quality=55, tags=["LINUX DO"],
            conditions={"need_bundle": None, "need_membership": None,
                        "need_payment": None, "note": "条件见原文，部分内容需登录查看"},
        ))
        if len(items) >= 20:
            break
    if not items:
        raise ValueError("LINUX DO 通道返回但未解析到条目")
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
    t = re.sub(r"^.*?\(game[^)]*\)\s*-\s*", "", t)  # LootScraper 平台前缀
    t = re.sub(r"giveaway|免费领取|限时免费|限免|免费模型", " ", t)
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
         "官方接口，每天早上 8 点刷新", fetch_epic),
        ("steam", "Steam 商店特惠（官方）", "https://store.steampowered.com/specials",
         "官方接口，每天早上 8 点刷新", fetch_steam),
        ("openrouter", "OpenRouter 免费模型（官方接口）", "https://openrouter.ai/models",
         "官方接口，每天早上 8 点刷新", fetch_openrouter),
        ("gamerpower", "GamerPower（聚合线报）", "https://www.gamerpower.com/",
         "聚合接口，每天早上 8 点刷新", fetch_gamerpower),
        ("lootscraper", "LootScraper 多平台限免（聚合 RSS）", "https://feed.eikowagenknecht.com/lootscraper.xml",
         "聚合 RSS，每天早上 8 点刷新",
         lambda: rss_source("https://feed.eikowagenknecht.com/lootscraper.xml",
                            source_name="LootScraper（聚合线报）", default_category="game",
                            limit=20, quality=58, default_obtain="free",
                            baseline="待核实：多平台限免聚合，领取前到对应商店官方页面确认",
                            note="待核实：LootScraper 聚合线报（Epic/Steam/GOG/Humble/Prime 等），领取前到目标商店确认仍可免费领取及地区限制。")),
        ("slickdeals", "Slickdeals 海外好价（线报 RSS）", "https://slickdeals.net/",
         "RSS，每天早上 8 点刷新",
         lambda: rss_source("https://feeds.feedburner.com/SlickdealsnetFP",
                            source_name="Slickdeals（海外线报）", default_category="shopping",
                            limit=25, quality=55, price_currency="USD", default_obtain="paid",
                            baseline="待核实：海外线报标价，未核对商家页面与转运/税费成本")),
        ("bensbargains", "Ben's Bargains 海外好价（线报 RSS）", "https://bensbargains.com/",
         "RSS，每天早上 8 点刷新",
         lambda: rss_source("https://bensbargains.com/rss/",
                            source_name="Ben's Bargains（海外线报）", default_category="shopping",
                            limit=15, quality=50, price_currency="USD", default_obtain="paid",
                            baseline="待核实：海外线报标价，未核对商家页面与转运/税费成本")),
        ("v2ex", "V2EX 优惠信息（社区线报）", "https://www.v2ex.com/go/deals",
         "社区节点，每天早上 8 点刷新", fetch_v2ex),
        ("v2ex-promo", "V2EX 推广（社区线报）", "https://www.v2ex.com/go/promotions",
         "社区 Atom，每天早上 8 点刷新",
         lambda: rss_source("https://www.v2ex.com/feed/promotions.xml",
                            source_name="V2EX 推广（社区线报）", default_category="software",
                            limit=15, quality=35,
                            baseline="待核实：推广帖，商家自荐，价格与额度口径未核对",
                            note="待核实：推广帖多为商家自荐（含中转/公益站类），注册送/邀请送/签到额度分开看，不把理论上限当到账，付款前务必核对。")),
        ("nodeseek", "NodeSeek（社区线报）", "https://www.nodeseek.com/",
         "RSS，每天早上 8 点刷新",
         lambda: rss_source("https://rss.nodeseek.com/",
                            source_name="NodeSeek（社区线报）", default_category="software",
                            limit=15, quality=40, deal_filter=True)),
        ("linuxdo", "LINUX DO 福利羊毛（社区线报）", "https://linux.do/c/welfare/36",
         "经 Jina Reader 转发，每天早上 8 点刷新", fetch_linuxdo),
        ("iplaysoft", "异次元软件世界（线报 RSS）", "https://www.iplaysoft.com/",
         "RSS，每天早上 8 点刷新",
         lambda: rss_source("https://www.iplaysoft.com/feed",
                            source_name="异次元软件世界（线报）", default_category="software",
                            limit=20, quality=52, deal_filter=True)),
        ("appinn", "小众软件（线报 RSS）", "https://www.appinn.com/",
         "RSS，每天早上 8 点刷新",
         lambda: rss_source("https://www.appinn.com/feed/",
                            source_name="小众软件（线报）", default_category="software",
                            limit=10, quality=50, deal_filter=True)),
        ("ghxi", "果核剥壳（线报 RSS）", "https://www.ghxi.com/",
         "RSS，每天早上 8 点刷新",
         lambda: rss_source("https://www.ghxi.com/feed",
                            source_name="果核剥壳（线报）", default_category="software",
                            limit=10, quality=42, deal_filter=True)),
        ("gotd", "Giveaway of the Day 软件限免（线报 RSS）", "https://www.giveawayoftheday.com/",
         "RSS，每天早上 8 点刷新",
         lambda: rss_source("https://www.giveawayoftheday.com/feed/",
                            source_name="Giveaway of the Day（线报）", default_category="software",
                            limit=5, quality=48, default_obtain="free", max_age_days=3,
                            baseline="待核实：限时免费授权，过期恢复原价，授权期限以原文为准")),
        ("sharewareonsale", "SharewareOnSale 软件优惠（线报 RSS）", "https://sharewareonsale.com/",
         "RSS，每天早上 8 点刷新",
         lambda: rss_source("https://sharewareonsale.com/feed",
                            source_name="SharewareOnSale（线报）", default_category="software",
                            limit=10, quality=45, price_currency="USD")),
        ("lowendtalk", "LowEndTalk VPS 优惠（线报 RSS）", "https://lowendtalk.com/categories/offers",
         "RSS，每天早上 8 点刷新",
         lambda: rss_source("https://lowendtalk.com/categories/offers/feed.rss",
                            source_name="LowEndTalk（线报）", default_category="software",
                            limit=10, quality=40, default_obtain="paid", price_currency="USD",
                            baseline="待核实：VPS 商家自荐帖，库存与续费价以原文回帖和商家页为准")),
        ("keylol", "其乐 Keylol 游戏折扣（社区 RSS）", "https://keylol.com/",
         "RSS，每天早上 8 点刷新",
         lambda: rss_source("https://keylol.com/forum.php?mod=rss",
                            source_name="其乐 Keylol（社区线报）", default_category="game",
                            limit=10, quality=45, deal_filter=True)),
        ("slickdeals-vpn", "Slickdeals VPN 好价（线报 RSS）", "https://slickdeals.net/",
         "RSS，每天早上 8 点刷新",
         lambda: rss_source("https://slickdeals.net/newsearch.php?q=vpn&searcharea=deals&searchin=first&rss=1",
                            source_name="Slickdeals VPN（海外线报）", default_category="vpn",
                            limit=15, quality=55, price_currency="USD", default_obtain="paid",
                            require_title_words=VPN_WORDS, force_category="vpn",
                            exclude_title_words=["router", "路由器", "antivirus", "norton", "eset"],
                            baseline="待核实：海外线报标价，未核对商家页面；VPN 订阅注意首期价与续费价区别",
                            note="待核实：Slickdeals 海外线报，标价多为首期优惠价，续费价、地区限制与退款政策下单前在商家官方页面核对。")),
        ("stacksocial-vpn", "StackSocial VPN 优惠（线报 RSS）", "https://www.stacksocial.com/",
         "RSS，每天早上 8 点刷新",
         lambda: rss_source("https://www.stacksocial.com/feed",
                            source_name="StackSocial（海外线报）", default_category="vpn",
                            limit=10, quality=45, price_currency="USD", default_obtain="paid",
                            require_title_words=VPN_WORDS, force_category="vpn",
                            baseline="待核实：StackSocial 标价，未核对原价与授权期限",
                            note="待核实：StackSocial 终身/长期授权类 VPN 优惠，授权期限、设备数与商家存续风险下单前核对。")),
        ("lowendbox-vpn", "LowEndBox VPN/VPS 优惠（线报 RSS）", "https://lowendbox.com/",
         "RSS，每天早上 8 点刷新",
         lambda: rss_source("https://lowendbox.com/feed/",
                            source_name="LowEndBox（线报）", default_category="vpn",
                            limit=10, quality=40, price_currency="USD", default_obtain="paid",
                            require_title_words=VPN_WORDS, force_category="vpn",
                            baseline="待核实：商家自荐帖，库存与续费价以原文和商家页为准")),
        ("reddit-vpndeals", "Reddit r/VPNDeals（社区线报）", "https://www.reddit.com/r/VPNDeals/",
         "RSS，每天早上 8 点刷新",
         lambda: rss_source("https://www.reddit.com/r/VPNDeals/.rss",
                            source_name="Reddit r/VPNDeals（社区线报）", default_category="vpn",
                            limit=15, quality=45, force_category="vpn",
                            baseline="待核实：社区线报，未核对商家页面")),
        ("openai-news", "OpenAI 官方博客（价格/额度公告）", "https://openai.com/news/",
         "官方 RSS，每天早上 8 点刷新",
         lambda: rss_source("https://openai.com/news/rss.xml",
                            source_name="OpenAI 官方博客", default_category="ai",
                            limit=5, quality=70, max_age_days=120,
                            require_title_words=AI_PRICE_WORDS, force_category="ai",
                            baseline="官方公告：ChatGPT/Codex 价格、订阅与额度口径以原文和官方定价页为准",
                            note="官方公告：行动前打开原文核对价格、额度与生效时间；个人额度重置时间登录后在用量页查看。")),
        ("google-ai-blog", "Google AI 官方博客（价格/额度公告）", "https://blog.google/technology/ai/",
         "官方 RSS，每天早上 8 点刷新",
         lambda: rss_source("https://blog.google/technology/ai/rss/",
                            source_name="Google AI 官方博客", default_category="ai",
                            limit=5, quality=70, max_age_days=120,
                            require_title_words=AI_PRICE_WORDS, force_category="ai",
                            baseline="官方公告：Gemini/Google AI 订阅价与限额口径以原文和官方定价页为准",
                            note="官方公告：行动前打开原文核对价格、额度与生效时间；个人限额重置以 Gemini 设置里的用量页为准。")),
        ("deepmind-blog", "DeepMind 官方博客（价格/额度公告）", "https://deepmind.google/blog/",
         "官方 RSS，每天早上 8 点刷新",
         lambda: rss_source("https://deepmind.google/blog/rss.xml",
                            source_name="DeepMind 官方博客", default_category="ai",
                            limit=5, quality=65, max_age_days=120,
                            require_title_words=AI_PRICE_WORDS, force_category="ai",
                            baseline="官方公告：Gemini 价格与额度口径以原文和官方定价页为准",
                            note="官方公告：行动前打开原文核对价格、额度与生效时间。")),
        ("claude-blog", "Claude 官方博客（价格/额度公告）", "https://claude.com/blog",
         "官方 RSS，每天早上 8 点刷新",
         lambda: rss_source("https://claude.com/blog/rss.xml",
                            source_name="Claude 官方博客", default_category="ai",
                            limit=5, quality=70, max_age_days=120,
                            require_title_words=AI_PRICE_WORDS, force_category="ai",
                            baseline="官方公告：Claude 订阅价、限额与重置规则以原文和官方定价/限额页为准",
                            note="官方公告：行动前打开原文核对价格、额度与生效时间；个人重置时间在 Claude 设置的用量页查看。")),
    ]
    for feed in config.get("rss_feeds", []):
        if feed.get("enabled"):
            fetchers.append((feed["id"], feed.get("name", feed["id"]), feed["url"],
                             "RSS，每天早上 8 点刷新", lambda f=feed: fetch_rss(f)))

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
