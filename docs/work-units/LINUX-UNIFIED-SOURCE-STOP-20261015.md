# Linux unified source infrastructure — 新根 STOP

本记录是失败/封存事实，不是 transport、BodyStore、SOURCE 或 WU 准入。用户指令SHA256 `698f5a68e47319f476aa0148df4d9f2c33af25843a8cfd7e097bc03115c9efc2`；完整机器记录见[JSON](LINUX-UNIFIED-SOURCE-STOP-20261015.json)。fresh exact 独立准确性审查尚待进行；后续回执单独绑定本 Work，不改原失败。

起点 main `d6a31d4a48b361e633db50468322e0d957af1370`；治理及两组受审来源证据集成后 main `3af3f0df6386575bee62f27501dafcab916dc483`。新运行实现根 `40e20bfd1e243dcb50b86f826e48102d036cfbd9`；停止候选HEAD `5ff63ce7c7c8e363b7259c8ad7b454767a82f956`，candidate backend `2d77a1a82f76819c19fe3298a601be3f1786b537`，已普通push同名归档分支 `linux-source-preflight-20261015`，不更名。main backend仍 `ccccfc77c8c7a7dc78e59707830e12bdd15d677d`，运行候选未集成。旧四个STOP根及event归档head均原样保留。

| 次数 | 真实平台无关缺陷 | 处理及证据 |
| --- | --- | --- |
| 1 | 已持久BLOCKED的未知反馈被当作数据库异常，PROTOCOL/SIZE误报PERSISTENCE | 初始26PASS/3FAIL的三个断言同一分类原因计一次；FeedbackBlocked区分后定向6PASS/exit0。 |
| 2 | HTTP成功在adapter/schema/accepted snapshot之前提前更新来源last_success | 1FAIL/exit1；深入区分网络完成与语义发布，另存last_transport_success；定向2PASS/exit0。 |
| 3 | claim事务已观察02:01，commit后wall回退02:00:30，最终路径仍调用一次sendall | 1FAIL/exit1；立即永久STOP，无第四修复或重试。 |

第三项使用实际SQLite/候选协调和运输代码、受控clock及记录sendall的合成连接；证明平台无关授权逻辑错误，**不是实际ChinaBond/官方网络发包观察**。latest claim UTC `2026-10-15T02:01:00Z`，应用write调用 UTC `02:00:30Z` / monotonic161.0。SendClaim仅带reserve时间，claim未推进已见wall最高值；运输层在commit返回后重取更低floor，遗失较晚已观察时间。该缺陷不是winreg/ACL/路径/Windows API问题，因此不得用Windows开发标签排除生产相关性。

依用户对新实施根的三次真实生产相关失败上限，累计3后封存；不按不同cause拆根逃避STOP。缺失功能/fixture预期RED、环境与外部源失败另列，不算三项。现有候选尚未成为完整preflight-ready实现；本记录也不把预期RED计入失败数量。

Linux环境真实可用：[Ubuntu CI运行](https://github.com/xqc2098948451-byte/Personal-Asset-Management/actions/runs/38709028418)在CI-only commit5242071成功，Python3.13.16/SQLite3.45.1/OpenSSL3.0.13，锁定依赖安装且1946测试仅COLLECTED。它先于新运行根，绝不证明新策略/运输已在Linux通过。当前停止原因不是LINUX_ADMISSION_ENVIRONMENT_MISSING。37策略/进程定向PASS为Windows开发的中间候选；后续代码变化后不继承为最终候选结果。TLS keylog只完成中间Windows构造层用例；真实Linux TLS/GET/POST、安全全矩阵尚未运行。最后结果是上述1FAIL；新完整backend、独立runtime安全审查、transport admission均未获得。

第三次后仅冻结现有代码/失败测试、为archive push加CI false guard和skip-ci信息，普通push；无修复、无再测、无adapter/BodyStore/WU实施、无新根或runtime集成。全部日志hash/size在JSON。archive guard不是runtime修复；唯一成功CI仍为旧5242071环境探针。

SOURCE02/05 NOT_PASS，BodyStore/transport NOT_ADMITTED，014/016/017/020未实施、020NOT_ELIGIBLE；scheduler/cleanupDISABLED；Figma031..038HOLD，Release/DeploymentNOT_PASSED，Gate8/9UNCLAIMED，serverNOT_AUTHORIZED。只继续受审docs汇总与最终main/remote/clean/66冻结seal。
