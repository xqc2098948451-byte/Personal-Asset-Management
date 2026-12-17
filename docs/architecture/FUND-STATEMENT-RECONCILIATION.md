# 基金官方对账单核对 · Cycle 2 Batch A

Cycle 1 的离线契约、分类、恒等式和 A1 手算基准保留。Batch A 增加手工上传 PDF、易方达坐标解析与当前登录账户的只读核对。没有自动采集、写入命令、迁移或回填。原有估值、费率、定投确认、账本和历史快照规则保持不变。

## 手工预览接口

`POST /api/v1/fund-statements/preview/` 复用现有会话、CSRF 校验和账号隔离。单用户 OWNER 或正式 INVESTOR 可用，正式请求须携带当前会话的 `X-PAM-Account-ID`。管理员无个人资产访问权。响应禁止缓存。只读保证覆盖解析和对账，登录中间件仍按全站规则续期会话。

| Content-Type | 载荷 |
| --- | --- |
| multipart/form-data | 单一文件字段 `file`，使用 Django 已解析的 FILES |
| application/pdf | 原始 PDF，限长读取请求流 |
| application/x-pam-pdf-base64 | 仅标准 Base64 内容，先限制编码长度再严格解码 |

渠道由查询参数 `channel` 或请求头 `X-PAM-Statement-Channel` 指定，默认 `PDF_UPLOAD`，冲突时拒绝。拒绝 JSON。全局请求体内存上限仍为 32768 字节。multipart 由 Django 在 CSRF 阶段处理，超过框架文件内存阈值时可能使用请求期临时文件。原始流和提取进程不创建 PDF 文件。

`extract.py` 经管道调用隔离 Python 进程，子进程关闭 socket 创建和连接，POSIX 另限制地址空间、CPU 和核心转储。原始文件须以 `%PDF-` 开头，上限 10 MiB、200 页。限时 15 秒，成功输出为 `PAM-PDF/1` 换行加 UTF-8 JSON，含每页的 `[y,x,text]` 坐标，整体上限 4 MiB。失败只返回固定码 `ENCRYPTED_PDF`、`SCANNED_OR_EMPTY_PDF`、`INVALID_PDF`、`STATEMENT_TOO_LARGE` 或 `EXTRACTION_TIMEOUT`。无 OCR、口令尝试或外部查询。

成功响应含 `schema_version=fund-statement-preview-v1`、`request_id`、`data_generation` 与 `data`。后者含期间、渠道、文档级别名、机构标签、上报合计、告警和下列核对结果。文件名、原文、客户信息、原始账户号、PAM 现金标签与计划渠道自由文本不进入响应。

- `agency_groups` 保留每一基金与销售机构的余额及净值、相关的当前有效计划。权益和黄金通过当前未归档持仓修订按基金代码定位。现金没有基金外键，仅在当前非固定支出账户的存放标签精确对应代码或唯一规范名称时提示，不将现金金额折算成份额。
- `tx_diffs` 覆盖非分红流水。按所属账户查找扣款日位于期初前 7 日至期末后 3 日的已确认及待净值记录。匹配同一代码、确认日相同或扣款后 0 至 7 日的已确认申购，按历史计划渠道过滤，优先匹配确认日与金额、手续费、净值、份额一致的记录。同一扣款最多使用一次。确认日取 PAM 实际确认时间的上海本地日期，净值只读扣款绑定的同代码、同净值日人民币观测。缺证据或多义保留待核对，未配对的缓冲期记录仅在确认日（缺失时扣款日）落在账期内时单列。
- `summary` 按交易比较状态统计 matched、differences、pam_only、statement_only、ambiguous。另计转托管对数、去重分红笔数及名称含“货币”的流水笔数。持仓比较状态独立于流水统计。
- `dividend_diffs` 展示分红日、份额和金额。再投可能已含在当前份额中，预览不入账。解析器只做一次跨表抵消，保留同表重复项。
- `holding_comparison` 将各机构余额合并后对照 PAM 当前修订和对应已发布估值。分别标明修订日与估值日，缺失市值保持未知。表一没有成本，`COST_BASIS_NOT_IN_STATEMENT` 和唯一匹配的 `holding_id` 供另行人工校对，预览不创建 DatedFundCheck。

## StatementDraft v1

