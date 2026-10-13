# WU-013 南方 016452 历史净值 XLS 离线解析补充

状态：`ASSESSMENT_ONLY / SOURCE-01 NOT_VALIDATED / WU-013 INCOMPLETE`。本记录只解析此前按精确白名单取得的官方原件，不发新的基金业务请求，不创建业务 observation。

原件是一次匿名 `GET https://www.nffund.com/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452` 的 97,280 字节响应，原始 SHA-256 `ba43f551199d85be04379b295f0ab9cffc1ac166b234326a6be9244d3a06e5f9`。原请求证据记录实际 HTTP 200、MIME `application/vnd.ms-excel`、fetched UTC `2026-10-12T18:57:28.144209+00:00`、PublicHTTP 公网 DNS/TLS 边界和精确 raw target；原 body、requests.json 与此前 v2 矩阵均未改。

离线使用独立下载并按 PyPI 元数据 SHA-256 核对的 `xlrd 2.0.2` wheel（`ea762c3d29f4cca48d82df517b6d89fbce4db3107f9d78713e48cd321d5c9aa9`）直接读取 BIFF8 原 body。未启动 Excel、执行宏/外链/公式，未修改项目依赖或锁文件。解析器及派生结果在 `D:/Asset Manage/Personal-Asset-Management-wu-013/ops/local/.artifacts/wu-013/south-xls-parser-20261013/`；这份 wheel 只用于隔离 assessment，不是生产 parser 决策。

工作簿有一张 `new sheet`，第 1 行四列标题依次为 `截止时间`、`份额净值(元)`、`份额累计净值(元)`、`日涨跌幅(%)`。第 2–909 行共 908 个互异且严格降序的有效业务日期；份额及累计净值全部是可原样读取的正十进制字符串。最近第 2 行为 `2026-10-09 / 2.3765 / 2.3765 / 0.43`，最早第 909 行为 `2022-12-01 / 1.0000 / 1.0000 / --`；涨跌幅有 10 行 `--`，未改填为 0。所有 908 行的只读标准化校验 hash、前/末样本、表格定位和原件 hash 保存在 `south-xls-offline-summary.json`，SHA-256 `2f8285de36a23b87cd430943d48839a983006ab323798c1876994842abe52363`。

由原六基金 v2 矩阵 SHA-256 `0f02b4bda06a5164d9e91b35b16d701333a8ba60481dd12beb2e4708e7744512` 派生的 `SOURCE01-admission-matrix-20261013-v3.json` SHA-256 `f781b296b98cc5ee0c66e5cbb29454979a74673a19f8b184c0e40f0022029f8d`，仅将 016452 的 `unit_NAV`、`cumulative_NAV`、`nav_date` 三个旧 `UNPARSED` 字段更新为有原表单元格定位的 dated `CORROBORATED`；另将历史行数记为 908。全矩阵 72 字段现为 `35 CORROBORATED / 34 PARTIAL / 3 UNKNOWN`，无 `UNPARSED`。此处 `CORROBORATED` 仅说明单份原件中的字段可读，所有 `accepted_observation=false`。

工作簿未单独给出基金代码字段，016452 的身份绑定来自精确请求 URL；仍需当前官方法律文件/份额类别与交易币种核验。标题的“元”仅是净值显示单位，不证明基金交易币种或底层资产风险币种。908 条历史业务日期来自**一次**响应，不能计为 908 次真实采集，也未证明每条实际发布时间或多个正常披露周期。来源许可、当前版本、版本化日历、基金自身披露规则和自动化使用边界仍未闭合。因此不建立 SOURCE_VALIDATION window，不将样本写入业务库，不推断 FRESH/T+n，也不宣称 SOURCE-01 或 Gate 通过。
