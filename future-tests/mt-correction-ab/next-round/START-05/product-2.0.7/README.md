# Product 2.0.7 右轮起动数据归档

本归档对应 PCB1.4 右轮节点 1 的架空起动试验，覆盖绝对目标轮速 ≥10 rpm 的五次独立采集。各试次从静止起动，目标保持 5 秒。试验使用原前馈和 PI、固定 GMR 测速，MT 慢修正关闭。母线电压和电机温度未记录，原始试次文件保留空值。[测试报告](../README.md)

| 实测编号 | 目标轮速 | 起动方式 | 反馈条数 | 控制诊断行数 | 事件数 |
| --- | ---: | --- | ---: | ---: | ---: |
| [start04r-001](retune-180/captures/start04r-001/) | −10 rpm | S70，180° 复测 | 612 | 142 | 10 |
| [start04r-002](retune-180/captures/start04r-002/) | −10 rpm | 原前馈＋PI，180° 复测 | 628 | 142 | 10 |
| [start05-003](speed-screen/captures/start05-003/) | +10 rpm | S75，90° 筛查 | 614 | 142 | 10 |
| [start05-005](speed-screen/captures/start05-005/) | +20 rpm | 原前馈＋PI，90° 筛查 | 626 | 142 | 10 |
| [start05-006](speed-screen/captures/start05-006/) | −20 rpm | 原前馈＋PI，90° 筛查 | 617 | 142 | 10 |

速度筛查的 `start05-004` 使用 `start04r-001` 的同一份记录。每个采集目录中的 `uart.jsonl` 保存串口原报文，`feedback.jsonl` 保存轮端反馈，`startup-diagnostics.json` 包含事件时间戳和逐周期控制分项。`trial.json` 记录工况、样本数和采集时序，控制读回和固件身份随试次保存。[180° 对照汇总](retune-180/summary.json) · [速度筛查汇总](speed-screen/summary.json) · [反向运动连续性检查](retune-180/motion-continuity.json)

## 固件与参数读回

烧录读回所用固件为 Product `2.0.7-dev-pcb1.4`，源码提交 `05607dfcebff11e594eac0a62c3f1d27b03ef97e`，BIN SHA-256 为 `006509d8cd7363e75edcb9e8da7ebcb637db08da944bd2f8524aa49d94320389`。[固件清单](retune-180/execution/20261210T122504-043211Z/firmware-manifest.json)

三批试验均核对了运行前后的参数导出、模型快照和控制项。结束时 MT 慢修正开启，正反独立起动辅助关闭，Flash 保存序号为 11，双轮为 0 rpm 且无故障。具体试次的测试设置见对应 `captures` 目录。[反向复测读回](retune-180/execution/20261210T122504-043211Z/) · [+10 rpm 筛查读回](speed-screen/execution/20261210T123208-819633Z/) · [±20 rpm 筛查读回](speed-screen/execution/20261210T123401-915452Z/)

## 数据来源与复核

- 固件工程中的原始目录为 `verification/start-04-retune-20261210/campaign` 和 `verification/start-05-20261210/campaign-207`。原始采集文件按仓库规范采用 LF 行尾。速度筛查的计划与汇总按本轮速度范围筛选，`sourceRetune` 改为归档内相对路径。保留行的实测值沿用原记录。[180° 复测试验计划](retune-180/plan.json) · [速度筛查试验计划](speed-screen/plan.json)
- 从归档副本重新解码 UART，逐条核对 3097 条轮端反馈、710 行控制诊断和 50 个事件。两组汇总中的试次指标逐字段与离线复算一致。[复核结果](raw-audit.json) · [文件 SHA-256](SHA256SUMS)
- 分析清单列出在固件工程中使用的脚本、SHA-256 及是否纳入该固件提交。对筛选后的速度数据，使用 `run_start_05_207.review` 从 `speed-screen/plan.json` 读取公开试次，并将 `sourceRetune` 解析为归档中的 `retune-180`。原工具的 `summarize` 入口校验完整台架计划。[分析脚本版本](analysis-tools.json)
