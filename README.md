# Factory Workbench

面向工厂和供应链的工程作品集。仓库以模拟数据演示软件设计、边界条件与验证路径。

初始设计、代码、测试和说明由 **OpenAI Codex** 根据作品集需求生成，部分模块以明确署名的开源示例为基础。所有数据为合成数据。这里不包含真实客户、生产系统或个人求职资料。

- [Lot Ledger](ledger/) 用 Spring Boot、JDBC 事务与 H2 验证批次预留和释放。
- [Delivery](delivery/) 用 SQLite 从乱序签收事件重建交付指标。

示例代码采用 [Apache License 2.0](LICENSE)。
