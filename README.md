# daily-news-feeds

给「每日十条精选新闻」用的 RSS 汇总。GitHub Actions 定时（每 15 分钟安排一次）读名单内主流媒体的**官方 RSS**（只读标题、链接、摘要和发布时间，不抓网页正文），把过去 48 小时的条目存进 **`data` 分支**的 `data/` 目录。

## 文件

- `feeds.yaml`：RSS 源清单（媒体、地区、地址）。增删源只改这里。
- `fetch_feeds.py`：抓取和汇总程序。
- `.github/workflows/fetch.yml`：每 15 分钟安排一次自动运行（GitHub 定时不保证准时，常被推迟或跳过，所以安排得密一些），也可以在 Actions 页面手动运行（Run workflow）。
数据只放在 `data` 分支，每次运行用一个全新提交覆盖它，不保留历史，所以仓库不会随时间变大。读取方法：`git clone --depth 1 --branch data https://github.com/archerstarrr/daily-news-feeds`，或直接打开 `https://raw.githubusercontent.com/archerstarrr/daily-news-feeds/data/data/latest.md`。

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

## 枫下生活（听花看云的加拿大生活政策系列）

和每日新闻分开跑，互不影响：

- `feeds_maple.yaml`：源清单。以政府官网为主（联邦各部门、加拿大央行、安省政府新闻室），另加两家本地媒体当线索；还有 `topics` 关键词表，用来给条目标主题。
- `.github/workflows/fetch_maple.yml`：每天 10:23 UTC（多伦多 05:23，冬令时）跑一次；改了清单或程序会马上再跑一次；也可以在 Actions 页面手动运行。
- 数据只放在 **`maple-data` 分支**的 `data_maple/` 目录，同样每次覆盖、不留历史：
  - `items.json`：过去 10 天全部条目，命中关键词的带 `tags`。
  - `latest.md`：最近 7 天，按「联邦 / 安省 / 多伦多和 GTA / 本地媒体」分组，命中关键词的标【主题】。直接打开 `https://raw.githubusercontent.com/archerstarrr/daily-news-feeds/maple-data/data_maple/latest.md`。
  - `status.json`：每个源这次抓到没有。

清单只是候选：每周选题时仍要打开官方原文核对数字和日期。

没有官方 RSS、由每周选题任务用网页搜索补充的来源：多伦多市政府新闻稿（toronto.ca/news）、约克区、皮尔区、荷顿区、达勒姆区的新闻稿、总理府（pm.gc.ca）、加拿大房贷和住房公司（CMHC），以及 GTA 各市政府（按选题逐个查，网址见城市月历规划文档的 19 市清单）。统计局的源能抓但更新很少（最新一条是 9 月），统计数据发布以 The Daily 官网为准。
