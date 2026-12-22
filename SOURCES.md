# 上游参考和改动边界

初版代码、文档与测试由 OpenAI Codex 编写。所有指标均来自本地合成样例。后续贡献以具体提交及对应测试为准。查看 [NOTICE](NOTICE) 和 [许可证](LICENSE)。

| 对应内容 | 参考与关系 | 本仓库的具体变化 |
| --- | --- | --- |
| 排产 | [Google OR-Tools 示例](https://github.com/google/or-tools/blob/253e3fb025737dff3fce60df7107b561b47f3970/ortools/sat/samples/minimal_jobshop_sat.py)，Apache-2.0，改编示例并调用求解器 | 从固定数据的最短总工期，改为可输入检修窗口与交期的加权延误优化。另实现顺序基线与独立结果检查器。 |
| 库存 | [Spring PetClinic](https://github.com/spring-projects/spring-petclinic/tree/3be767b4d6ebde5e331302c546d31a3e6884737c)，参考分层和集成测试方式 | 重新设计批次及分配明细，实际使用行锁、事务和并发测试。没有复制诊所领域代码。 |
| 交付 | [ERPNext](https://github.com/frappe/erpnext/tree/d97a5c0269503f2534d5ebc97454076808b3b7ce)，仅参考业务领域 | 从签收事件重新定义按观察日统计订单的口径，独立实现数据库、种子数据和 SQL，未使用 ERPNext 源码。 |
| 质检 | [scikit-learn 树模型特征重要性示例](https://github.com/scikit-learn/scikit-learn/blob/5411886ab8963512b2a8fa9949bd07ec5099dc03/examples/ensemble/plot_forest_importances.py)，调用 scikit-learn | 自行构造漂移与标签噪声，时间切分、选择复检阈值、报告错分代价与置换结果。 |
| 复核 | [LangGraph](https://github.com/langchain-ai/langgraph/tree/88bcebd3ffcc98d1ddc0ec80ce65283b8f43e99e)，依赖 | 由受限意图选择查询路径，人工决策权限留在独立事务内。 |
| 全栈和服务 | [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template/tree/7578e890e346fad139e34ce8900fd6b72ef7ccb1)，参考 API 与测试分层 | 采用原生浏览器页面、SQLite 和离线回放，自写接口与布局，未复制模板。 |
| 浏览器回归 | [Playwright](https://github.com/microsoft/playwright/tree/3e38e4b306c5b944b6efe854ab6c9c9a2f94b52a)，调用 Python 绑定 | 同时测试浏览器访问本地 API 和双击打开的离线快照，包括筛选、导出、决策和刷新后的差异。 |

链接用于固定查阅时的上游版本。实际安装版本由依赖清单和 Maven POM 决定。Apache-2.0 覆盖本仓库可授权的代码。上游库各自保留原许可证。
