# WU041/WU042 非生产试运行与一个月观察设计

Owner已选择trial-profile而非“先交独立副本再按formal全部完成”；不采用用一个月无报错取代独立副本/生产授权的方案。采用既有native Linux技术栈，合成资产、现已准入公开来源和现主机/IP/ACL，不新增付费资源。

先发布UDR011/BCR011/ACR024/IPCR021，再按两个外部只读审计补齐release层和运行层。WU041需要79正反例+AT20+RC02跨层实际HTTP持久化/浏览器映射、oracle与最终RC fail-closed runner。旧3473+107重叠105，新集合预计3475但未fresh采集；不可相加为3580。最终新代码/测试必须在Linux运行完整适用后端、前端lint/typecheck/build/Vitest/Playwright，原失败/skip/版本不改。

WU042需要明确handler/activation装配、逐slot真实日期和幂等重算、月profile兼容原7日、完整worker停止闭包、总体budget、真实LOCAL_ONLY加密恢复、监测/日报。quote无同query/UI/raw hash证据不可用today伪造，unadmitted来源不启；所有trial声明能力需真实覆盖，未闭合则不准入。风险/数据/维护状态独立。

建议活动上限web512MiB/45%、Caddy160/15%、scheduler256/32%、guard32/5%、expiry16/1%、monitor32/2%，总1008MiB/100%，仍需实测；共同业务slice992MiB/99%，紧急停止处理器16MiB/1%在该slice外，避免业务OOM阻止停止。backup/restore与worker互斥借用其额度。Caddy唯一capability及NoNewPrivileges例外不扩大，其他进程非root与NNP保持。临时CI/演练沿用已批准隔离测试scope预算与无路由namespace；不作为常驻额外预算。

真实操作绑定exactRC/root/job/source及限次时限，破坏/GC/损坏用专用合成演练根，好包保留，不覆盖live库。测试age私钥与formal私钥区分，私钥不常驻host，仅测试恢复期使用后移除精确临时文件。CURRENT backup包与新目录恢复执行真实age，按业务immutable哈希及明确sanitize差异比对，不要求清session/禁jobs后的DB字节相同。

一个日历月从两WU trial验收完成、受审部署及真实start event开始；Owner本次已预授权该事件起算。到期停业务保留数据日志。主机monitor独立于Codex，现对话hourly heartbeat读摘要并只通知有意义变化，当前创建不算试运行起点。月末报告不代替039/043/044。

