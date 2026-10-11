# ADR-002 Frontend

Baseline: `ARCHITECTURE_BASELINE_V1`

Status: `ACCEPTED`（ARCHITECTURE_BASELINE_V1的选择已通过架构评审；不表示implementation已完成、dependency已安装、runtime已验证或server deployment已授权）

Requirement IDs: UI-001、UI-003、UI-005、UI-006。

## Choice

Vue3 Composition API + TypeScript + Vite + Vue Router + Element Plus2；静态build由Caddy提供，与Django同源。

## Alternatives considered

React/TypeScript + Ant Design；Django templates/HTMX；Next/Nuxt SSR。

## Why chosen

九页Dashboard以表单、typed参数、列表和图表为主，Vue/Element表单组件可减少自建基础控件，TypeScript区分不同状态类型。无需SEO或SSR，保留frontend独立构建即可。

## Trade-offs

多一个Node构建链；Element主题需遵守冻结视觉/留白，不能直接默认组件堆成高密度交易UI。UI不能维护第二套金融规则。

## Migration difficulty

中。DTO与金融计算在server，替换UI组件库较低成本；更换Vue到React需重写组件/路由和交互测试。产品九导航与字段不随框架变化。

## Evidence and validation boundary

[Vue官方](https://vuejs.org/guide/introduction.html)、[Vite官方](https://vite.dev/guide/)、[Element Plus设计](https://element-plus.org/en-US/guide/design.html)。

官方资料仅支持技术候选方向，本阶段未安装依赖、验证整套兼容性或通过运行验收；未来锁定维护版本并完成[测试与本地Gate](../10-testing-strategy.md)。产品规则、历史事实和服务器九级Gate不随技术选择改变。
