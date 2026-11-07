# 2026-11-07 日历排期发布工具模板

这里固化本轮本地受审工具，以便核对及复现准备过程。应用运行时入口不在此目录。

不得直接重放旧stage/controller。每个操作必须从当前只读主机基线、新建候选及私有目录重新冻结输入，取得精确独立审查，并在串行部署窗口、有效时间内单次执行。模板的路径和历史绑定仅适用于本轮非生产主机及原S/E，不能用于新环境。

原生角色证明区分 prospective loader/scope graph 与真实业务运行；intraday冷进程只安装一次风险包，不放宽产品一次性装载防护。controller保持64MiB标准库进程，policy/cursor写入使用独立384MiB子进程。

本地有限验证：`python test_tools.py`。这不代表原生角色、实际发布、来源采集或备份恢复已通过。实际封签、收据和失败记录在任务私有目录，项目记录见[实施说明](../../../docs/implementation/CALENDAR-BOUND-SCHEDULE-CAPACITY-20261107.md)。
