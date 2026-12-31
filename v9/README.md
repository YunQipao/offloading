旧版仅保留模拟研究和算法源码。执行实验数据已撤出，旧版完整验证与论文构建依赖已撤出的文件。请使用 v14 的统计和稿件。

# v9 · 整项任务按时交付、双向链路预约与过载准入

[结果解读与论文判断](REPORT.md) · [LaTeX 与编译](paper/README.md) · [文献核验](paper/READINGS.md) · [实机](live/README.md) · [DGMA](dgma/README.md)

研究对象是一项必须收齐所有结果才能算成功的请求。一个远端缓存命中仍然可能因回传排队而超时。v9 在每次传输两端同时预约时间，按整项任务决定是否下发，分别测量开启分组、端口调度和局部重试的增量。主比较固定为 adaptive 对 direct。主结论不依赖强化学习。

## 如何复核

使用完整仓库，保留 v5 至 v8 的相对路径。v7 记录为实测压缩提供字节输入，v8 提供 DGMA 对照、推理代码和旧模型。推荐 Linux、GCC 13、Python 3.12、NumPy、pandas 2.2、gzip、GNU coreutils。完整核验从干净副本的 v9 目录执行，不需要重训、联网、GPU 或重新测量墙钟时间。不要启用 Python 或 C++ 的禁用断言选项。

```sh
bash verify.sh
```

脚本先核对文件摘要，构建策略，检查 4,200 组接口调用，重做两千例条件穷举，再重放主实验和追加实验各一条完整输入的所有算法。之后依据全部记录复算统计表、核对论文主表和实机表、检查四批实机原始记录、验证 DGMA 的 C++ 推理。最后再核对摘要。生成物在 bin、runs 和 live/tmp 下。若只需查看统计结果，可直接阅读 [主对比](results/tables/main_means.csv)、[配对区间](results/tables/main_diff.csv)、[追加对比](results/tables/second_means.csv) 和 [主检验](results/tables/primary.json)。

## 完整重跑顺序

下面的命令会改写结果文件。请使用独立副本，保留所发布的原始计时。控制器与仿真使用 CPU，重新训练 DGMA 时需要另行准备 PyTorch 和 CUDA 环境。实际时延、训练轨迹和压缩归档的摘要可能变化。

```sh
python3 -B src/build.py
JOBS=5 python3 -Bu src/run.py pilot main shift cache gate time
JOBS=4 python3 -Bu src/second.py
g++ -std=c++17 -O3 -Ibin/second -Isrc tests/conditional.cpp -o bin/oracle
bin/oracle > results/conditional.csv
python3 -B src/transfer.py
python3 -B src/analyze.py
```

1. [主协议](protocol.json) 固定候选名单、目标、主随机种子和配对抽样单位。pilot 仅用于联调。main 有 19 个算法或消融配置，采用 30 个新种子、4 种到达和 3 种带宽。每个条件预热 12 秒，计分 96 秒。
2. [扰动](results/tables/shift_levels.csv) 改变版本重用、上传字节和时限。[缓存](results/tables/cache_means.csv) 比较双时间尺度、仅快速写入和无缓存。[准入](results/tables/gate_cells.csv) 含强制服务和 25 项每秒的压力负载。[时间](results/tables/time_means.csv) 单进程测量后，将规划时延按原值和十倍回放。具体网格见 [run.py](src/run.py)。
3. [追加菜单](src/second.py) 使用 36500–36529 的独立种子。局部重试、提前停止与扩大搜索均为探索性分析。[条件穷举](tests/conditional.cpp) 只比较单批、逐项构造、最早空档预约下的最优按时数。
4. [迁移诊断](src/transfer.py) 使用归档的 v8、v9 模型，只在新的无缓存命中、无在途生产者的放置选择中加入网络偏好。重训及连续资源分配诊断另见 [DGMA 说明](dgma/README.md)。迁移实验不能代表原论文在原环境的结果。
5. [实机说明](live/README.md) 给出 800 流主实验、160 流轻量策略、240 流预估校准与 3 条一分钟长流的重跑与复核命令。实机重跑需安装 libbz2 与 zlib 开发包。测量时隔离本项目的其他 CPU 密集工作。
6. 表格与论文分别用 [analyze.py](src/analyze.py) 和 [audit.py](paper/audit.py) 核对。若要重画图，先在 paper 下使用安装 ReportLab 4 的 Python 运行 figures.py。IEEEtran 排版及参考文献编译见 [论文目录](paper/README.md)。

## 实现与字段

- [接口](src/api.hpp) 和 [调度器](src/policy.hpp) 供实机与仿真共用。仿真由 [bench.cpp](src/bench.cpp) 实现。为使实测主策略不受追加候选影响，[build.py](src/build.py) 使用唯一匹配的替换生成包含重试的头文件。[second.py](src/second.py) 再生成短菜单，任一匹配缺失都会中止。实机追加组使用同一生成物。
- 主实验中 direct 含四种排序、等待与条件补算。none 和 edf0 禁止补算。switch 仅增加按需分组。group、port、all 始终增加对应搜索。adaptive 按冲突增加分组、端口重排与提序。joint 使用单项重试。后缀 tail 禁用空隙插入，keep 禁用准入，fast 仅快速写入，off 关闭查询与缓存。
- 原始结果按流存入 results/*.csv.gz。n 为预热后到达，all 含预热，good 和 rejected 仅计评分窗口。rate 为每 400 毫秒的到达数，0 为 12、2、2、2、2 循环，−4 为 20、0、0、0、0。share 为共用版本的概率百分数，−1 为分两秒窗口的版本。tier 按 0.1 倍本地串行时间调整截止时间。hash 是输入一致性标记，check 为逐作业完成状态序列的摘要。
- 表格中的 on、reject、hit_pct 和 join_pct 单位为百分数，worst 和 jain 为比例。mc 为百万周期，kb 用十进制千字节，us 为每项到达的规划微秒，batch_us 为每个非空批次的规划微秒。p95_ms 只统计交付的请求。diff 表中 on 是百分点，on_pct 是相对百分比。所有归档文件的完整性由 [SHA256SUMS](SHA256SUMS) 记录。