传入普通字典或冻结的 `StatementDraft`，由 `validate_statement_draft` 返回冻结对象。各层字段均按白名单构造，集合转为元组。拒绝未知字段、异常类型和非法枚举。错误只使用固定代码，禁止记录输入值、原始文本和文档。下列为 v1 的人民币单账户口径。

| 对象 | 必填字段与约束 |
| --- | --- |
| 来源 | `schema_version=statement-draft-v1`，`company_id`、`parser_id`、`parser_version` 来自受审插件，`channel` 取下文三种值，`source_digest` 为原始文档 SHA-256 的 64 位十六进制字符串 |
| 范围 | `account_alias` 仅接受 `^ACCT_[A-Z0-9_]{1,32}$`，如 `ACCT_TEST_01`。有效公历日 `period_start ≤ period_end`，统一 `YYYY-MM-DD` |
| 各表行 | `normalized_fund_key` 为六位基金份额代码或受控键如 `FUND_TEST_A`，`sales_agency` 为机构代号如 `AGENCY_A`。不保存原始姓名、账户号、联系方式、自由文本或原始行 |
| `holdings_snapshot[]` | `shares`、`market_value`，可选 `unit_nav`、`nav_date`。按原行核算，保留跨销售机构的同一份额 |
| `reported_totals` | `market_value`，可选 `shares`。只比较已提供的合计，差异产生结构化 `warnings[]`，含 `TOTAL_MISMATCH`、字段、计算值与报告值。保留原值且重复校验不累加告警 |
| `transactions[]` | `confirmation_date`、`confirm_status`、`confirmed_shares`、`amount`、`fee`、`amount_basis`、`tx_type`，可选 `external_cashflow_effect`，配对结果为 `pairing_status` 和 `pair_id` |
| `dividends[]` | `confirmation_date`、`confirm_status`、`confirmed_shares`、`amount`、`mode`，可选 `external_cashflow_effect` |

金额、费用、份额用非负十进制字符串。禁止浮点数、指数记法、非有限值、前导零和隐式取整。保留原小数精度。金额口径为 `GROSS / NET / ZERO_AMOUNT / UNKNOWN`，零金额口径必须为零。确认状态为 `CONFIRMED / FAILED / PENDING / UNKNOWN`。分红方式为 `REINVEST / CASH / UNKNOWN`。缺少必需数值时停止生成该草稿，禁止以零填充。零金额转托管和红利再投强制关闭外部现金流标记。

## 易方达三表结构

`efund / efund_pdf_v1 / 1` 在 `DEFAULT_REGISTRY` 中显式注册。按 PDF 原点从上到下聚合同一基线，按表头推断列界，以基金代码或日期为行锚点，合并上下换行片段。跨页沿用列界，过滤页码和可识别印章。合计缺失时 `reported_totals` 为 null，交易成交净值用可选 `unit_nav` 保存。

`ParsedStatement` 在草稿外另带仅内存的 `fund_names` 和 `agency_labels`。易方达财富、易方达、中国建设银行分别映射为 `AGENCY_EFUND_DIRECT`、`AGENCY_EFUND`、`AGENCY_CCB`，其他通过机构形态校验的名称使用 `AGENCY_EXT_` 加 8 位十六进制摘要。账户别名由文档摘要产生，只用于当前文档。未唯一对应表一的基金使用 `FUND_EXT_` 加 16 位摘要并按键产生 `UNMAPPED_FUND_CODE`。

| 表名 | 预期列（按顺序） |
| --- | --- |
| 当前账户余额合计表 | 基金名称、基金代码、当前余额(份)、销售机构、净值日期、单位净值、参考市值 |
| 对账期内交易流水表 | 基金名称、确认日期、业务类型、成交净值、确认份额、确认金额、手续费、单位、销售机构、确认结果 |
| 对账期内分红流水表 | 基金名称、分红日期、分红方式、红利再投净值、分红份额、分红金额、单位、销售机构 |

只有表一提供基金代码。插件在内存中用 `normalize_fund_name` 统一全半角、去掉换行断词连字符和空白，保留有意义的行内连字符与 A/C 等份额后缀。表二、三按规范名查找唯一代码，缺失或多义时转人工复核，不猜测代码。货币基金名称只提供提示，申购与赎回逐笔保留。

