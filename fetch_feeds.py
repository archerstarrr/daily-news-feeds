#!/usr/bin/env python3
"""抓取 feeds.yaml 里各媒体的官方 RSS，汇总过去 48 小时的条目。

输出（都在 data/ 下）：
  items.json   过去 48 小时全部条目（按发布时间倒序），每次运行累积合并、按链接去重
  latest.md    过去 24 小时的条目，按地区和媒体分组，方便直接阅读
  status.json  每个源这次抓取的结果（成功/失败、条数、错误信息、最近一次成功时间）

只读 RSS（标题、链接、摘要、时间），不抓网页正文。
"""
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


def ts(item):
    return item.get("published") or item.get("first_seen")


def main():
    DATA.mkdir(exist_ok=True)
    feeds = yaml.safe_load((ROOT / "feeds.yaml").read_text(encoding="utf-8"))["feeds"]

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

    (DATA / "items.json").write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8")
    ok_n = sum(s["ok"] for s in status)
    (DATA / "status.json").write_text(json.dumps({
        "updated": now.isoformat(), "feeds_ok": ok_n, "feeds_total": len(status),
        "items_48h": len(kept), "feeds": status,
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    # latest.md：过去 24 小时，按地区 → 媒体分组
    cut24 = now - dt.timedelta(hours=LATEST_HOURS)
    recent = [it for it in kept if dt.datetime.fromisoformat(ts(it)) >= cut24]
    lines = [f"# 过去 24 小时 RSS 汇总",
             f"更新：{now.astimezone(TORONTO):%Y-%m-%d %H:%M}（多伦多，按 UTC-5 显示）· 共 {len(recent)} 条 · "
             f"源 {ok_n}/{len(status)} 正常", ""]
    for region in ["加拿大", "美国", "中国", "欧洲", "日韩"]:
        group = [it for it in recent if it["region"] == region]
        if not group:
            continue
        lines.append(f"## {region}（{len(group)}）")
        for src in sorted({it["source"] for it in group}):
            lines.append(f"### {src}")
            for it in [x for x in group if x["source"] == src]:
                t = dt.datetime.fromisoformat(ts(it)).astimezone(TORONTO)
                lines.append(f"- {t:%m-%d %H:%M} [{it['title']}]({it['link']})")
                if it["summary"]:
                    lines.append(f"  {it['summary']}")
        lines.append("")
    failed = [s for s in status if not s["ok"]]
    if failed:
        lines.append("## 本次没抓到的源")
        for s in failed:
            lines.append(f"- {s['source']} · {s['url']} · {s['error']}")
    (DATA / "latest.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"源 {ok_n}/{len(status)} 正常；48 小时 {len(kept)} 条；24 小时 {len(recent)} 条")
    for s in failed:
        print(f"  失败: {s['source']} {s['url']} -> {s['error']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
