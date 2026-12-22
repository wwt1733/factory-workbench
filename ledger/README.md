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

## 核对库存回放

工作台的“库存预留”页面可逐步检查[样例快照](replay.json)。它使用真实本机接口记录的合成数据，切换步骤时不发送新预留请求。[查看截图](../docs/stock.png) 或 [下载离线演示](https://github.com/wwt1733/factory-workbench/raw/refs/heads/main/docs/demo.html)。

在仓库根目录运行以下命令即可验证回放是否仍与 Java 服务一致。录制工具启动独立进程，绑定临时本机端口，使用全新的 H2 数据库。执行完毕后自动关闭该进程。

```sh
mvn -f ledger/pom.xml package
python ledger/capture.py --check
```

移除 `--check` 将重新录制。更新后运行 `python export_demo.py docs/demo.html` 以更新离线文件。演示库与并发测试的初始数量不同，演示库有 30 件可以分配，测试库为 24 件。

| 录制动作 | HTTP | 可分配库存 | 检查点 |
| --- | ---: | ---: | --- |
| 初始查询 | 200 | 30 | 两个不可用批次被排除 |
| D-71 预留 9 件 | 200 | 21 | 从 L-02 与 L-03 分配 7 件和 2 件 |
| 重放相同请求 | 200 | 21 | 回执相同 |
| 同一单号改为 8 件 | 409 | 21 | 保留原单 |
| D-72 预留 22 件 | 409 | 21 | 逐批余额无变化 |
| 释放 D-71 | 200 | 30 | 分配明细仍可查 |
| 重复释放 | 200 | 30 | 未重复增加库存 |
| 重试最初请求 | 200 | 30 | 原回执仍为已释放 |
