# ChinaBond 受限 POST 来源评估（2026-10-13）

状态：`ASSESSMENT_ONLY / SOURCE-05 NOT_VALIDATED / SOURCE-06 NOT_VALIDATED`。本记录是字段候选与缺口报告，不是来源替换 ACR、生产采集许可或债券合同验收。

## 合同、代码与执行证据

- ACR-002 规定两个精确的匿名只读查询端点、固定请求和单 phase 八次预算；ACR-003 将本隔离评估的响应证据改为完整原始响应 SHA-256 加六券安全投影，原始 body 不落盘。ACR-003 work `d63e5eb29bf251a189bc4b9801e8338fa04a3f01` 经独立 Reviewer PASS/0；publication `931648a6012014019fabdb9166065e0c9b8ee810` 发布 V4 的 26 个架构正文。
- 受限实现最终独立审查精确 SHA `05f546d61d6af379fdf7c510c8455fe236120623`：PASS；合并及本次实际执行 main `f5624c4ca6ecc429544da800796e0a6c21d890ce`。合并只改变 `backend/pam/market/chinabond_assessment.py` 与 `backend/tests/collector/test_chinabond_assessment.py`。针对性测试 375 PASS；此前尝试的全后端回归被中断，不能称为全量 PASS。独立审查收据保存在 `D:/Asset Manage/continuation-evidence/independent-acr003-d63e5eb-review-20261013.json` 和 `D:/Asset Manage/continuation-evidence/independent-chinabond-post-05f546d-review-20261013.json`。
- 实际请求为 `POST https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation`，请求 JSON 的精确键为 `quotationDate=2026-10-13`、`traderCode=0002`、`bondFeature/bondNameAbbr/remTerm/sortInfoForFirstTab/sortInfoForSecondTab` 均为空字符串；以及 `POST https://www.chinabond.com.cn/cbiw/GetBase/queryBondByCode`，表单只含逐券 `bondCode`。两次报价和六次详情各一次，无自动重试。请求日期只是查询条件，不是报价日期。
- ChinaBond 新 DNS 答复为公网 `219.142.227.202`；实际 PublicHTTP 请求前的公网解析及 HTTPS/TLS 检查均通过，执行记录中的解析地址为 `210.12.94.168`。动态解析结果不能解释为固定服务 IP。八次响应均实际 HTTP 200、`application/json`、严格 schema 通过；这不构成任何 SOURCE checkpoint。
- 私有原始执行证据在 `D:/Asset Manage/Personal-Asset-Management/.venv/chinabond-assessment-acr003-20261013/real-post-acr003-phase01/`。只有 `phase.json`、八份 `metadata.json` 和八份 `projection.json`，每份 metadata 的 `body_retention=NOT_RETAINED`、`body_path=null`。投影提供逐字段 JSON path、原响应 hash、采集 UTC 和未验证状态，不能代替原始响应重放。

| 序号 | 查询 | HTTP / 结构 | 完整响应 SHA-256 | 字节 |
| --- | --- | --- | --- | ---: |
| 01 | 农行报价 1 | 200 / valid | `b3b4c1f44eba6415a29203dcc8e0f0e517f5414b66a0790923f1cfbf2608df49` | 275478 |
| 02 | 250420 详情 | 200 / valid | `e166252e06678440a65ef28057d601e564220dcbe43f59f496ccbb87e45f0eea` | 2248 |
| 03 | 230407 详情 | 200 / valid | `b550e5863f334e25375e39aefdcb1cf05ba972c2494e3043c3ae8123b8a90eea` | 2171 |
| 04 | 250220 详情 | 200 / valid | `4df7792d9e8035f8d7cbd233270ce4cc501303e0b91c72e7d84c2ed7294b857e` | 2243 |
| 05 | 269953 详情 | 200 / valid | `ed4374a6d08b7bf38595837d334445432281759a71c1449e2ba7f73b9d80314a` | 2116 |
| 06 | 2604106 详情 | 200 / valid，空列表 | `9dc58915aba9c592f0af94f62f9612c337fb17690336c7555c10efec260c6227` | 107 |
| 07 | 260016 详情 | 200 / valid | `ff5c16f0ae36e07952057ed2b01ecbd61d29cef28cf644a653c550e2c3e73ce6` | 2515 |
| 08 | 农行报价 2 | 200 / valid | 与 01 相同 | 275478 |

## 六券字段覆盖

以下数字均为**来源候选原值**，单位、面值口径、适用性及来源许可均未验收。农行身份 `ABC_MATCH` 是安全投影按官方页面已审查字面值逐行精确匹配的结果，不等于已批准中国债券信息网代替农行。按已审查页面展示方向，投资者买入全价取 `sellDirtyPrice`，卖出全价取 `buyDirtyPrice`；尚不得用于持仓估值。

