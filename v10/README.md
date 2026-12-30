# v10 · 并发预测、查询等待和跨主机执行

[中文报告](REPORT.md) · [TMC 英文稿](paper/manuscript.pdf) · [论文源文件](paper/) · [主协议与追加实验](protocol.json) · [仿真](results/tables/sim.csv) · [十进程](results/tables/measured.csv) · [两台主机](results/tables/multi.csv)

## 版本与核验

使用完整仓库。v10 直接复用 v9 排程器、连续实验和检查程序，v8 放置内核、v7 的可压缩语料，以及更早版本中的优化内核。主环境为 Linux x86_64、GCC 13.3、C++17、libbz2 与 zlib 开发库、Python 3.12、pandas 2.2、NumPy、GNU coreutils。不要关闭 Python 或 C++ 断言。

在 v10 执行 `bash verify.sh`。该程序检查 SHA-256 清单，重新编译仿真与两套执行程序，比较 40 条仿真的逐作业状态摘要，依据记录复算结果和论文表格。重编请使用相同工具链。Mac 的 Apple Clang 在种子 42000、10 Mbps、同步到达下，Zhu 保留变体为 661 项按时，归档 GCC 版本为 673 项。同一输入上其余九项一致。具体原因尚未定位。按原服务器环境从源码复跑，并使用原始 CSV 进行跨平台统计审计。

## 快速查看

| 问题 | 主要文件 |
|---|---|
| 何时用历史、并发分档与站点修正 | [预测器](live/predict.hpp)、[队列和调度](live/build.py) |
| 如何让短查询先运行 | [非抢占排队实验](live/priority.py) |
| 等待上限能否跨环境复用 | [等待敏感性](live/sweep.py)、[十进程结果](results/tables/sweep.csv)、[四进程结果](results/tables/multi_pairs.csv) |
| He、Zhu、Amadeo 的迁移范围 | [模型映射](ADAPTERS.md)、[适配实现](src/adapters.hpp)、[编译与控制逻辑](src/build.py) |
| 实际发了多少数据 | [单块记录](results/bridge.csv.gz)、[跨机批次](results/multi/trials.csv)、[跨机长流](results/minutes/trials.csv) |
| 计分和配对抽样 | [复算程序](src/analyze.py)、[汇总目录](results/tables/) |

所有按时率和拒绝率的分母均为全部到达。主表先对相同种子内的条件等权平均，再按独立种子求平均。带 pairs 后缀的表格使用 arm 减 ref，按时率差是百分点，10,000 次种子重抽给出双侧 95% 逐项区间。逐窗口数据不可当独立重复。p95_ms 只计算交付作业。live 和 multi 的 network_kb 只含逻辑上传、回传和后台刷新，另有真实跨机净荷。负载运行时的 plan_us 单位为每批微秒，仿真 us 为每次到达的规划微秒。CPU 计费不包括整个系统，详细定义见正文。

## 重跑

请在独立副本操作并为新实验准备空的 results 目录。实测期间保持本项目的其他 CPU 密集任务暂停。服务器和客户端通过已有的 SSH 别名连接。中继不需要复制私钥。

在控制主机的 v10 目录执行以下命令。实机程序默认绑定逻辑核 0 至 10，可通过 FIRST_CORE 调整，负值关闭绑定。第二台主机需要 Python 3 和可用的 bz2 模块，仅需部署 cross/worker.py。

```sh
python3 -B src/build.py
python3 -Bu src/run.py
bash live/run.sh
python3 -B cross/multi.py
python3 -B live/sweep.py
```

跨机实验还需在中继机的 v10 目录按以下方式调用。先为 CONTROL、WORKER 设置两个 SSH 主机别名，使用 DIR1、DIR2 指定各自主机 v10 的绝对路径。跨机流与单机实测互相错开。最后一组前，在控制主机单独执行 `python3 -B live/priority.py`，它会生成两个优先调度程序并重跑本机组。

```sh
relay_experiment() {
    python3 -B cross/relay.py "$CONTROL" "$WORKER" "$DIR1" "$DIR2" "$@"
}
relay_experiment bridge 41100 16 40
relay_experiment multi multi 41400 12 45
relay_experiment multi minutes 41500 1 1500
relay_experiment multi remote_priority 41700 12 25
relay_experiment multi remote_priority_long 41800 1 1500
```

运行完毕，在控制主机上执行以下命令。中继试验中输出到 stdout 的消息是带长度头的二进制有效载荷，运行进度走 stderr。仅在远端和本地项目环境中运行。不同环境下的实际时钟、通信和任务得分会发生变化。

```sh
gzip -cn results/bridge/trace.csv > results/bridge.csv.gz
python3 -B src/analyze.py
```

程序复用归档版本的代码片段，源文件若有不匹配会中断。优先级与等待敏感性实验使用同一个生成的基础程序。v10 不包含生产流量、身份凭据、真实用户日志或 SSH 配置。
