# R4 Final Two-Blocker 执行计划

**Goal:** 仅闭合019736/017028当前精确份额枚举，继承其余21个R3已接受父基金并重建全23候选；Fresh Review后回传。
**Spec:** FUND-CURRENT-SHARE-VECTOR-R4-20261017-instruction.txt。
**执行方式:** 本会话直接实施；独立fresh reviewer是唯一子代理；用户已明确执行，无额外计划审批。

- [x] Git fetch/status/EXPECTED_MAIN与来源commit核验；从R3建立隔离分支。native工具因父目录cwd不可用，沿已授权同级工作树约定fallback。
- [x] 针对两个parent读取原始证据，优先寻找可明确current/termination的官方材料，定向核对官方精确名称/币种，不猜USD代码。
- [x] 仅两个parent新网络补证，直接HTTP初始预算48，串行start-to-start>=5.2秒；官方EID/byfunds/gtfund及各自静态CDN；搜索仅定位官方URL。
- [x] 重建完整23parent候选、逐条pending法律记录与final-two表；从逐码集实算新增/移除/总数。current identity与historical date completeness分开，8条上界按R3非阻断继承。
- [x] 验证哈希、23parent/原R3身份回归、其他21及R3不可变、网络边界、无PhaseB；冻结SHA清单后fresh review。
- [ ] 只追加review和owner return，保存本地研究提交，核验parent/blob/clean；不push、不merge。

## Review focus

- 不能由历史设类或未搜到终止推当前有效，不能由页面未显示/技术失败推终止。
- 法律当前设类、实际启用、exact code和历史effective dates分别绑定证据。
- 两个parent若未闭合，CHANGES_REQUIRED/REJECTED/NOT_READY；历史日期不默认阻断。
- 继承160213 CLOSED_EXACT、015518现汇、华安四类、161130目标ETF159696；不重查其他21。
- 即使PASS也不执行PhaseB；所有直销/申购/限额/NAV/费率NOT_PERFORMED。

## Ledger

- source main保持预期a949d88；R3原工作树clean。新R4仅新增artifact。
- root元数据采用UTF8/CRLF、stage禁autocrlf；新raw evidence目录自身新增.gitattributes -text，不修改任何旧文件。
- 初始宝盈HTTPS根及产品目录通过web.open分别报Timeout/BadGateway；无原站内容取得，仅为技术访问记录，不能作absence推断。工具未暴露原站HTTP状态及精确起止，单独locator log标UNKNOWN；之后direct capture完整记录起止。

- 定向补证已停止：16 direct HTTP + 2 web.open取源失败 = 18；失败3、应用层拒绝1、重试0、locator查询7。
- V0001物理第67页第九部分正面说明当前仅开通人民币，两个USD法律记录保留为未启用/非终止；017028仍缺USD exact code与current状态，不因无命中消除。
- 全23重建可重复；79确认行、其他21父基金、8历史上界原样继承；离线结构/证据/scope通过。冻结后不改候选，fresh review与Owner回传只追加文件。
