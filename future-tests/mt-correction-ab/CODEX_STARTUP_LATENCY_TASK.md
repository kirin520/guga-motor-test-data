# 本机 Codex 任务书：定位与优化首次 START → PWM 的约 58 ms 等待

> **历史任务入口，更新于 2026-12-10：**后续 Product 2.0.4/2.0.5 的记录已显示首次 PWM 写入等待明显缩短，原约 58 ms 不再列为当前 P0。当前开发请先读 [Product 2.0.7 / START-05 后续计划](next-round/START-05/NEXT_DEVELOPMENT_PLAN.md)。下文保留 2.0.3 当时的证据、排查方法和原任务，不代表现在仍需从头执行。
>
> 原始制定状态：待本机源码核查、修复与重新上板验收。
>
> 证据：[Product 2.0.3 实验报告](../../2026-12-09/right-startup-product-2.0.3/README.md) · [实测时间戳与汇总](../../2026-12-09/right-startup-product-2.0.3/bench-summary.json)。
>
> 实测固件：`2.0.3-dev-pcb1.4`，固件源码提交 `848f3030100c42b2f251028cafac56776381d644`，右轮 PCB1.4 节点 ID 1；测试数据版本 `c88dad7`。
>
> **操作目标：本机 Codex 先确认具体代码原因，再实施最小修复、构建和回归。不要猜测原因后直接去掉所有等待。**

## 1. 已由日志验证的事实

单位 ms，同一节点微秒时钟；每列分别来自四条完整闭环起动数据。

| 时间间隔 | 正向原参数 | 正向候选 | 反向原参数 | 反向候选 |
| --- | ---: | ---: | ---: | ---: |
| `targetAcceptUs→startRxUs` | 30.105 | 55.590 | 35.110 | 48.994 |
| `startRxUs→runAuthorizedUs` | 0.182 | 0.182 | 0.190 | 0.190 |
| **`runAuthorizedUs→bridgePrepareUs`** | **58.504** | **56.469** | **58.148** | **58.441** |
| `bridgePrepareUs→firstPwmWriteUs` | 0.014 | 0.013 | 0.014 | 0.014 |
| **`startRxUs→firstPwmWriteUs`** | **58.700** | **56.664** | **58.352** | **58.645** |
| `firstPwmWriteUs→firstPwmAppliedUs` | 4.983 | 4.988 | 4.713 | 4.714 |
| `firstPwmAppliedUs→sustainedMotionUs` | 654.008 | 49.071 | 40.188 | 80.074 |

解释边界：

- **第一段 30～56 ms**：目标预置已经被节点接受，但 START 帧稍后才到。这个间隔涉及主控/串口/脚本的指令序列，不能归因于节点执行 START 太慢。
- **第二段 56～59 ms：首要排查对象**。节点 START 被接收、运行权在约 0.18 ms 内授权，但要等待到 `bridgePrepareUs` 才开始驱动准备。这部分不是 CAN 位传输时延，更不是机械静摩擦起转时间。
- **第三段约 5 ms**：`firstPwmAppliedUs` 比 `firstPwmWriteUs` 晚 4.7～5.0 ms。先查**事件定义**，它可能是下一控制周期检测到“已施加”的时间。PWM 20 kHz 一个周期只有 50 μs，因此**不能未经示波器或 GPIO 证据就称“硬件要 5 ms 才更新 PWM”**。
- **第四段几十到几百 ms**：PWM 已有输出后才建立持续运动，属于另一项起动扭矩/前馈与积分接管问题。它不能与 START 到 PWM 的时间混在一起。本任务暂不修改起动参数，以便隔离改动效果。

## 2. Codex 先读源码，构造完整调用链

可能存在的本地项目：`guga-motor-node-v2`（以真实工作树为准）、主控 `gugapi-can-dual-motor` 和其上位机/测试脚本。此数据仓库没有包含这些工程的可执行源码，**不要把这个报告中的假说当成已通过代码核查的根因**。

先记录 `git status --short`、`git rev-parse HEAD` 和固件构建信息，不覆盖未提交改动。按实际源码文件查找：

