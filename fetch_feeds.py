#!/usr/bin/env python3
"""抓取 feeds.yaml 里各媒体的官方 RSS，汇总过去 48 小时的条目。

输出（都在 data/ 下）：
  items.json   过去 48 小时全部条目（按发布时间倒序），每次运行累积合并、按链接去重
  latest.md    过去 24 小时的条目，按地区和媒体分组，方便直接阅读
  status.json  每个源这次抓取的结果（成功/失败、条数、错误信息、最近一次成功时间）

只读 RSS（标题、链接、摘要、时间），不抓网页正文。

默认读 feeds.yaml、写 data/（每日新闻用）。别的清单用参数指定，例如枫下生活：
  python fetch_feeds.py --feeds feeds_maple.yaml --data data_maple --keep-hours 240 --latest-hours 168
清单文件里可以另写 title（latest.md 的标题）、regions（分组顺序）、topics（关键词标签，
命中的条目在 latest.md 里标出主题，并在 items.json 里写 tags）。
"""
import argparse
import datetime as dt
import html
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import feedparser
import requests
import yaml

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
KEEP_HOURS = 48
LATEST_HOURS = 24
REGIONS = ["加拿大", "美国", "中国", "欧洲", "日韩"]
TITLE = None
TOPICS = {}
SUMMARY_MAX = 400
UA = "daily-news-feeds/1.0 (RSS reader; +https://github.com/archerstarrr/daily-news-feeds)"
TORONTO = dt.timezone(dt.timedelta(hours=-5))  # 仅用于 latest.md 的显示

now = dt.datetime.now(dt.timezone.utc)


def clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:SUMMARY_MAX] + ("…" if len(text) > SUMMARY_MAX else "")


def entry_time(e):
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        t = e.get(key)
        if t:
            try:
                return dt.datetime(*t[:6], tzinfo=dt.timezone.utc)
            except (TypeError, ValueError):
                pass
    return None


