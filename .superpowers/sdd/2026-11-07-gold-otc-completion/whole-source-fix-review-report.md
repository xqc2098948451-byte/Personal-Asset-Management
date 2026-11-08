# Whole-source fix scoped review

日期：2026-11-08。精确范围：`ca574e95d5dba48caa8f96ffdfcf5d6c98cdbe30` → `607bd91d371ff669c4eb1c91a87e77c53845372a`。只读HEAD核对一致。

指定包：`whole-source-fix-review-607bd91.txt`，SHA256 `728980d84ceebcefe36922362f836b6540ff93bc055baa935a3e4ef664074c8c`。读取该包全部修复差异、whole-source-fix-report.md及原始绿色日志；本轮只核对原I1–I4和修复新增breakage，不重做整分支审查。未运行测试、build、浏览器、网络、SSH或主机操作；未改实现、索引、HEAD或分支，唯一仓库写入为本报告。没有子代理或任何关机操作。

## Findings addressed

### I1 — BASE报告身份：ADDRESSED

`backend/pam/market/gold_store.py:62`增加唯一160719/BASE分支，要求基金主代码、交易代码各自唯一且与精确代码一致，同时有明确人民币计价/记账本位币声明；`:91`独立绑定未分级单一业绩表头，不再通过字母类正则，也不伪造A。原字母份额分支仍保持原校验。

`backend/tests/integration/test_gold_review_fixes.py:51`覆盖BASE收益行→collector保存PROFILE/RETURN→backup.validate_originals重放，另有错误币种、主代码/交易代码错误、字母类和港币表头反例。原“任何BASE报告都不可能通过”已消除。

**证据限制**：BASE报告是合成合同文本；测试替换PDF文本提取器，不能称为真实160719官方报告/PDF解析或实际覆盖已取得。需要后续实际来源证据，但不构成本修复仍未解决。

### I2 — nullable/20000字符费率合同：ADDRESSED

`frontend/src/features/gold/pool.ts:9`使用黄金专属nullable excerpt解码器，以Unicode码点数限制20000，与Python字符串长度合同一致；`:17`仅替换目标字段，未放宽共享text或金融decimal。`GoldFundPool.vue:79`在null时显示“费用条款待核验”，保留其余有效比较。

前端新增null、16385、20000及20000非BMP字符成功边界，20001和错误类型拒绝；组件验证null时报告偏差仍显示。后端新增FEE revision/pool合法null/20000输出合同断言。后端该测试人为替换excerpt用于合同验证，并非声称这些变更文本能通过原文replay；本轮没有作这种扩大解释。

### I3 — failed-200缓存恢复：ADDRESSED

`backend/pam/market/gold_collectors.py:148`仅复用同完整request_key及FEE_PARSED/REPORT_PARSED成功或UNCHANGED终态关联的文档证据；`:520`给SGE同精确端点key加BENCHMARK_PARSED成功条件，并按抓取时间选择。失败PRESENT原文不再阻断后续合法HTTP；旧失败原文和终态仍保留。

`:118`及`:137`对文档解析/获取失败增加并执行一小时退避；同slot claim、费率父日机会、全局SGE退避、原请求及初采共享预算未移除。缓存版本冲突仅在已验证文档间比较。

新增费用/报告两类失败200→下一合法slot同URL恢复→之后复用成功原文的断言；SGE分别在首端/末端失败，验证30分钟不访问、后轮恢复、另一合格端点复用及旧失败正文保留。读取纠正fixture后的RED说明与GREEN原始输出，未将先前fixture错误当作产品RED。

### I4 — 目录真实性：ADDRESSED

`backend/pam/market/gold_returns.py:15`新增gold专用目录门禁：先核对sp_fundCode/sp_fundName、精确父基金FB030/FB010导航、对应table_width/m-table3、官方文档URL、日期、完整报告类别与标题；`:61`仅明确空目录标记允许无链接，`:90`拒绝损坏/未知标题。collector改用此入口，共享其他基金解析器未修改。

测试覆盖4份存档官方详情（000216/000307/160719/161116），以及maintenance、裸空table、错父、结构变更、无空标识、坏标题/坏日期的失败原文保留和无NOT_DISCLOSED终态；合法明确空目录可写NOT_DISCLOSED。旧测试空table正例已更换为含身份/导航/明确空标识的目录。

## New breakage in fix diff

- **Critical：无。**
- **Important：无。**
- **Minor：无新增。**

修复限于身份分支、黄金目录准入、缓存资格和目标前端字段；未修改schema/migration、旧份额合同、000307来源、scheduler定义、S/E或资源常量。原广义审查M1历史全扫描、M2已知bundle/环境警告仍按账本保留，未在本轮“顺手修复”或销项。

## Evidence checked

- `whole-source-fix-green2-backend.log`：原始输出 **71 passed in 23.26s**。
- `whole-source-fix-green-final-catalogue.log`：最终目录加严后的 **12 passed, 12 deselected in 7.23s**。这是最后变更的直接相关检查，不声称最终71项再次运行。
- `whole-source-fix-green-final-frontend.log`：**19 passed**，2.88s。
- `whole-source-fix-typecheck.log`为空；exit 0依据实施报告，不把空文件本身当独立退出码证明。
- `whole-source-fix-build.log`明确 **built in 3.14s**，保留既有>500kB warning及plugin timings提示。
- 本轮审查不重复上述检查，未运行98/47组合或全套。检查测试断言与修复控制流后没有必须另跑的未决疑点。

## Declined to judge

- 真实160719 BASE报告/PDF格式及官方覆盖：正例为合成文本，实际来源仍PENDING。
- 仓库外Task4控制包O1/O2、最终打包hash/静态树绑定、七角色native loader、实际资源树/进程回收：独立控制审查和原生证据范围，本轮不判。
- 实际0036/3defs/scope接入、真实UTC单次初采、SGE可用性与最近有效日期、真实Owner响应/解码、自然采集/估值、同月真实备份/restore：未执行，保持PENDING。
- 既有STOP恢复、旧BackupRecord/失败包及crypto权限：不重审、不重放、不改写。Owner取消全部关机的约束保持。

## Verdict

**I1–I4：全部ADDRESSED；无新增Critical/Important breakage。**

**SOURCE fix review：PASS。** 结合此前唯一整分支审查，原4项源码阻断已解除，源码可继续进入绑定本新HEAD的Task4控制/原生验证阶段。此结论不授予新权限，也不将部署、初采、自然验证或真实备份改为PASS；发布须继续满足其各自门禁。