1. CAN 接收与目标预置、START 解析和运行授权：候选 `product_can.c`、`node_state.c`、`node_commands.c`。
2. 授权后的首个非零参考/请求与调度：候选 `product_main.c`、`motor_node.c`、`speed_pi.c`、`output_velocity.c`。
3. 驱动准备、桥状态、首次寄存器写入、施加状态的定义：候选 `motor_control.c`、`drive_history.c`。
4. 主控先下速度目标、再发送 START 的逻辑和状态轮询：主控 CAN 管理和 bench 采集工具。

在代码里核对关键状态与定时器：是否有约 50 ms 的初始等待、5 ms 控制调度、参考斜坡门槛、测速有效性/窗口等待、休眠/唤醒、方向仲裁、旧会话隔离或双轮同步准备。**这些都是待核实的可能性，不是既定原因。**

必须交付带文件名/函数/行号的时序链：

`START frame received → run authorized → first nonzero speed reference → first nonzero controller request → bridge PREPARE → first PWM register write → first observed applied`。

关键问题是：**为何已经授权后，还要经过约 56～59 ms 才进入桥准备？哪个状态、条件或计时器造成的？这是否真的必要？**

## 3. 如果现有事件不足以定位，最小化补充观测

2.0.3 已有 `targetAcceptUs`、`startRxUs`、`runAuthorizedUs`、`bridgePrepareUs`、`firstPwmWriteUs`、`firstPwmAppliedUs`、`sustainedMotionUs`。在此基础上优先补：

- `first_nonzero_ramped_reference_us` / `first_nonzero_inner_reference_us`
- `first_nonzero_pwm_request_us` / `drive_start_request_us`
- `startup_wait_reason` 或 `first_drive_block_reason`，以及每种真实状态的枚举定义

全部采用相同的 MCU 时钟，使用 START 序号隔离不同动作，记录时不得影响正常 5 ms 控制周期。将 `authorized→reference`、`reference→request`、`request→prepare`、`prepare→write` 分别量化。

## 4. 只针对已证实的原因做最小修复

- 若是**主控/脚本在预置目标后等待 ACK、状态查询才发 START**：优化这一段发送顺序，保留原有节点 ID、会话令牌、双轮同步保证；分开统计 `targetAccept→START_rx`。
- 若是**非必要的固定 50 ms 延时**：核对设计原因，删除/缩短冗余部分；必要的驱动准备、硬件启动与授权门槛必须保留。
- 若是**首次速度斜坡/浮点量化/参考低于起动门槛**：调整产生首个非零参考和请求的时序，但保留加减速度与输出变化率约束，不绕过正常闭环。
- 若是**等待 GMR 固定测速窗口/MT 慢环有效性**：判断首次运动时是否误用只有电机转起来才可能满足的条件；不允许无反馈无限制驱动。
- 若是**驱动状态 PREPARE、nSLEEP/PH/EN 时序**：核对具体硬件模式与数据手册，再优化先后关系；不能提前施加未授权 PWM。
- 若是 **`firstPwmAppliedUs` 记录语义** 而非物理延迟：修正命名和文档，不把日志时间当作引脚时序；真实电气时刻另用引脚采集验证。

**本任务不改 PI、前馈、MT 慢修正、PWM 上限、GMR 测速配置或起动补偿策略。**若必须改动，先单独解释原因并拆分提交。

## 5. 回归与验收标准

1. 离线/自动回归覆盖：暂存非零目标但未 START 时不可驱动；合法 START 首次驱动；持续运行中 10→20→10 的快速更新；旧目标、重复 START、方向/状态异常不造成越权输出。保持原 STOP/ESTOP/失联状态准入不变（不需要单独扩展安全性能试验）。
2. 构建 Product 和 Service；存源码 commit、固件哈希、调度周期、参数快照；若未连接实板标注“仅离线通过”。
3. 实机若可用：右轮架空，正反各至少 3 次，从静止发送 10 rpm，保持旧版完全相同的测试命令与授权策略；记录前表全部事件，并核验 PWM 后到持续运动的时间没有恶化。再各做一组 10→20→10 rpm 验证正常运行响应未回退。
4. 仅将**`startRxUs→firstPwmWriteUs`**作为本次节点首次驱动时延的主要验收值；将 `targetAccept→START_rx` 作为独立的主控/工具指标；将 `firstPwmAppliedUs` 与物理引脚区分。
5. 研发目标（不代表当前已达到）：在已确认保留必要硬件等待条件下，**`START_rx→first_pwm_write ≤15 ms`**；如果达不到，提交剩余延时的明确代码/硬件理由，绝不为达标绕过授权、驱动准备或原有限制。