def fetch(feed):
    url = feed["url"]
    result = {"source": feed["source"], "region": feed["region"], "url": url}
    try:
        r = requests.get(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, */*"},
                         timeout=25)
        result["http"] = r.status_code
        if r.status_code != 200:
            result.update(ok=False, error=f"HTTP {r.status_code}", items=[])
            return result
        parsed = feedparser.parse(r.content)
        items = []
        for e in parsed.entries:
            link = (e.get("link") or "").strip()
            title = clean(e.get("title", ""))
            if not link or not title:
                continue
            t = entry_time(e)
            items.append({
                "source": feed["source"],
                "region": feed["region"],
                "title": title,
                "link": link,
                "summary": clean(e.get("summary") or e.get("description") or ""),
                "published": t.isoformat() if t else None,
                "first_seen": now.isoformat(),
                "feed": url,
            })
        if not items:
            err = str(parsed.get("bozo_exception") or "没有条目")
            result.update(ok=False, error=err[:200], items=[])
        else:
            result.update(ok=True, error=None, items=items)
    except Exception as ex:  # 网络错误、超时等
        result.update(ok=False, error=f"{type(ex).__name__}: {str(ex)[:200]}", items=[])
    return result


def _pat(word):
    """关键词按整词匹配（不区分大小写）；末尾带 * 的按前缀匹配，如 afford* 命中 affordable。"""
    w = word.lower()
    if w.endswith("*"):
        return re.compile(r"\b" + re.escape(w[:-1]))
    return re.compile(r"\b" + re.escape(w) + r"\b")


def tag(item):
    text = (item["title"] + " " + item["summary"]).lower()
    return [name for name, pats in TOPICS.items() if any(p.search(text) for p in pats)]


def ts(item):
    return item.get("published") or item.get("first_seen")


def main():
    global DATA, KEEP_HOURS, LATEST_HOURS, REGIONS, TITLE, TOPICS
    ap = argparse.ArgumentParser()
    ap.add_argument("--feeds", default="feeds.yaml")
    ap.add_argument("--data", default="data")
    ap.add_argument("--keep-hours", type=int, default=KEEP_HOURS)
    ap.add_argument("--latest-hours", type=int, default=LATEST_HOURS)
    args = ap.parse_args()
    DATA, KEEP_HOURS, LATEST_HOURS = ROOT / args.data, args.keep_hours, args.latest_hours
    DATA.mkdir(exist_ok=True)
    conf = yaml.safe_load((ROOT / args.feeds).read_text(encoding="utf-8"))
    feeds = conf["feeds"]
    REGIONS = conf.get("regions") or REGIONS
    TITLE = conf.get("title")
    TOPICS = {name: [_pat(w) for w in words] for name, words in (conf.get("topics") or {}).items()}

    old_items, old_status = {}, {}
    if (DATA / "items.json").exists():
        for it in json.loads((DATA / "items.json").read_text(encoding="utf-8")):
            old_items[it["link"]] = it
    if (DATA / "status.json").exists():
        for s in json.loads((DATA / "status.json").read_text(encoding="utf-8")).get("feeds", []):
            old_status[s["url"]] = s

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(fetch, feeds))

    merged = dict(old_items)
    status = []
    for res in results:
        for it in res["items"]:
            if it["link"] in merged:
                it["first_seen"] = merged[it["link"]].get("first_seen", it["first_seen"])
            merged[it["link"]] = it
        prev = old_status.get(res["url"], {})
        status.append({
            "source": res["source"], "region": res["region"], "url": res["url"],
            "ok": res["ok"], "http": res.get("http"), "count": len(res["items"]),
            "error": res["error"],
            "newest": max((i["published"] for i in res["items"] if i["published"]), default=None),
            "last_ok": now.isoformat() if res["ok"] else prev.get("last_ok"),
        })

    cutoff = now - dt.timedelta(hours=KEEP_HOURS)
    kept = []
    for it in merged.values():
        try:
            t = dt.datetime.fromisoformat(ts(it))
        except (TypeError, ValueError):
            continue
        if t > now + dt.timedelta(hours=2):  # 时间写错到未来的，按首次看到时间算
            t = dt.datetime.fromisoformat(it["first_seen"])
        if t >= cutoff:
            kept.append(it)
    kept.sort(key=ts, reverse=True)
    if TOPICS:
        for it in kept:
            it["tags"] = tag(it)

    (DATA / "items.json").write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8")
    ok_n = sum(s["ok"] for s in status)
    (DATA / "status.json").write_text(json.dumps({
        "updated": now.isoformat(), "feeds_ok": ok_n, "feeds_total": len(status),
        "items_48h": len(kept), "keep_hours": KEEP_HOURS, "feeds": status,
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    # latest.md：过去 24 小时，按地区 → 媒体分组
    cut24 = now - dt.timedelta(hours=LATEST_HOURS)
    recent = [it for it in kept if dt.datetime.fromisoformat(ts(it)) >= cut24]
    lines = [f"# {TITLE or f'过去 {LATEST_HOURS} 小时 RSS 汇总'}",
             f"更新：{now.astimezone(TORONTO):%Y-%m-%d %H:%M}（多伦多，按 UTC-5 显示）· 共 {len(recent)} 条 · "
             f"源 {ok_n}/{len(status)} 正常", ""]
    if TOPICS:
        hit = sum(1 for it in recent if it.get("tags"))
        lines += [f"标了【主题】的 {hit} 条命中关键词，优先看；没标的也扫一眼标题。", ""]
    for region in REGIONS:
        group = [it for it in recent if it["region"] == region]
        if not group:
            continue
        lines.append(f"## {region}（{len(group)}）")
        for src in sorted({it["source"] for it in group}):
            lines.append(f"### {src}")
            for it in [x for x in group if x["source"] == src]:
                t = dt.datetime.fromisoformat(ts(it)).astimezone(TORONTO)
                mark = f"【{'·'.join(it['tags'])}】" if it.get("tags") else ""
                lines.append(f"- {t:%m-%d %H:%M} {mark}[{it['title']}]({it['link']})")
                if it["summary"]:
                    lines.append(f"  {it['summary']}")
        lines.append("")
    failed = [s for s in status if not s["ok"]]
    if failed:
        lines.append("## 本次没抓到的源")
        for s in failed:
            lines.append(f"- {s['source']} · {s['url']} · {s['error']}")
    (DATA / "latest.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"源 {ok_n}/{len(status)} 正常；{KEEP_HOURS} 小时 {len(kept)} 条；{LATEST_HOURS} 小时 {len(recent)} 条")
    for s in failed:
        print(f"  失败: {s['source']} {s['url']} -> {s['error']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
