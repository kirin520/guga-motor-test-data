# 右轮 10 rpm 起动与同向速度阶跃

试验日期为 2026-12-09。右轮使用 PCB1.4 Product 固件 2.0.1-dev-pcb1.4（ed4f8ba）、前馈＋PI 和固定 GMR 测速窗口。通过主控 CAN 转发向右轮节点下发双向速度目标。试验前后配置一致，供电电压未记录。

静止起动正反各 5 次，每次约 5.2 秒。正转 MT 峰值 12.51～21.58 rpm，反转 MT 峰值幅值 17.66～19.32 rpm。节点的专用低速起动辅助启用范围为 2～4 rpm，本组没有进入该状态。

转动中正反各完成 3 组 10 → 20 → 10 rpm，每个速度平台约 4 秒。升速时 MT 峰值为 24.66～24.90 rpm，降速时 MT 最低值为 2.68～4.70 rpm。保留了先前因平台波动而未发送阶跃的 3 个试次。目录以 -retry 结尾的试次采用 0.85 秒窗口评价平台，要求平均速度为 9～11 rpm、标准差不超过 0.70 rpm、各样本位于 8～12 rpm。

**分析与后续试验：**[速度控制分析过程、结论和下一轮测试计划](CONTROL_ANALYSIS_AND_TEST_PLAN.md)。包含数据复核、内环参考异常、起动延迟、慢修正 ON/OFF 对照、标定和验收指标。

![正反起动和同向速度阶跃曲线](right-startup-and-speed-steps.png)

| 文件 | 用途 |
| --- | --- |
| [round-summary.json](round-summary.json) | 按方向和阶跃汇总的范围、中位数、有效试次数和补测条件。 |
| [results.json](results.json) | 逐次计算结果，包含达到 90% 阶跃量的时间、速度极值、末段平均值和标准差。 |
| [right-before.json](right-before.json)、[right-after.json](right-after.json) | 试验前后的节点参数快照。 |
| 各试次的 feedback.jsonl、trial.json、trace.json | 连续反馈、有时间戳的目标及停机记录、短时片内数据。 |

feedback.jsonl 中的 outputMilliRpm 是节点 MT 输出轴测速，motorMilliRpm 是 GMR 电机轴测速，positionCount 是 MT 累计位移计数，每圈 32768 个计数。GMR 速度除以 28.24735 可折算成输出轴转速。连续反馈名义周期为 10 ms，片内记录名义周期为 5 ms，每窗最多 36 行。速度极值以节点时间对齐，绘图把反转换成同向幅值。持续起转以同向轮速达到 0.8 rpm 并持续至少 90 ms 判定。稳定时间以轮速进入目标 ±10% 后保持到该平台结束、连续至少 0.5 秒判定。

可用 Python 运行 [analyze.py](analyze.py) 从反馈和时间戳重新计算结果，安装 matplotlib 后可用 [plot.py](plot.py) 重绘曲线。
