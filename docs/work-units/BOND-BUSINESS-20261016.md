# 债券业务第二轮静态收敛（2026-10-16）

本包以 `4cc99760f171072368fcfbf7fe246827939eff7e` 为起点，仅新增文档和仓库外官方静态证据。provider/ABC0002/CNY/投资者买卖方向/full price/per100/curTimeStr发布事件含义继承，未重开。

原8项 `DOCUMENT_PATH_REMAINS` 的具体公开路径已检查并逐项记录；9项整体均为 `OBSERVATION_REQUIRED_FOR_FINAL_CONFIRMATION`，没有宣称9项实证已闭合。正常双边报价、可暂停/禁交易期、银行服务窗口/日历及网站可能中断等业务事实分别闭合；异常raw编码继续withhold。

| 项 | 最终语义状态 | 当前受支持表达 |
|---|---|---|
| row business date | OBSERVATION_REQUIRED | NOT_ESTABLISHED |
| request→row date binding | OBSERVATION_REQUIRED | 仅请求日期意图 |
| curTimeStr timezone | OBSERVATION_REQUIRED | TIME_ONLY_UNZONED |
| empty/no quote | OBSERVATION_REQUIRED | EMPTY_RESULT_UNDIFFERENTIATED |
| one-sided | OBSERVATION_REQUIRED | 正常双边已知，异常映射未知 |
| suspension/unavailable | OBSERVATION_REQUIRED | 暂停/禁交易期已知，API映射未知 |
| stale/previous | OBSERVATION_REQUIRED | NOT_EVALUABLE |
| normal publication cycles | OBSERVATION_REQUIRED | QUALIFIED_CYCLES=0 |
| holiday/non-trading | OBSERVATION_REQUIRED | 日历/服务窗口已知，API映射未知 |

静态GET成功24、超限终止1（教育提示图片，未保存且不重试）；7批27条exact搜索。原2002规则只保留命名规范线索，不主张现行适用。2024柜台通知延续2016未尽事项，仍未给public dbiw字段合同。当前接口服务唯一链接V3.1市场成员专线/XML直联，受限技术文档需注册/协议/申领，未获取。公开产品自己的规则目录只列2条储蓄国债规则，FAQ/overview/现券目录显示0条。搜索无结果、图片超限及未取得受限技术文档均不是文档不存在证明。没有剩余已知、具体、尚未检查的匿名公开字段合同URL；未来新官方路径应增量复核。

`requested_date`、`row_business_date`、`publication_time`、`publication_timezone`、`fetched_at` 分开；未知是带reason/evidence的合法观察表达。冻结Plan仍不允许用TIME_ONLY_UNZONED制造date/zone/FRESH，未删除timezone语义前置。side/quote状态只有已证明mapping才能赋值；freshness统一 `FRESH / STALE / NOT_EVALUABLE`。

真实事件计数必须证明同券/同机构两次来源发布及至少一次转变；hash、price、fetched_at变化本身均不计数。9项最小观察合同只是未来证据要求，不能授权执行，有限样本也不证明普遍API行为。若没有来源日期/时区/事件身份，观察可返回INCONCLUSIVE而不能补造。

`BOND_BUSINESS=PARTIAL`，`TERMS=APPLICABLE_RESTRICTION_FOUND`。[精确root条款包](BOND-TERMS-WAVE2-20261016.json)已绑定：用户曾签约且未正式解约，尚无已确立的银行书面用途授权；不作非party豁免。受影响ABC/0002报价获取/复制/规范化加工/运营快照留存继续withhold，风险接受不能覆盖明示禁止。`USER_DECISION_REQUIRED=YES`仅指合法路径选择/授权证据，不能接受风险就解锁。SOURCE-05仍NOT_PASS；transport/BodyStore未准入，WU014/016/017/020未实施，scheduler/cleanup未启用。

本轮quote POST、业务API、private quote raw读取/重放、观察、runtime/STOP修改及backend tests均为0。普通Work提交须交fresh exact独立review；本作者包不是review PASS。

关联文件：[逐项穷尽日志](BOND-STATIC-PATH-EXHAUSTION-20261016.json)、[业务矩阵](BOND-BUSINESS-20261016.json)、[证据目录](BOND-EVIDENCE-CATALOG-20261016.json)、[领域合同](BOND-DOMAIN-CONTRACT-20261016.json)、[观察合同](BOND-OBSERVATION-MATRIX-20261016.json)。
