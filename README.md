# daily-news-feeds

给「每日十条精选新闻」用的 RSS 汇总。GitHub Actions 每小时读一次名单内主流媒体的**官方 RSS**（只读标题、链接、摘要和发布时间，不抓网页正文），把过去 48 小时的条目存进 `data/`。

## 文件

- `feeds.yaml`：RSS 源清单（媒体、地区、地址）。增删源只改这里。
- `fetch_feeds.py`：抓取和汇总程序。
- `.github/workflows/fetch.yml`：每小时第 17 分钟（UTC）自动运行，也可以在 Actions 页面手动运行（Run workflow）。
- `data/items.json`：过去 48 小时全部条目，按时间倒序。
- `data/latest.md`：过去 24 小时的条目，按地区和媒体分组，可直接阅读。
- `data/status.json`：每个源这次抓到没有、多少条、出错原因、最近一次成功时间。

## 没有官方 RSS 的媒体

以下媒体没有可用的官方 RSS（没有、失效、停更或拒绝程序访问），由每日任务用网页搜索补充。AP、CP、AFP 的通稿也常出现在其他媒体的源里。

- 加拿大：加拿大通讯社、National Post、Financial Post
- 美国：AP、Reuters、WSJ、USA Today
- 中国：新华社、人民日报、中国日报、光明日报、经济日报、环球时报、澎湃新闻、财新、第一财经、21世纪经济报道
- 欧洲：Reuters、AFP
- 日韩：NHK、共同社
