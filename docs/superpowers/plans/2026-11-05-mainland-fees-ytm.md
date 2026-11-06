# Mainland References, Fund Fees and Retired YTM Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans inline; one fresh independent whole-branch review. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 大陆日收盘来源、58个人民币份额费率采集展示和旧YTM模式停用，真实验证后发布并关闭当前Windows。

**Architecture:** 延续市场侧不可变来源/机会/快照与独立只读API；费率入口复用现有基金行；策略新写入关闭旧模式但保留历史读取。

**Tech Stack:** Django/SQLite、Python标准库HTML/JSON解析、Vue3/TypeScript/Vitest，原单scheduler/systemd/Caddy。

**Spec:** docs/superpowers/specs/2026-11-05-mainland-fees-ytm-design.md

## Global Constraints

- 仅58个人民币份额，无美元；标准费率、平台优惠、固定金额、年费率不混同，不重复扣已含净值费用。
- Owner最新接受黄金CFD；国际黄金明确标注新浪伦敦金CFD参考，不冒充LBMA。SP500/NDX100精确身份，剔除未收盘日线。
- 每码每日最多2请求、重试至少1小时、同host5秒、2MiB/30秒；原回调900秒优先、原6defs和timer不变。
- 历史不可变事实/hash/良好包及失败审计保留；旧YTM模式只兼容读，不许可新写。
- 原scope/profile/RC/资源/S/E不变。无全量重测、费用、清理、crypto或生产；仅全部完成并上线验证后关当前Windows。

## Review Focus

- 费率页代码或份额不符、隐藏优惠混入标准值时不得发布（Task2）。
- 百分比与每笔金额、A/C销售服务费、未披露和0区分，赎回期限行不可丢失（Task2/3）。
- 指数同名误配/盘中bar、黄金CFD冒充LBMA或普通现货基准时拒绝（Task4）。
- 新scope/迁移/备份追加仍须识别旧真实包，不恢复抓取队列或重置额度（Task3/5）。
- 新配置拒绝旧YTM而历史策略/报告仍可读取；SOURCE06后续异常不能被新功能掩盖（Task1/5）。

### Task 1: 停用旧YTM控制模式

**Files:** backend/pam/strategy/schema.py/service.py; frontend/src/features/strategy/{fields,validation,decode}.ts; frontend/src/views/StrategyView.vue; read/format.ts; targeted backend/API/frontend tests.

**Interfaces:** 历史canonical读取保持；preview/create对旧模式和新填旧参考参数报明确字段错误；前端仅三种可选模式及清除遗留值。

- [x] RED→GREEN验证新预览/提交拒绝旧模式、历史读取可用、UI不再出现旧选项及表述；保留加权/固定/禁用行为。
- [x] 运行受影响策略/API及Vitest定向检查并提交。

### Task 2: 精确费率解析、模型与只读API

**Files:** new market/fund_fee_{contracts,parsers,models,store,scope,runtime}.py; additive migration; new api/fund_fees.py; api/urls.py; unit/integration/API tests.

**Interfaces:** FeeSchedule以code、source_url、captured_at、subscription/redemption tiers、annual_rates与raw_hash持久化；Owner GET /api/v1/fund-fees/?code=CODE只读；失败保留旧值和原因。

- [x] 真实A类和C类样本先写身份/完整表格/固定金额/缺值/折扣分离RED，再最小解析实现GREEN。
- [x] 写机会先于HTTP、配额/异常/旧值/GET零网零写RED；实现短事务与固定匿名来源并GREEN。
- [x] 验证并提交，不执行真实主机迁移/抓取。

### Task 3: 基金费率展示、调度及备份闭包

**Files:** new frontend/components/FundFeeDetails.vue; equity/gold row components/views; strict fee decoder; SOURCE02 serial wrapper; backup table projection/schema suffix; targeted tests.

**Interfaces:** 只读费率入口按CODE读取同一DTO；原筛选/10项分页和草稿保持；日常只查缺失/到期且预算允许的码。

- [x] RED→GREEN验证费率分组/档位/来源日期/未知、展开不抓来源、持仓与基金池使用同码。
- [x] RED→GREEN接线原SOURCE02及最新市场快照备份/旧包后缀兼容；完成相关类型/构建与定向测试并提交。

### Task 4: 大陆每日行情及明确标注的黄金CFD参考

**Files:** daily_reference_{contracts,parsers,runtime,scope,store}.py; additive guards migration; frontend/market-references contract/cards/tests; exact source research evidence.

- [x] Owner最新接受CFD；新浪XAU公开精确JSONP端点已取得真实样本。此前非CFD限制作为被覆盖历史保留。
- [x] RED→GREEN验证东方财富100.SPX/100.NDX100、完成日线筛选及源变更历史兼容；新源机会不清旧债务，初始化边界独立受审。
- [x] 国际/国内黄金真实样本解析、Owner只读合同、来源标签和失败保留验证并提交。

### Task 5: 实际接入、正常调度和发布收尾

**Files:** D:/Asset Manage/pam-mainland-fees-ytm-20261105 exact manifest/controller/receipts; docs/DEVELOPMENT_STATUS.md; implementation note; ledgers/CURRENT/coordination.

- [x] 只读有界定位SOURCE06已有缓存后JOB_ERROR；必要修复先RED→GREEN，证明来源回调可达而不增加任务。
- [x] 一次新鲜全分支独审；只修阻塞项。基于实际runtime/主机/scope/资源/DB/写集/初采预算冻结精确方案并独审。
- [x] 串行窗口内先无DB/HTTP原生图/新schema/备份兼容，后有限迁移/设置/初采/UI/入口前移；失败原唯一停止，恢复仅精确新方案。
- [x] 实际有限请求/入库/Owner DTO前端解码/公网真实HTTPS与静态hash通过；实际公共DTO的本地桌面/手机呈现通过（合成认证，非真实登录E2E）。
- [ ] 原试运行观察继续：SOURCE02/06自然来源槽、新schema日常备份和真实登录完整E2E仍PENDING，不由初始化替代，不签自然槽或WU042 PASS。
- [ ] 更新并发布仓库进度，保存脱敏回执、同步既有跟踪、释放部署窗口；全部任务完成后仅关闭当前Windows，Linux保持运行。

## 实际收口边界（2026-11-06）

本次工程source9dd5186已部署，四项日收盘均AVAILABLE、58费率schedule可读（57COMPLETE/1PARTIAL来源未披露）、新写入旧YTM模式停用。限定集成审查通过，原40/44、WU042 pending及S/E保持。原试运行自然槽/新备份/真实完整登录E2E留在原观察清单，不将其扩成无限等待后才发布本次功能；可能的日常问题依实际证据针对性修复。该工程收口不通过正式Gate，也不说明上述未验证项目通过。

Owner要求任务完成后仅关闭当前Windows，Linux继续运行。关机前由Root另核对仓库提交/发布、原独立Linux监测与服务和到期timer正常、无在途controller，再发出Windows关机；独审的限定集成结论本身不是关机验收。
