# 如何复核这份 5 KB 策略

在解压目录的根层运行以下命令。随附的 [独立回放](../report/index.html) 可直接离线打开，无需安装 Python。所有仿真均可使用 CPU，不用下载示教数据、图片数据或神经网络权重。依赖安装需要可用的 Python 软件包源。

## 只核对已保存的数据

原始测试使用 Apple Silicon、Python 3.12.14、MuJoCo 3.15.0 和 NumPy 2.2.6。先在空白虚拟环境装好同一组依赖。已有相同版本环境时，可把 `py` 设置为该环境的 Python 路径。

```sh
python3.12 -m venv .venv
py=.venv/bin/python
"$py" -m pip install -r requirements.txt
wc -c sim/policy.py
shasum -a 256 -c protocol/environment.sha256
"$py" -B verify.py
"$py" -B tools/extended.py
```

[verify.py](../verify.py) 用每批保存的随机根值重建计划，检查所有种子和评分器用的第二个种子，再按计划顺序核对每一条记录、各类失败计数和源码校验值。[扩展检查](../tools/extended.py) 还会核对暂停前 8,345 局的原始字节、配对实验、起点去重结果及两个补充批次。两者只读已保存的文件，不启动仿真。完整 ZIP 另附 SHA-256 清单，可在根层用 `shasum -a 256 -c SHA256SUMS` 检查。

## 独立重跑指定场景

下面的脚本在临时目录只放四个 Python 文件、物理模型和一个运行器，子进程接收任务、偏移量和种子。原始随机组直接调用随附评分器，偏移组独立重建每件物体的初始偏移。子进程不读预计得分。外层将所有字段与原记录逐项比较。不同系统、CPU 架构和物理引擎版本可能带来少量数值差异。

```sh
"$py" -B tools/recheck.py --jobs 2
"$py" -B tools/recheck.py --all --jobs 2
```

第一条按十进制种子的 SHA-256 排序，每组取前 32 局，并加上全部失败局。第二条重跑全部 50,000 局，耗时较长。单局复跑可从 [测试明细](../results/blind/records.jsonl) 选一个 seed 值传给 `--seed`。例如下列命令选第一局。

```sh
first=$("$py" -c 'import json; print(json.loads(open("results/blind/records.jsonl").readline())["seed"])')
"$py" -B tools/recheck.py --seed "$first" --jobs 1
```

需要重新计算物理场景的起点覆盖率时，以下命令会对所有训练、验证和主测试场景重建 XML，逐个检查实际的水平坐标、位移长度、字母次序和偏移扇区，不启动动力学求解。

```sh
"$py" -B tools/coverage.py --jobs 2
```

## 新抽一批起点

系统随机源给出新的 128 位根值，随机生成两组各五项的起点，保留全部逐局记录。以下示例一共 1,000 局。名称必须未被使用，程序会拒绝覆盖已有实验。如果想直接使用社区的原始命令行评分器，第二条会运行每项 10 局，输出到单独的临时目录。该评分器默认复用不同任务的同一段种子，适合快速检查接口。

```sh
"$py" -B bench.py audit fresh01 --mm 0 5 --n 100 --jobs 2
out=$(mktemp -d)
"$py" -B sim/eval.py --trials 10 --seed 145913 --jobs 2 --output "$out/native.json"
```

上游命令行程序以成功率低于 99% 作为退出失败条件。本实验要求每组严格高于 99%，判断依据是每组的成功数和总局数。程序本身退出成功不能代替这一判断。

## 复核上游指定的依赖

[上游指定版本](upstream-requirements.txt) 单独装在另一个虚拟环境中。下面的命令会用同一控制器和新随机种子另做复核。每项每组 2,000 局，共 20,000 局。

```sh
python3.12 -m venv .venv-upstream
up=.venv-upstream/bin/python
"$up" -m pip install -r protocol/upstream-requirements.txt
"$up" -B bench.py audit fresh02 --n 2000 --jobs 2 --mm 0 5
```

用保存的种子重跑补充批次时可以直接指定批次。与主测试一样，省略 `--all` 会抽样复核并重复所有失败场景。各命令都使用独立目录，不覆盖原记录。

```sh
"$up" -B tools/recheck.py --batch upstream --all --jobs 2
"$py" -B tools/recheck.py --batch stress8 --all --jobs 2
```

## 计算与文件范围

- 并发数可用 `--jobs` 调整。日常办公可从 2 开始。本机恢复运行后使用 3 个低优先级工作进程，所有附加批次串行执行。
- [仿真和评分](../sim/) 使用 MuJoCo 无头模式。[控制器](../sim/policy.py) 包括全部动作逻辑，评测、实验记录、回放和操作系统依赖在 5 KB 计数之外。
- [开发过程](../experiments/README.md) 保存各版完整控制器、失败原因、随机计划及逐局记录。配对对照可用 `"$py" -B tools/ablate.py --jobs 2` 重放，不修改当前策略。
- [回放采集](../tools/capture.py) 按每 16 个仿真步保存刚体位置和旋转，记录与原评分一致后才写出。WebGL 页面以简化的物体外观绘制，帧间插值只用于显示。评分始终取自每 2 毫秒的仿真步。
- 改动策略或评测代码请另开副本。任何看过测试输出后的策略修改都需要全新的留出批次，初次测试记录应当保留。