申购、定期定额申购、赎回、转托管转入、转托管转出依次映射为 `PURCHASE`、`DCA_PURCHASE`、`REDEMPTION`、`CUSTODY_TRANSFER_IN`、`CUSTODY_TRANSFER_OUT`。红利再投、现金分红映射为 `DIVIDEND_REINVEST`、`CASH_DIVIDEND`。其余业务用 `UNSUPPORTED`。确认成功、确认失败、待确认对应已确认、失败、待处理，无法识别的状态和方式用 `UNKNOWN`。

## 对账口径

- 调用方按账户、期间和同一基金份额划分数据。转托管按确认日期和原行次序配对，相同基金、相同正份额、不同机构，转入日减转出日为 0 至 3 个自然日，含边界。优先选最早空闲转入，必要时沿最短交替路径调整已有配对，使配对数最大。配对行共用转出行序号，份额净变动与外部现金流均为零。未匹配行保留 `PENDING_PAIRING`。
- 跨表去重只匹配已确认再投的基金键、确认日期、份额和机构。每一笔交易抵消至多一条分红记录，保留同表重复行。原草稿不变。
- 期末应有份额 = 期初 + 申购 + 定投 + 转入 + 去重再投 − 赎回 − 转出。只计已确认行，已确认的单边转托管仍计入。现金分红不增加份额。
- 期末应有净资产 = 期初净资产 + 外部净流入 − 偿还本金 − 利息 + 已核实投资损益 − 债务变动。债务变动为期末本金减期初本金，外部净流入排除本息支付、内部划转，借款到账如有则计入资金流入。各参数须同单位。偿还本金 1,000 元和利息 50 元时，现金减少 1,050 元，债务减少 1,000 元，净资产减少 50 元。
- 两类结果均为 `BridgeResult(expected_closing, delta, status)`，差额为实际期末减应有期末。精确为零返回 `BALANCED`，其余返回 `MISMATCH`。配平不证明来源完整。无法解释的 300 元列为残差，不能转为收益。

## 插件和输入渠道

1. 新公司在 `parsers/` 增加独立结构常量、映射和无状态 `BaseStatementParser` 实现。插件标识使用小写字母开头的机器码，版本使用数字分段。只处理内存数据，禁止 ORM、文件和网络访问。
2. 由可信调用方显式 `register`，按唯一 `parser_id` 列入白名单。禁止从文档动态加载模块。`list_parsers()` 返回排序后的标识。`detect` 仅返回命中标志、整数评分及固定原因码。`select` 零命中报 `UNSUPPORTED_FORMAT`，多命中报 `AMBIGUOUS_PARSER`，评分不裁决冲突。
3. 仅选中唯一插件后调用 `parse`，使用受控映射分配别名和机构代号。调用方核对来源、插件身份并校验草稿。禁止将原始账户拼入别名。新增插件须覆盖合成正反例、跨公司冲突、未知版式、隐私和金额精度。
4. `PDF_UPLOAD` 只接收用户提供的文档。`EML_ATTACHMENT` 仅处理用户主动提供的邮件附件，隔离邮件头、正文和附件名，不连接邮箱。`WECHAT_DOWNLOAD` 仅处理用户手动下载的文件，不登录、不抓取聊天或访问下载链接。相同文件跨渠道按原始字节摘要识别。`RawStatementDocument` 有字节时校验摘要，只有文本页时由上游提供已核验的原文件摘要。原文只在内存短暂存在，禁止序列化原始对象。

## Cycle 1–8 路线

| 周期 | 内容 |
| --- | --- |
| 1 | A1 手算矩阵、v1 契约、三表定义、显式注册、份额与净资产核对 |
| 2 | 脱敏样本核验与首个 PDF 解析器 |
| 3 | 名称冲突、跨页及多账户隔离复核 |
| 4 | 官方流水与现有定投、持仓证据逐笔比较 |
| 5 | 现金、还本付息及净资产残差归因 |
| 6 | 人工复核预览与重复导入验证 |
| 7 | 第二家公司和用户主动提供的邮件、微信文件适配 |
| 8 | 隐私审查、跨版本回放、验收及发布评估 |

路线表为原计划。Batch A 已覆盖其中部分只读核对和预览能力。验证范围为合成 PDF、隔离数据库及本地回归，未用真实客户账单验收、未部署。测试入口为 `backend/tests/accounts/test_reconciliation_golden_matrix.py`、`backend/tests/accounts/statements/` 和 `backend/tests/api/test_fund_statement_preview.py`。