| 用户债券代码 | 农行报价逐行匹配 | 投资者买入／卖出全价候选 | 报价 coupon 候选 | 详情绑定／coupon 候选 | 228 行矩阵中该券候选／缺失 |
| --- | --- | --- | --- | --- | --- |
| 250420 | `ABC_MATCH` | `101.49` / `101.23` | `1.7800` | 有／`0.0178` | 6 / 32 |
| 230407 | `ABC_MATCH` | `102.93` / `102.87` | `2.6300` | 有／`0.0263` | 6 / 32 |
| 250220 | `ABC_MATCH` | `101.52` / `101.26` | `1.8700` | 有／`0.0187` | 6 / 32 |
| 269953 | `ABC_MATCH` | `99.59` / `99.53` | `0.0000` | 有／`0.0` | 16 / 22，含此前 MOF 同名候选 |
| 2604106 | 无六券匹配行 | 无 | 无 | 空列表／无 | 0 / 38 |
| 260016 | `ABC_MATCH` | `100.42` / `100.14` | `1.6600` | 有／`0.0166` | 17 / 21，含此前 MOF 同名候选 |

报价与详情 coupon 数值的尺度不同；不在缺少官方字段含义时自行换算。详情中的 `prcpl`、`intrstPayPeriod` 和发行总额等数值也不能直接认定为每券面值、计息频率单位或可用于计算的合同事实。债券名称、类型、期限、合同日期和币种等虽在若干响应的审查路径中出现，但安全投影未保留可验证值；不能从字段“存在”补写矩阵。旧 MOF 同名公告候选保留原状态，仍缺用户代码与完整合同版本的正式绑定。

新增只读矩阵为 `D:/Asset Manage/Personal-Asset-Management/.venv/chinabond-assessment-acr003-20261013/six-bond-field-coverage-post-acr003.json`，SHA-256 `223403efbcedf332859cde48e733f58a8d834ff6de518e6190924b5ee823f695`。它从原 228 行矩阵及安全投影导出：原有 23 行候选保持，ChinaBond POST 覆盖 30 行，其中 2 行与旧候选重合，故候选净增 28 行，总计 `51 AVAILABLE_NOT_YET_VALIDATED / 177 MISSING`。所有 228 行 `accepted_value=null`，零已接受报价、合同 revision 或计算。原矩阵 SHA-256 仍为 `170b8c6e244c966369515ad4127f4cb1443a99ad12e94d50513e1eae5f015053`，未覆盖。

两次报价的采集 UTC 为 `2026-10-13T08:18:58.189974+00:00` 和 `2026-10-13T08:19:59.002490+00:00`，相差 `60.812516` 秒，但响应 SHA 完全相同。这是两次网络采样，不是两个不同的真实报价周期。每行 `curTimeStr` 仅留下 `PRESENT_UNPROJECTED`；没有可验证的原始报价日期、时间和时区，故业务日期和**报价延迟均为 UNKNOWN / NOT_EVALUATED**。不能用采集时刻、HTTP Date 或所选查询日期代替报价时间，也不能据此证明采集稳定性。

## 其他来源与下一步

EID 的新 DNS 为公网地址；原 PublicHTTP/Python 在 HTTP 前收到 TLS alert，单次标准 Windows Schannel 对照也在 HTTP 前以 `SEC_E_INTERNAL_ERROR`、response code `000` 失败。按约定分类为 `A_EXTERNAL_SERVER_CDN_COMPATIBILITY_BLOCK`，根因未知；集中披露的份额类别、币种、基准、基金类型、目标 ETF、内地场外资格及披露版本未由 EID 补全。不得因 CSRC 旧产品目录的名称匹配推定纳指100或标普500场外池完整。

`SOURCE-01/02/03/05/06` 全部仍为 `NOT_VALIDATED`。`WU-013/014/015` 可继续各自已满足前置条件的离线/官方证据工作；`WU-017` 与 `WU-018` 中依赖 `SOURCE-05/06` 的验收部分仍未完成。SOURCE-05 的中国债券信息网主源替换 ACR **目前证据不足，不创建**：第六券缺失，原始报价时间/延迟、字段单位、来源使用许可和跨真实采集周期稳定性尚未证明。WU-018 仍可字段组合，但发行人／财政部合同、计息日数、结算、日历、复利、除息与修订关联等不得按市场惯例猜测。

本次未实施生产 adapter、业务 observation、source registry、replay pin 或生产 cleanup。正式 SOURCE checkpoint、release Gate、Gate8、Gate9 均未声明。新的官方匿名 HTTPS 文档可按现有 PublicHTTP 边界独立评估；不重放此已封闭 POST phase，不绕过 TLS/SSRF/redirect，也不将 HTTP 200 推导为来源验收。
