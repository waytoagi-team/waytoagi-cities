# WaytoAGI 城市站

总部维护 `hq-site/`，从数据生成 `hq/`。站点构建再合入 `kit/`、隐私政策等文件，产物为 `dist/`。城市页路径、人物链接和主站读取的 HTML 保持稳定。

## 构建与检查

在仓库根目录运行。生成器和检查脚本仅用 Python 标准库，持续集成使用 Python 3.12、Node 版本见 `.nvmrc`。

```sh
python3 -B hq-site/scripts/test_organizers.py
python3 hq-site/scripts/build.py
python3 hq-site/scripts/check_dist.py
npm run build
python3 -m http.server 8173 --bind 127.0.0.1 --directory dist
```

打开 [本地预览](http://127.0.0.1:8173/)。也可直接打开 `dist/index.html` 查看静态内容。只有 HTTP 或 HTTPS 预览会查询活动平台。PR 检查还会安装锁定依赖，并用 `CHECK_ALL_CITIES=1 npm run build` 验证未启用的城市示例。提交前同时检查源码和生成结果，避免只改 `hq/`。

| 入口 | 主要功能 |
|---|---|
| `/` | 搜城市、当期回顾与作品、会场署名、同城榜、历届、组织者和加入社区 |
| `/all/` | 按城市名、拼音、地区、当期参与和可进群状态筛选 |
| `/<slug>/` | 进群或登记、当前会场与近期活动、正式组织者、本城活动与历届参与 |
| `/organizers/` | 全国一份名单，近期办活动者在前。可按本期或城市组织者筛选，按城市、拼音或称呼查找 |
| `/rules/`、`/join/` | 试行规则、活动分级自查，以及申请、登记、报备和成果表单 |

## 更新切磋大会

1. 把上一期 `data/current_edition.json` 原样归档为 `data/archive/YYYY-MM.json`，在 `data/editions.json` 对应项添加 `archive` 月份。保留上一期授权公开的署名及图片。
2. 更新 `current_edition.json` 的期号、实际日期、主题、作品、回顾、活动专题及核对日。每个会场单独一行，写公开活动链接。多会场要填会场名；同城同一期只计一城。无公开署名但有现场依据的会场填空数组及 `evidence`。不从志愿者栏、报名表或筹备名单补人。
3. 联动日期另排的场次放入 `additional`。活动结束并核实后移入 `venues`，另排场次在会场上填写实际 `date`。更新本期及历届的城市、场次、核对日。延后场次不提前计入实绩。
4. 在 `editions.json` 末尾填写本期 `no`、`date`（年月）、`theme`、`n`（已收录的城市数）、`venues_count`、`cities`、`gallery`、`recap`、`as_of`，并设置 `coverage` 为 `recorded`。已核实的新城市同时加入 `cities.json`，原有短地址不改名。
5. 按需更新 `site.json` 的 `next_edition`，仅使用公开链接。按北京时间过期后自动收起。时区明确的截稿时间使用带 `+08:00` 的时间戳。
6. 已获准公开的现场原图放在 `assets/photos/YYYYMM/`，使用 WebP，每张不超过 1 MB。填写 `city`、`file`、`caption`、`width`、`height`、`source` 和 `sha256`，保留摄影署名。第 30 期原图取自[全国现场回顾](https://www.waytoagi.com/p/qiecuo-1227/)，构建按源文件摘要核验。

## 数据与顺序

- **城市**　`cities.json` 的 `name` 和 `slug` 是稳定标识。`events_city` 处理活动平台异名，`search_aliases` 补充地名检索。近期活动使用 `wta.events.list`。超时或离线时保留活动平台直达链接。
- **组织者**　`organizers` 仅写已确认的长期公示名单。新增者追加在数组末尾，避免改变既有人物地址 `#p-<slug>-<原序号>`。不要为了调整展示顺序重排源数组。`aliases` 仅填已确认的别名，完整称呼匹配，不做姓名包含匹配。人物形象放 `assets/people/`，限经本人确认、可公开使用的图片，建议 4∶5，2 MB 以内。
- **展示范围**　首页、全国名单和城市页统一展示城市组织者与本期已公示的会场组织者。按本城完整称呼与已确认别名去重。仅有本期署名的伙伴标「本期会场组织者」，换期后保留在历届记录中。单场署名不改变城市组织者身份、统计或联络授权。点位卡片和「有组织者」筛选仅使用城市公示名单。
- **活动排序**　按本人最近一次已收录的本城活动日期倒序。读本期和归档会场的署名、本城活动中的组织者，以及个人历史记录中能对应的期号。旧记录只有月份时排在该月有明确日期的记录之后。跨城同日按城市短地址，同场按署名顺序，其余并列项沿用原顺序。未举办的排期、合作社区、城市总场次、外地同名和入驻时间不改变顺序。全国名单不按大区分组。
- **活动**　`events.json` 只登记符合收录要求的已办活动。签到为人次。往期原始汇总与有逐城资料的城市数可能不同。历届名单按已知城市显示，峰值沿用公布口径。`legacy.json` 保留 1024 历史签到，广州、佛山为联合会场。
- **进群**　只在确认扫码有效、群名正确后填写 `group_qr` 原图文件名和 `group_qr_updated` 核验日期。原图放在 `assets/qr/`。不公开登录码、临时群码、二维码背后的个人联系方式或报名名单。无有效码时走登记表。构建会排除未配置的群码，并检查重名文件内容及核验日期；真实扫码仍以人工验证为准。
- **规则与表单**　入口取 `site.json`。规则正文与活动分级位于 `scripts/build.py` 的 `page_rules()` 和 `src/site.js`，两处同步核对。活动成果提交与会场署名分开维护。

## 首页交互

- **找同城**　选择器覆盖全部城市，支持键盘、鼠标和触屏。筛选按城市去重，「本期」依据本期会场，「有组织者」依据城市公示名单。资料卡和城市页使用相同的活动记录和组织者顺序。
- **点位**　`data/city_points.json` 以城市短地址为键。相对位置参考[官网切磋大会](https://www.waytoagi.com/)的城市示意图，另补金华、南宁、日照。`x`、`y` 为距左上角的百分比，表示相对分布，不能用于会场导航。`wide`、`compact` 是宽窄布局的标注方向，可选 `l/r/t/b`。未配置点位的城市自动保留文字入口。
- **历届**　按年份、主题、期号或城市检索。城市页的历届链接可直接打开指定期次。更换当期后检查首页与城市页之间的跳转、手机点选、照片滑动、键盘搜索和减少动态效果。

## 官网兼容

[WaytoAGI 主站](https://www.waytoagi.com/) 读取首页和全部城市页。首页保留一个 `script[data-city-map]`，`.stats > div` 中的数字与统计标签，`.cr .cr-city a` 中的城市相对链接及 `.cr-names li` 中的本场公开署名。无署名会场不插入占位人名。全部城市页保留 `a.city-card[data-city][data-region]`、`../<slug>/index.html` 以及场次与起始年月格式。

色板、导航高度、字号和断点在 `src/site.css`。昼夜切换读取本机时钟，记住手动选择。两份官方标识的来源和校验见 [Logo 说明](assets/logo/README.md)。首页动态彩带使用本地数据和画布，支持暂停、减少动态效果和离屏停止。正文和导航始终由静态 HTML 提供。

展示字体取自官网 [Archivo](https://www.waytoagi.com/home-preview/fonts/latin.woff2) 和 [Noto Sans SC](https://www.waytoagi.com/home-preview/fonts/han.woff2) 的页面子集。`cities.woff2` 是 [Noto Sans SC](https://github.com/google/fonts/tree/main/ofl/notosanssc) 同版本 900 字重的补充字形。授权文本随字体保留。后续新字缺失时可由系统中文字体回退，无需在日常构建时下载字体。