## 6. 提交与结果回传

Codex 需输出：

- 根因定位报告：实际代码路径、造成每段时间的条件、证据与根因结论；
- 修复 diff 与可回退方法；
- 编译、离线回归、实机（若可用）结果及新旧时间统计；
- 源码修改优先提交到真正的节点源代码仓库/分支，**本测试数据仓库只追加报告和新试次，不覆盖旧数据**；
- 未能连接电脑/板卡时如实说明，不要声称上板成功。

完成 LATENCY-01 后，**还需要按 [NEXT_EXPERIMENT_PROTOCOL.md](NEXT_EXPERIMENT_PROTOCOL.md) 完成三项明确的后续开发任务**。前馈重复性验证先于起动策略定稿，起动策略和 MT 慢修正必须分别实现、分别复测：

1. **FFW-01｜前馈候选重复性**：使用 2.0.3 读回及 [候选文件](../../2026-12-09/right-startup-product-2.0.3/maintenance-calibration/feedforward-candidate-refined.json)，在正反 × MT 原始 0°/90°/180° 下按“原设置/候选 RAM 参数”交替复测，每组至少 3 条独立起动。正向候选仅为增益 `0x0406=7393`、偏置 `0x0407=24‰`；反向候选仅为 `0x080D=30‰`（其余不变）。原正向为 6721/25‰，原反向偏置 26‰。比较 PWM→持续起转、前 2 秒峰值/IAE、稳态与异常。**不得仅凭单次效果写入 Flash**。先复验 2.0.3 的 MT ON 条件；若后续 S 使用 MT OFF，再单独复验同一前馈在 OFF 下的表现。
2. **START-02｜独立起动策略 S**：在已选定的**同一套前馈**下，MT 修正 OFF，B 与 S 只改变起动逻辑。采用正反候选起动 PWM（目前仅有 +75‰、−70‰ 的有限架空标定证据，须根据新数据确认），加入受限短时起动补偿、GMR+MT 持续运动判定、积分冻结/匹配无扰接管、起转后再次掉速的状态处理。按 B→S→S→B 同角度对照，记录延迟、峰值、IAE、积分与请求/实际 PWM，不能与前馈参数修改混在一起。
3. **TRIM-01｜新版 MT 慢修正 C**：先单独比较 B 与 C 的 **10→20→10 rpm 运动中阶跃**，避免 P/I 修正总量让内环参考短时追到约 23 或 7 rpm；明确限制**总修正**，分段启用并无扰恢复。以峰谷、首 1 秒 IAE 和修正切换连续性判断；起动 S 未验收时不做 S+C 组合。
4. 各项独立通过后再执行 **COMBO-01｜S+C 联合回归**。四阶段均须在真实节点源码工程独立提交，保存构建哈希、控制快照、原始日志与失败数据。本测试数据仓库仅承载实验报告与数据，不在文档中宣称已实现的功能。

**明确任务边界**：本文件当前阶段只负责启动时序的核查和修复；以上属于后续工作项，不能在 LATENCY-01 的同一个未经验证改动中顺手调整前馈、PI 或 MT 修正。Codex 对每一项分别输出：源码改动／实测与离线结果／剩余未验证问题。

**上述为历史延迟任务。当前本机 Codex 的优先任务见 [START-05 后续开发计划](next-round/START-05/NEXT_DEVELOPMENT_PLAN.md)，不再因本文件重新把 56～59 ms 等待列为首要开发事项。**
