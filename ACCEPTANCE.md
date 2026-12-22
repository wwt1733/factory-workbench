# 验收清单

演示只处理合成数据。每项需求都可以通过仓库中的命令重现。测试状态由执行日志确定，以下定义预期行为。

## 一、交付日报

仓管人员需要在观察日收工时核对仓库签收完整性。每张单只能出现一次。当前承诺只覆盖正向签收，退货与冲销留待另定口径。

| 编号 | 输入或操作 | 预期结果 | 自动化入口 |
|---|---|---|---|
| D01 | 到期前取消一张订单，另一张到期无签收 | 仅后一张入分母，状态为未签收 | test_cancellations_and_missing_legs |
| D02 | 订单应交 10 件。第 5 天可见 4 + 5 件，第 7 天补正第二张签收为 6 件 | 第 5 天缺 1 件，到第 7 天按已知更正算准时足量 | test_correction_only_visible_after_receipt |
| D03 | 同一事件同一版本重复，数量不同 | 阻断计算，提示回查事件来源 | test_same_version_conflict_rejected |
| D04 | 将全量消息复制三份并重排 | 统计结果和订单明细均不变 | test_duplicates_and_shuffling_do_not_change_result |
| D05 | 以第 32 天为观察日，筛选广州仓及迟到补齐 | 明细有 18 行。日期全量导出包含 230 单 | browser_walkthrough |

[交付测试](tests/test_delivery.py) 使用 `python -m pytest tests/test_delivery.py -q`。若 D02 失败，按事件编号核对修订版、实际到货日期与系统收件日期。

## 二、物料预留

仓管人员需要在重复操作、单据冲突和余量不足时保护批次数量。模拟服务退出后自动重置，禁止使用现场数据。

| 编号 | 输入或操作 | 预期结果 | 自动化入口 |
|---|---|---|---|
| L01 | 初始业务日为 2027-01-01，预留 9 件 | 跳过失效与冻结批次，按到期日期分配，跨两批 | skipHeldExpiredAndUseExpiryThenBatch |
| L02 | 独立测试库内可用 24 件，提交 25 件 | 拒绝预留，库存与单据回到提交前状态 | failingAfterPartialWritesRollsBackEveryTable |
| L03 | 同一物料与票号，更改数量重试 | 返回冲突，已成功的单据保持不变 | rejectTicketRebindingButAllowPerSkuReuse |
| L04 | 释放一张预留单两次，再次提交原请求 | 原批次余额恢复，原票号仍为取消 | stockConservedAfterDoubleCancelAndLateRetry |
| L05 | 8 个线程提交同一张预留单 40 次 | 回执可重复获得，库存只减少一件 | concurrentRetriesAllocateExactlyOnce |

[库存测试](ledger/src/test/java/dev/workbench/ledger/LedgerTest.java) 使用 `mvn -f ledger/pom.xml test`。演示库与单元测试使用的批次编号不同。对账时先确认所在环境、SKU、业务日、冻结与过期条件，再对照预留单和分配明细。

## 三、复核工作台

| 编号 | 操作 | 预期结果 | 自动化入口 |
|---|---|---|---|
| A01 | 提交同一请求键和相同输入，随后更换观察日 | 前两次获取同一单据，变更输入返回冲突 | test_retry_and_conflict |
| A02 | 两个或以上审核动作使用同一版本 | 仅一个决定生效，其余提示已处理 | test_concurrent_decisions_have_one_winner |
| A03 | 退回或采纳前只填空白 | 系统拒绝空意见 | test_lifecycle |
| A04 | 提交未知意图后尝试直接确认 | 记录停在待澄清，决策接口拒绝更改 | test_clarify_never_resolvable |

[复核测试](tests/test_review_api.py) 使用 `python -m pytest tests/test_review_api.py -q`。浏览器复核仅模拟意见记录，不触发发货、停机或库存变更。
