# Lot Ledger • 批次库存预留服务

一张拣货单会跨多个物料批次。网络重试、部分扣减后失败和重复释放都可能破坏库存守恒。这里用可重放的订单和 H2 内存数据库验证这三类边界。初始版本由 OpenAI Codex 生成并执行本地测试，数据全部为模拟数据。

## 运行

在此目录执行 `mvn test` 或 `mvn spring-boot:run`。需要 JDK 17 或更高版本及 Maven 3.9。服务只监听本机 8081 端口，退出后重置数据。

```sh
curl http://127.0.0.1:8081/api/stock/RESIN
curl -X POST http://127.0.0.1:8081/api/stock/RESIN/reservations -H "Content-Type: application/json" -d '{"ticket":"D-71","quantity":9,"day":"2027-01-01"}'
curl -X POST http://127.0.0.1:8081/api/stock/RESIN/reservations/D-71/release
```

PowerShell 可直接使用 [演示脚本](example.ps1)。预期先分配 L-02 的 7 件，再分配 L-03 的 2 件。L-00 当天失效，L-01 因质量冻结而排除。释放后再次提交原请求，返回已释放的回执。

## 事务设计

- 每个 SKU 一条主记录。先为主记录加行锁，再核对单号，最后按失效日期、批次号分配可用库存。同一 SKU 的写入串行，跨 SKU 不共用应用级全局锁。
- 业务键为 SKU 和 ticket 的组合。数量或业务日变化返回 409。库存不足也返回 409，整笔事务回滚。未知物料或单号返回 404，请求校验失败返回 400。
- 释放保留原批次分配明细以供核对。批次回执按编号排列。每次占用均须满足可用数下限。
- 业务日由演示请求传入，失效日当天不可用。真实系统还要校验业务时钟、权限、跨库一致性与实盘库存。

## 验证

[LedgerTest](src/test/java/dev/workbench/ledger/LedgerTest.java) 单独初始化 24 件合格库存、20 件过期库存及 10 件冻结库存。8 个线程并发提交 40 个独立单号，只允许成功 24 个。重置后改用相同票号，40 个请求均得到回执，仅扣 1 件。[ApiTest](src/test/java/dev/workbench/ledger/ApiTest.java) 在随机本地端口上验证 HTTP 语义。

架构参考 [Spring PetClinic](https://github.com/spring-projects/spring-petclinic) 的 Spring 分层与测试组织方式，库存和事务逻辑重新实现。未引入其业务代码。当前验证仅覆盖单实例 H2，不推断生产系统吞吐量。
