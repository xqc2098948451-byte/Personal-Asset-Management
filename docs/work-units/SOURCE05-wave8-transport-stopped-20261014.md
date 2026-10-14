# SOURCE-05 Wave8 transport：三次同根因失败后停止

**生产 transport NOT_ADMITTED；实现已按用户三次失败规则停止；候选未集成，完整后端回归未运行。** 本报告仅保全失败事实与系统上限，准确性 review 不等于 transport/SOURCE PASS。

隔离候选 Work `5f8547d6d54b743bb164ecb1a5de19e25d1a572c`，backend tree `2194f8c46140472b7552e62fabbcba27c402584c`，分支 `source05-wave8-transport-20261014` 保持 clean。普通提交、原失败测试和五轮审查回执均保留；未 amend/rebase/force-push。只有此 docs-only 报告申请独立审查和普通集成。

| 同一 F5 根因 | 精确候选 | 实际结果 |
| --- | --- | --- |
| 第一次 | `641cc4587d5afae7cbfd25327dd31241c3392e41` | Windows mode0600 未防止普通用户继承 Modify/Delete，可重置预算标记 |
| 第二次 | `72d12ff038eb4b9d8a2bc5615768122a263916c7` | 原子 owner-only 叶子 DACL 已生效，DB 父目录仍可改名重建，预算命名空间可替换 |
| 第三次 | `5f8547d6d54b743bb164ecb1a5de19e25d1a572c` | KnownFolder/private祖先保护已改进，但私有合成验证目录中同一 Windows 文件的普通路径和扩展路径生成不同 SHA namespace，未满足同数据库 actor 共用预算 |

前三轮 F1–F4 的共享 Retry-After、墙钟前跳不能缩短退避及双时钟等待下界、failed write 及重复头问题已有修复证据；F5 仍未闭合。即使修复方向看似很小，用户三次失败规则优先，本轮不再改 transport 源码或尝试准入。候选文件只有固定 transport/host-budget/ACL、公用 ChinaBond GET 预算及相关测试；其他运行模块、依赖、旧 schema/globalK02、冻结正文均未变。

第五轮依据是私有合成验证文件的真实 Windows 文件身份与 key 观察，未使用 operator 数据库。补充的双 namespace 第二次 POST 探针在服务风险标记中止后按 report-only 收口，**NOT_RUN：发送或模拟请求0**；第五轮没有端到端同 ID 第二 POST 重放的覆盖声明。已确认的不同 key 与精确代码已足以判定该候选不满足共享预算合同。

当前隔离候选目标集301 PASS / 21.20s，相关集702 PASS / 55.17s，均0fail/error/skip/exit0。这两个集合有重叠，不相加为独立测试总数；没有完整回归/独立PASS0/集成。旧测试的跨日事件时钟只在候选中固定，原断言保留，生产 SOURCE06 时序逻辑不改；该 fixture 修复也未集成。所有失败 XML/log保留在仓库外；权限负例只动合成测试目录，未改全局Temp/工作区/旧quarantine ACL。

本报告及已集成源证据是 docs-only，main backend仍 `ccccfc77c8c7a7dc78e59707830e12bdd15d677d`。先前1946 PASS属于这个未变运行树，本波没有新full；绝不能移植为 changed candidate 的验证。Product/FrontendV3、ArchitectureV11、PlanV8与55冻结正文保持。

生产 grant0、实际 quote POST0、私有 quarantine 原字节读取/复制0、BodyStore写入0。精确 v1 结构及issuerAcct有界风险决定保持，正式角色UNKNOWN且禁止业务使用。SOURCE05业务10required仍阻断、TIME_ONLY_UNZONED、正常周期0；BodyStore仍独立 NOT_ADMITTED，SOURCE05 NOT_PASS，WU017未实施。scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/9 UNCLAIMED，server NOT_AUTHORIZED。

机器记录、五份审查精确 SHA/字节、测试/失败材料hash与冻结核验见 [paired JSON](SOURCE05-wave8-transport-stopped-20261014.json)。后续仅继续独立可用的源证据工作并返回本停止状态；不从此报告推导修复/采集/scheduler/release授权。
