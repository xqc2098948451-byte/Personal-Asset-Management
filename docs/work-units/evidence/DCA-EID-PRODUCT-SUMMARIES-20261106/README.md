# EID 基金产品资料概要全量核对（2026-11-06）

唯一官方网站入口为 `http://eid.csrc.gov.cn/fund/disclose/index.html`。本目录不使用基金公司站点、销售平台费用页或其他官方站点作兜底。

本次范围为 `fee_codes()` 的全部58个人民币份额，对应26个父目录；查询 `FA010080`，公开日期窗口为2025-11-05至2026-11-06，共149条元数据。每页20条，目录按服务器总数完整核对。保留86份PDF（36,408,265字节），包括美元、其他份额及已排除的旧版资料作为选择证据。58个准确份额均找到了窗口内最新、可识别的人民币原件；不会因无法识别的新原件回退旧费率。

57个份额具有可展示的基金运作综合费率。021707的2026-08-12概要表中印刷0.29%，但紧接注明“本基金暂未披露过年度报告，暂无综合费率测算”，因此 `comprehensive_rate=null`、`disclosed_comprehensive_rate="0.29"`，原因是 `EID_COMPREHENSIVE_NOT_MEASURED`。其标题发布日为8月12日，信息截至日为8月11日，两个日期独立保存。

52个份额具有可执行的普通个人申购档位：26个明确零费声明及26个普通分档表。012752、014978、016533、019737、021838、023422的最新概要只有赎回表，没有明确申购零费声明；其申购档位保持空列表，原因 `EID_SUMMARY_PURCHASE_NOT_EXPLICIT`，不据C/I/D类别、赎回0费或表格缺项推断申购0费。法律费用完整原文仍在PDF、提取文本和 `legal_fee_excerpt` 中。

主要证据：

- `all-request-receipts.jsonl`：本次96个公开GET的请求URL、状态、实际捕获时间、字节数与SHA-256（22个目录请求、74个PDF请求，均HTTP 200）。已有4个目录和12份原件直接复用。
- `*-catalog.json`：原始目录响应字节；`all-catalogs.json` 为全目录整理；`all-selection.json` 为最终58份额选择结果。
- `*.pdf` / `*.txt`：原件和按页保留换页符的提取文本；`all-collection-receipt.json` 列出全部原件哈希、元数据及准确份额/币种识别结果。
- `all-reviewed-records.json`：本次58份额的结构化记录；包资源另保留最初4条完整历史payload，合计62条。
- `collect_all.py` / `review_all.py`：分别为有界公开采集脚本、完全离线的选择审计和包资源生成脚本。已有文件直接复用，不把离线复核时间写成网络下载时间。
- `verify_originals.py` / `production-worker-verification.json`：全部86份原件经生产 `extract_pdf` 有界子进程重新提取并复核的结果；交付文本与备份/日采使用同一提取器。

`comprehensive_rate` 是百分数展示字符串，例如 `"0.66"` 表示0.66%；`subscription[].value` 的RATE值仍为小数比例，例如 `"0.012"` 表示1.2%。综合费率不作为申购费用扣除，也不再次从净值扣除。`field_evidence` 分别保留来源URL、公开日期、原件SHA-256和PDF物理页码。

`catalog_sha256` 为第一张原始目录页字节的SHA-256；`catalog_sha256s` 为按分页顺序排列的全部原始目录页SHA-256列表。本次每个父目录均不足或等于20条，因此各父目录只有一页；该字段不是重序列化元数据的hash。

`capture_timestamp_source=EID_HTTP_RECEIPT` 表示来自本次请求receipt或最初4条已有receipt。019173、019305的PDF直接复用既有缓存，其既有网络捕获时间未在旧manifest中记录，保留缓存文件原始UTC修改时间，并明确标记 `REUSED_CACHE_FILE_MTIME_UTC`；这两个时间不宣称为重新下载的时间。

采集使用匿名 `httpx`、`trust_env=False`、不跟随重定向，单主机串行间隔5.1秒、30秒超时；PDF上限16MiB，单代码元数据上限400条、原件上限16份。遇401/403/405/412/429、5xx、重定向或WAF非JSON/非PDF正文即停止，不绕过或切换站点。

日期核对、准确份额/币种绑定、普通与特定客户区分、申购与认购区分、明确零费与未知区分、58份额原件hash及重解析一致性均有回归测试。本目录不证明未来资料已更新，也不代表生产定时任务已部署或运行。
