# Nasdaq100 final13 独立准确性复核

**结论：PASS。该结论评价本轮部分闭合研究的准确性，不代表 Nasdaq100 已闭合或 SOURCE02 可准入。**

仅离线读取候选及原始证据；未联网，未修改实现或研究数据，仅写入本复核 JSON 和 Markdown。独立从 source commit 的79行筛出13条，并复核全部89份冻结候选的 SHA256。

- 来源提交：`6369338e75c6e98c4972b824e32a8c62ccbfdd70`
- 候选清单：`FUND-NASDAQ100-DIRECT-SALES-FINAL-20261018-review-candidate.json`
- 候选清单 SHA256：`b363e08873f28e67fa094b1d72f29410f803047520dd4ef730dc1706862a2569`
- 输入 CSV SHA256：`4ffcf4a641a8133081e7c08ec661ebdf07a2b1fcd6110cef0e5609fe7be7b61d`
- 完整79行 SHA256：`9520f9dacec22fa87054b587f04a1450e5f46e33e24e8b76b73b8f8e2fb85968`

| 检查 | 结论 |
|---|---|
| 1. 输入仅最新 Nasdaq100 未决13份额 | PASS |
| 2. S&P500无新增业务研究 | PASS |
| 3. 其余66行全部原字段不变 | PASS |
| 4. 未错误复用DNS/fake-IP阻断 | PASS |
| 5. 确定性官方定位优先 | PASS |
| 6. 动态页面缺字段未等同无证据 | PASS |
| 7. 精确份额与管理人自营直销分别绑定 | PASS |
| 8. 申购状态公告时间链正确 | PASS |
| 9. 限额范围与资格分开 | PASS |
| 10. 第三方业务来源为0 | PASS |
| 11. 无WAF或安全绕过 | PASS |
| 12. 10项Owner任务均为精确官方页面 | PASS |
| 13. 79行守恒，代码唯一 | PASS |
| 14. eligible由完整79行重建 | PASS |
| 15. NAV仅含24条available且SOURCE01精确连接 | PASS |
| 16. SOURCE02保持NOT_PASS，保护字段及生产代码未变 | PASS |

最终 Nasdaq100：19条可用、27条暂时排除、2条不适格、10条未决。完整79行：24条可用、43条暂时排除、2条不适格、10条未决。S&P500未决为0。eligible与NAV输入均为24行；SOURCE01共6份合约，精确覆盖其中3条，21条仍需NAV来源。

本轮闭合天弘3条：018043、018044自2026-09-21暂停；022525维持正数限额开放。直接目视核对天弘两份公告共4页及华泰公告3页。天弘D的100元日累计原文边界仍按PARTIAL保留，没有套用S&P500的1元最低额。

剩余未决：广发5条为STATUS_BINDING_INSUFFICIENT，华泰3条为OFFICIAL_SOURCE_CONFLICT，宝盈2条为TLS_OR_TRANSPORT_FAILURE。广发未读公告正文和disabled按钮未被提升为已证暂停；华泰直销起购10元与最新上限5元的冲突未被强行判可买；宝盈访问失败未被判不适格。全部10条都有精确官方URL和需查看的字段。

网络统计按口径复核：7次有记录的HTTP尝试（成功2、失败5），15次浏览器顶层导航，2次附件操作；浏览器实际wire请求数及自动资源请求数不可见。新原始响应体7份、复用1份，派生AX/文本/PNG及重命名PDF未重复计下载。HTTP未安排重试。

冻结前发现的NAV结果引用问题已修正：24条均引用完整79行CSV中的对应代码，当前候选已复验。当前无须修改的复核发现。

华泰PDF原始startxref/EOF警告保留，3页均完成渲染目视核对。未决10条、天弘D限额边界、浏览器计数口径及生产准入限制均在JSON详细记录。

NASDAQ100_CURRENT_DIRECT_SALES_SCOPE = PARTIAL；SOURCE02_STATUS = NOT_PASS。PUSH与MERGE均未执行。
