# SOURCE-02 末端证据与经理人域名更正（2026-10-13）

承接 [v7 分类与 v3 逐份额表](SOURCE02-tail-candidate-followup-20261013.md)。40 项分类仍以 [v7](SOURCE02-index-name-candidates-20261013-v7.csv)为准：S&P 500 为 0 已核实当前合资格 / 3 有证据排除 / 3 份额未解 / 5 场外资格未解；Nasdaq-100 为 1 / 4 / 14 / 10。没有 SOURCE-02 PASS 或发布 Gate 晋升。新增 [v4 逐份额/ETF 单位表](SOURCE02-share-class-pool-20261013-v4.csv)，Git 原文字节 SHA256 `1dce41b769ac8b4494afa9f99f8d1c8e38b7c7c4abbfa3b3a16a1968bf6bab25`，为 **61 行、35 个主代码**；v3 的前 60 行未改。

[大成官方场内简称变更公告](https://www.dcfund.com.cn/home/working/download/autoupload/1767071868870.pdf)经原 `PublicHTTP` 一次 HTTPS GET 成功，原文 SHA256 `77f403da88f937405f351bc42919bea2bc1e38c4929ea74e35b69e1a4ad01da7`。物理第 1 页表格绑定 `159513` 与“大成纳斯达克100交易型开放式指数证券投资基金（QDII）”，自 2026-01-05 仅变更场内简称；代码和法定名称未变。表中因此补一条 `159513` ETF 单位，但币种、法律基准、当前大陆场外申购仍 `UNKNOWN/UNRESOLVED`，主分类不变。DNS 和请求原记录位于本地忽略证据目录；请求 JSON SHA256 `fc8e1d25c725f5351ea074c0f5d77e6eb773f2b287bba3a74e8307eababe5066b`，DNS JSON SHA256 `5c89d4c52ff7af37e4530aba43dc195f93b83ff7da084b22641d138beee`。

**来源身份更正：**此前对 `www.htscamc.com` 首页的 HTTPS 成功只证明华泰证券资产管理站点可访问，**不能**作为华泰柏瑞基金 `513110`、`019524` 的经理人证据。[上交所留存的华泰柏瑞公告](https://www.sse.com.cn/disclosure/fund/announcement/c/new/2023-03-23/513110_20230323_1XDI.pdf)写明经理人网址 `www.huatai-pb.com`。该精确主机本轮新鲜 DNS 为 `198.18.0.13`，未发送 HTTP；只读 DNS 记录 `D:\Asset Manage\Personal-Asset-Management-wu-013\.venv\source-acceptance-20261013\source02-huatai-pb-dns-20261013.json`，SHA256 `96c1b2d2c0cd71286c9508fd7201b1c66dc4f0999bf3e6b8cc1a448af38db2fe`。此前 v5 报告的 27 次目标结果只是网络记录，不把错误经理人首页升级为字段证据。

天弘 `007721`、`018043` 的经理人文件候选所用精确主机 `cdn-thweb.tianhongjijin.com.cn` 本轮新鲜 DNS 为 `198.18.0.12`，未发送 HTTP；DNS 记录 `source02-tianhong-cdn-dns-20261013.json`，SHA256 `cf5dfca7d5071175739048c794426b8343e42ee74181236ea32c29e7c48444a6`。本轮未改 Clash/DNS，也未改 `PublicHTTP` 的 DNS/SSRF/TLS/HTTPS/重定向边界。仍无实际份额/ETF 单位行的五个主代码及准确阻断如下：

| 主代码 | 本轮剩余限制 |
| --- | --- |
| `007721`、`018043` | 经理人文件候选主机 `cdn-thweb.tianhongjijin.com.cn` 本地 Fake-IP；未读取正文 |
| `513110`、`019524` | 真正经理人主机 `www.huatai-pb.com` 本地 Fake-IP；原 `www.htscamc.com` 首页不得用于字段判断 |
| `019736` | 宝盈官方 PDF 的既有 TLS 提前断开；未重试原故障，也未用非官方原件代替 |

本轮追加后累计 43 个确切 `PublicHTTP` 目标：36 HTTPS 成功、2 未审查重定向拒绝、2 TLS 提前断开、3 原本地 Fake-IP 阻断；上表两个新主机为**另行 DNS-only 阻断**，没有发送 HTTP。新增 159513 字段及更正的逐项哈希见 `D:\Asset Manage\Personal-Asset-Management-wu-013\.venv\source-acceptance-20261013\source02-field-evidence-v8.json`，SHA256 `e760cfa290bd71af627e21d7661b550855d6771ce777a67440e7a9acba3dbb4c`。所有原始成功/失败记录及 v1–v3 文档均保留不改。

**SOURCE-02 仍 `NOT_VALIDATED`，`CURRENT_COMPLETENESS_UNRESOLVED`。** 2026-06-30 CSRC 目录只是名称候选骨架；当前份额增设、别名、目录后新基金及跨经理人场外申购全量仍缺。SOURCE-01 44 `ACCEPTED` / 6 `CORROBORATED` / 30 `PARTIAL` / 4 `UNKNOWN`、业务 NAV 0 接受；六只指定基金无经确认的新正常披露业务日期，本轮未重复 GET。SOURCE-03 T2 `NOT_EVALUATED / UNAVAILABLE_AS_ALLOWED`、FX `UNKNOWN`；SOURCE-05 许可问题未解仍暂停；SOURCE-06 精确同券合同未封口。无 SOURCE PASS 候选，故尚不触发 PASS 前独立 Reviewer；生产适配器、cleanup 与 Gate 均保持关闭/未晋升。运行代码及测试 Git Blob 未变，历史完整后端回归仍 `INTERRUPTED / NOT PASS`。下一可执行 WU 是 WU-014 在上述精确主机恢复公网或取得同一已批准来源类别的可访问官方原件后继续；WU-013 待真实下一披露周期；WU-018 仅继续具体同券官方合同证据。
