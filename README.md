# Five Tasks, No Demos

**One [3,887-byte Python policy](sim/policy.py) passed 49,999 of 50,000 held-out MuJoCo trials.** The lowest success rate across five tasks and two starting conditions was **99.98%**. The controller uses simulator state, including object poses, joint state and goal geometry. It needs no expert demonstrations, learned weights or GPU.

[Policy](sim/policy.py) · [Scores by task](results/scores.csv) · [Raw trials](results/blind/records.jsonl) · [Failure trace](report/miss.json) · [下载完整项目和离线回放](https://github.com/hty17330658526/five-tasks-no-demos/archive/refs/heads/main.zip)

This is an independent response to [Jiayi Weng’s heuristic learning challenge](https://x.com/Trinkle23897/status/2137792253796175998) and [blog](https://trinkle23897.github.io/beating-neural-nets/). We rewrote the controller after prior exposure to a community solution. [Copula Lab](https://github.com/copula-lab/intact-zero-hl/tree/220c9d79ebeed0d71e7586128f36a83a58465a45) provided the simulator, robot model, letter shapes and scoring code. The byte count includes inverse kinematics, trajectories, control gains and recovery. It excludes the simulator and evaluation tools.

| Task | Native starts | Extra 5 mm | Extra 8 mm, stress test |
|---|---:|---:|---:|
| Arrange four letters to spell JEPA | 5,000/5,000 | 5,000/5,000 | 500/500 |
| Recover after a letter is pushed | 5,000/5,000 | 5,000/5,000 | 500/500 |
| Place two markers upright in a cup | 5,000/5,000 | 5,000/5,000 | 500/500 |
| Seat one earbud in its case | 5,000/5,000 | 5,000/5,000 | 500/500 |
| Turn one cube face by 90° | 5,000/5,000 | **4,999/5,000** | **379/500** |

We [froze the policy](results/blind/freeze.json) before drawing the [test seeds](results/blind/plan.json). Development, validation and test seeds are disjoint. Each movable object in the shifted trials starts an extra 5 or 8 mm away in an independently sampled horizontal direction. Fixtures and targets stay put. Only the first two columns count toward the 50,000 trials.

The only miss in the main test ended at **89.986°** after the grippers opened. At 8 mm the cube success rate dropped to **75.8%**, mostly from base instability. The results cover these simulator conditions. They do not establish vision-based control, real-world transfer or general cube solving.

### Reproduce with Python 3.12

```sh
git clone https://github.com/hty17330658526/five-tasks-no-demos.git
cd five-tasks-no-demos
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
wc -c sim/policy.py
.venv/bin/python -B verify.py
.venv/bin/python -B tools/recheck.py --seed 7874731546935988 --jobs 1
```

The last command replays the failed trial and checks the score against the saved record. A match means the failure was reproduced. To try **fresh random starts**, run `.venv/bin/python -B bench.py audit fresh01 --mm 0 5 --n 100 --jobs 2` with an unused run name. Open [report/index.html](report/index.html) locally after cloning or unzipping for interactive replays in Chinese.

## 3,887 字节的双臂控制器

**主测试 49,999 / 50,000 局通过。** 五个任务各测两种随机开局，十组的成功率都严格超过 99%。最低一组为魔方起点额外偏移 5 毫米，4,999 / 5,000。十组同时 95% 单侧置信下界中，最低为 99.8515%。

[下载项目 ZIP](https://github.com/hty17330658526/five-tasks-no-demos/archive/refs/heads/main.zip) 后，用浏览器打开 `report/index.html` 即可离线查看交互回放。页面无需安装 Python。

[完整策略](sim/policy.py) · [全部成绩 CSV](results/scores.csv) · [汇总与分位数](results/summary.json) · [主测试逐局记录](results/blind/records.jsonl) · [从失败到改进](experiments/README.md) · [复现命令](protocol/reproduce.md)

这是一项受[翁家翌的启发式学习挑战](https://x.com/Trinkle23897/status/2137792253796175998)启发的本地实验。开发时根据仿真的失败轨迹改写程序，不使用专家示范、神经网络或梯度训练。策略在仿真中读取关节状态、物体位姿、目标、机械臂基座和首段字母笔画几何。结论只适用于文中列出的任务、观测条件和随机分布，不外推到相机输入、真实硬件、一般的魔方求解或 JEPA 表征学习。

## 五万局留出测试

[预先写定的评测办法](protocol/preregister.md)要求各组单独达标。每行的两组使用独立抽取的随机种子，分母均为 5,000 局。额外偏移组对每个可移动物体各抽一个水平方向，沿该方向在原有随机起点上再移 5 毫米。固定支撑物和目标保持原位。

|任务|原生随机开局|额外偏移 5 毫米|两组中较低的置信下界|
|---|---:|---:|---:|
|把四块字母拼成 JEPA|5,000 / 5,000|5,000 / 5,000|99.8941%|
|拼字时受一次外力后复位|5,000 / 5,000|5,000 / 5,000|99.8941%|
|两支平放的白板笔依次竖直插杯|5,000 / 5,000|5,000 / 5,000|99.8941%|
|一只耳机翻转后插入盒中|5,000 / 5,000|5,000 / 5,000|99.8941%|
|双臂夹住支架上的魔方、转回右层 90°|5,000 / 5,000|4,999 / 5,000|99.8515%|

- **唯一的失败**出现在偏移魔方，种子 `7874731546935988`。[该局角度记录](report/miss.json)显示，右层在 3.582 秒时达到 91.385°，松爪后回落到 89.986°，差 0.014°。双臂共同夹持 712 步，最终位置误差 0.641 毫米。[原评分器](sim/eval.py)要求转动量至少为 90°，即便剩余角误差小于 1° 也会失败。这个样本已按失败计入，没有据此调整策略或重新抽样。
- **运行中的推力**独立于起点偏移。10,000 局受扰任务中，4,989 局推开正在接近的字母，5,011 局推开已放好的字母。实际位移为 29.77 至 42.32 毫米，两类均全部通过。
- **判定方法**为每组成功数至少 4,951。另按十组 Bonferroni 校正的单侧 Clopper–Pearson 精确二项法计算下界，每组使用 0.005 显著性水平，至少 4,968 局成功才使下界超过 99%。置信下界依赖按规定分布独立抽样的假设。即使测得 100%，也无法保证以后每一局都通过。

## 怎么避免记住几组起点

1. 开发阶段用 2,450 个独立训练种子，在相同开局比较各版策略，包括失败的版本。另抽 2,000 个验证种子，每项每组 200 局，最终版全部通过。
2. 先[冻结源码与环境](results/blind/freeze.json)，后生成[测试计划](results/blind/plan.json)。每批使用系统随机源给出的 128 位根值。训练、验证、测试、补充复核各用互不重叠的整数区间。[核查程序](verify.py)重建每一个种子，检查用于外力的 seed + 107 也没有与其他开局混用。
3. [单文件策略](sim/policy.py)只有 math、cmath、NumPy 三个导入，不接收种子或评分结果。控制输出是双臂的执行器指令。逆运动学、参数、路径插值、每个任务的决策和纠错均计入 3,887 个未压缩 UTF-8 字节，包含注释和空格。环境、物理引擎及评分器不计入策略大小。
4. 首次运行在完成 8,345 局后暂停。恢复后按相同计划从下一局继续，[保留了暂停时的摘要](results/blind/resume-notes.json)。没有换种子或去掉失败。摘要与本地时间记录可以检查文件一致性，无法提供外部见证。
5. [逐局重建初始布局](results/coverage.json)后，每个任务的 10,000 个测试开局在所有可移动物体的水平坐标上均没有重复，也没有与对应任务的训练或验证布局重复。四个拼字组都覆盖了环境允许的全部 23 种乱序。环境会把原本已按 JEPA 排好的情况改成倒序，因此各排列的出现概率不同。偏移组的每个任务都覆盖了八个 45° 扇区。
6. [独立复跑](results/recheck.json)在临时目录仅放控制器、物理环境、评分器、字形、模型和独立运行器。每组按种子摘要排序取 32 局，再加上唯一失败的一局。321 局的每个评分字段均与原记录一致。这里复用了原测试开局，不另计成功局数。

## 直接关掉一条反馈

只在训练集 scout 原有的 5 毫米开局中做[逐项对照](results/ablation.json)。每项取 180 对相同起点，保留其余控制参数不变。在页面“同一个开局，关掉一条反馈会怎样？”中可切换前后两版回放。

|改动|完整策略|关闭对应反馈|观察结果|
|---|---:|---:|---|
|放好后不再重查整排字母|180 / 180|103 / 180|被推开的是已放好字母的 77 局全部失败，正在接近的目标被推开的 103 局仍然通过|
|耳机入槽前不补偿水平偏移|180 / 180|168 / 180|4 局未触及槽底，8 局未正确入座|
|魔方始终按支架中心抓取|180 / 180|33 / 180|147 局失败，其中 89 局底座失稳|

## 更换物理引擎版本

在原仓库指定的 MuJoCo 4.2.0、NumPy 2.5.5 下，冻结的同一份策略又通过了 [20,000 / 20,000 局](results/upstream/summary.json)。五项任务各有原生随机、额外偏移 5 毫米两组，十组分别是 2,000 / 2,000。对这十组单独校正后的同时 95% 单侧置信下界均为 99.7354%。[这些开局](results/upstream/plan.json)与主测试的种子不同，不能用两批结果的细小差异推断哪一版引擎更好。

另在相同的 30 个验证场景中[逐字段比较](results/version-pilot.json)，两个版本的成功判定完全一致。18 局全部数值一致，另 12 局有数值差异，最终位置误差读数的最大差值为 0.024 毫米。

## 把起点再推远一些

[补充检查](protocol/additional-checks.md)使用的种子区间与主测试分开，策略内容相同。在原物理引擎中把额外偏移扩大到 8 毫米，[五项各抽 500 局](results/stress8/summary.json)。前四项仍各通过 500 局，魔方只通过 **379 / 500（75.8%）**。失败中 109 局底座失稳，11 局右层未复位，1 局触发转面或双臂夹持的联合判定。五项全过 99% 的结论有明确的偏移范围。

[按实际场景坐标重建](results/stress8/directions.json)后，额外偏移向右的 246 局全过，向左的 254 局有 121 局失败。最接近正左方的 ±22.5° 扇区内，63 局都因底座失稳而失败。这是看到结果之后按方向做的探索性分析，描述这批开局中的关联，不据此推断机械原因或调整当前策略。可运行 `python tools/shift_directions.py` 核对。

## 策略怎样工作

- **双臂动作**。用复数表示水平坐标。将腕点投影到肩、肘构成的平面三角形，选高肘解。500 Hz 循环根据余弦曲线的目标角度与解析速度做关节跟踪，叠加速度前馈。
- **拼字**。根据首段笔画选一对对称夹取方向。接近时物体移动超过 3 毫米就先退回。每次释放后重查整排，漏了哪块就补哪块，跳过已经摆好的字母。
- **插笔与耳机**。从上方抓取，再将夹持的物体转直。耳机在目标上方 32 毫米处停留 140 毫秒，读出夹持偏差，改正水平落点后继续插入。
- **魔方**。按实际起点夹住两侧，先沿目标方向平移一部分，控制转动期间的底座位移，右臂转面后再对中释放。角度刚好接近阈值是这个任务的薄弱点。

## 算力与来源

主测试使用 Apple M5 Pro 的 CPU、Python 3.12.14、NumPy 2.2.6 和 MuJoCo 3.15.0，不依赖 GPU。降为三个后台低优先级工作进程后，[余下 41,655 局](results/blind/cost-20261230T150356Z.json)实际用时约 3 小时 39 分钟，单个子进程最大常驻内存约 76 MiB。六个相关进程在一次采样中的 RSS 之和为 143.5 MiB，可能重复计算共享内存，也可能错过峰值。此处耗时不含暂停前的 8,345 局、开发和补充复核。

仅从 [Copula Lab 固定版本](https://github.com/copula-lab/intact-zero-hl/tree/220c9d79ebeed0d71e7586128f36a83a58465a45) 沿用仿真场景、字形、评分器、PiPER 模型和许可，文件见[校验清单](protocol/environment.sha256)、[软件许可](sim/LICENSE)与[模型许可](assets/agilex_piper/LICENSE)。此前在另一项实验中读过并修改过社区策略。这一版在新目录重新实现，未复制或调用旧策略，属于了解过已有方案后的独立重写。所有成绩均为本机测量，没有向外部评测方提交。
