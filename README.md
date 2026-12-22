# Factory Workbench · 工厂运营实验室

一台设备要停机检修，哪几张订单会逾期？放宽质检预警后，每天会多出多少复检工作？当仓库两天后才收到签收更正，昨天的报表还能否还原？

本仓库用合成数据实现可复现的小型实验。工作台提供四个 Python 场景和一组 Java 接口回放。Java 库存服务可以单独运行。初版实现、测试和文档由 OpenAI Codex 生成。参考项目、改编范围和依赖见 [SOURCES.md](SOURCES.md)。

**[下载单文件演示](https://github.com/wwt1733/factory-workbench/raw/refs/heads/main/docs/demo.html)**　·　[样例结果](evidence.json)　·　[验收清单](ACCEPTANCE.md)　·　[运行方法](#run)

把 `demo.html` 保存到本地并用浏览器打开即可。试着切换“按录入顺序”和“按交期优化”，再把工位检修改成 24 分钟。离线版不联网计算，刷新后清空复核记录。

![同一批模拟工单在不同检修和交期条件下的时间线](docs/plan.png)

## 选择一个问题

| 想解决的问题 | 入口 | 默认样例中的核对点 |
| --- | --- | --- |
| 急单遇上检修，怎样排工序？ | [排程模型](planning/) · [验证器测试](tests/test_planning.py) | 5 张工单，按录入顺序的加权延误为 459，优化后为 11，最后完工时间由 110 分钟降至 83 分钟。 |
| 预警减少了多少漏检，又多出多少误报？ | [阈值实验](quality/) · [界面](docs/quality.png) | 350 个测试批次中，漏检由 42 降到 14，误报由 1 增至 69。 |
| 同一张订单多次回传怎么计算？ | [交付 SQL](delivery/) · [界面](docs/delivery.png) | 第 32 天，230 张到期订单中有 167 张按时足量签收。 |
| 哪些结论必须经人确认？ | [复核流程](review/) · [界面](docs/review.png) | 工具只查询数据。冲突测试中 8 个审核动作里只有一个生效。 |
| 怎样避免库存被重复扣减？ | [Java 库存服务](ledger/) · [回放](docs/stock.png) · [并发测试](ledger/src/test/java/dev/workbench/ledger/LedgerTest.java) | 在24 件合格库存的独立测试库内，同一单号提交 40 次只分配 1 件。 |
| 如何验证实时服务与离线回放？ | [工作台](studio/) · [浏览器测试](tests/browser_walkthrough.py) | 桌面和移动视口分别检查筛选、导出、复核及刷新。 |

这些数字用于复现特定输入下的结果，不能代表工厂实际产能、经济收益或线上吞吐量。排程与库存没有联动扣料，交付和质检的样本也相互独立。

<a id="run"></a>
## 在本地运行

Python 部分已在 Python 3.12 上验证。以下命令从仓库根目录运行。首次安装依赖需要联网。

```sh
python -m venv .venv
```

Windows PowerShell 使用 `.\.venv\Scripts\Activate.ps1`，macOS 或 Linux 使用 `source .venv/bin/activate`。若不激活环境，可将命令中的 `python` 换成虚拟环境内解释器的完整路径。

```sh
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

在本机浏览器打开 [工作台](http://127.0.0.1:8000/) 或 [接口文档](http://127.0.0.1:8000/docs)。第一次查看质检页面时，会在本机训练示例模型。复核记录默认写入运行目录下的 `reviews.db`，可以用 `WORKBENCH_DB` 指定其他文件。仅供本机演示，没有生产权限管理。请勿输入个人资料或生产数据。

“库存预留”页可查看独立 Java 服务实测的 8 个快照。演示库有 30 件可分配，重复提交后余额不变。验证方法见[回放记录](ledger/README.md)。

Java 服务需要 JDK 17 或更高版本及 Maven 3.9。可单独编译和运行，无需 Python。用 [示例请求](ledger/README.md) 发送一笔预留，再释放并重试。

```sh
mvn -f ledger/pom.xml test
mvn -f ledger/pom.xml spring-boot:run
```

## 核对结果

```sh
python -m pytest -q
python checks.py
python export_demo.py demo.html
python -m playwright install chromium
python -m tests.browser_walkthrough --demo demo.html
```

- `checks.py` 重建 [evidence.json](evidence.json)，可查看分仓明细、混淆矩阵和路由轨迹。固定随机种子便于对照结果。不同数值库和求解时间限制可能影响细节。
- 浏览器测试会启动临时服务并创建隔离数据库。如本机已有 Chrome，可将 `WORKBENCH_BROWSER` 指向其可执行文件，省略安装 Chromium 的步骤。
- `python export_demo.py docs/demo.html` 可以用最新源码更新仓库中的离线版。[回放机制](studio/README.md) 说明了两种模式的区别。
- 默认路由用本地规则与字符 TF-IDF。可选的 Ollama 适配器只接收意图枚举，协议使用模拟响应测试，未评估真实模型准确率。

## 来源与许可证

排程从 Google OR-Tools 的车间调度示例改编。仓库保留对应声明并采用 Apache-2.0。其他依赖遵循各自的许可证，具体见 [来源与改动](SOURCES.md)、[NOTICE](NOTICE) 及 [LICENSE](LICENSE)。
