# TOP2 · 边缘计算卸载、结果复用与选择性补算

**最新实验**　[v13 共享查询下的非劣效检验与跨机预置](v13/README.md) · [结果和投稿判断](v13/REPORT.md) · [适配范围](v13/AUDIT.md) · [TMC 双栏稿](v13/paper/manuscript.pdf)

**v12**　[v12 共享查询与有限联合调度](v12/README.md) · [实验结论与投稿判断](v12/REPORT.md) · [论文适配核验](v12/AUDIT.md) · [TMC 双栏稿](v12/paper/manuscript.pdf)

**v11**　[经典算法替换与三层对照](v11/README.md) · [结果与算法取舍](v11/REPORT.md)

**v10**　[v10 并发预测与跨主机执行](v10/README.md) · [完整结果和投稿判断](v10/REPORT.md) · [论文算法迁移](v10/ADAPTERS.md) · [TMC 双栏稿](v10/paper/manuscript.pdf)

**v9**　[v9 双向预约与过载准入](v9/README.md) · [结果、算法取舍与投稿判断](v9/REPORT.md) · [TMC 英文双栏初稿](v9/paper/manuscript.pdf) · [连续实机验证](v9/live/README.md) · [DGMA 训练](v9/dgma/README.md)

**v8**　[v8 降低调度开销与九类补充实验](v8/README.md) · [16 条策略结果与 TMC 写作判断](v8/REPORT.md) · [真实压缩与 TCP 回传](v8/live/README.md) · [理论分析](v8/docs/theory.md)

**v7**　[v7 两篇参考算法与联合卸载公平对比](v7/README.md) · [14 种方法结果](v7/REPORT.md) · [逐场景指标](v7/results/tables/scenarios.csv)

**v6**　[v6 共享带宽、双时间尺度缓存与联合卸载](v6/README.md) · [实验结论与论文写作判断](v6/REPORT.md) · [复算表格](v6/results/tables)

**v5**　[v5 缓存更新、资源保护与多日任务](v5/README.md) · [实验结论](v5/REPORT.md) · [复算结果](v5/results/tables)

## v4 联合调度和两篇论文对照

本仓库提供可复算的 CPU 离散事件实验。模拟器用经典调度、在线统计和有限搜索，把付费缓存查询、在途合并、计算节点选择以及必要时多算一份放在同一套 CPU 和链路预约中。没有模型训练步骤。

[中文实验报告](REPORT.md) · [实验方案](docs/plan.md) · [联合决策](docs/joint.md) · [理论分析](docs/theory.md) · [主表](results/tables/methods.csv) · [配对区间](results/tables/paired.csv)

| 问题 | 代表性结果 |
|---|---|
| 慢网、同一批有人成组等待，值得补算吗？ | 10 Mbps 多块场景从只合并的 94.55% 提到 98.39%。简单首人补算已达 98.35%。 |
| 单块流式任务，值得等同批的人全部查完吗？ | 新 30 个种子中，整批等待为 92.78%，逐任务放行 96.61%，上一版自适应为 96.28%。 |
| 换成真实的小时流量曲线会怎样？ | 最后一组 30 天，1 Gbps 下限制查询等待后为 91.08%，只合并为 91.05%。差的区间跨零，前台 CPU 量约省 18%。 |

百分比是按随机种子或日期等权平均的整任务按时率。实验区分论文原生目标与统一交付回放，保留负面结果。外部曲线只决定请求数量，真实终端上的命中率、能耗和实时性能仍待测量。

## 先复核已发表的数字

使用 Python 3.12。以下操作只需仓库内的种子汇总，不需要轨迹或服务器。复算时会重写 results/tables 下的统计表。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -B src/verify_public.py
python -B src/tables.py
python -B extensions/summarize.py
python -B src/verify_public.py
```

[结果目录说明](results/README.md)列出表名和字段。配对区间由 10000 次重采样计算。保留 Python 和 C++ 断言。原始任务和逐任务 0/1 标记只在私有运行目录中产生。公开数据可重算统计，无法还原每个请求的具体事件。

## 从头仿真

参考平台是 Linux x86-64、GCC 13.3、libstdc++、Python 3.12.3。推荐在新工作目录运行。需要 C++17、GNU patch、Bash。启动进程数由 JOBS 指定，默认为 6。并行度不影响请求抽样。不同 C++ 标准库的随机分布实现可能改变输入，比较前检查指纹。

**无外部输入的快速检验**可以单独运行。临时目录包含一个小规模多块试验、6 帧 He 试验、人工生成的分区输入和穷举检验。不会写入正式结果目录。

```sh
bash src/smoke.sh
```

**完整复现**请先按[深圳数据说明](docs/shenzhen.md)取得授权的 guang.csv。下列命令从项目根目录执行，输入文件放在 data 目录。第一条准备命令要求能访问 UCI。仓库不分发原始数据。输入 SHA-256 不符时会中止。

```sh
mkdir -p data
curl -fL 'https://archive.ics.uci.edu/static/public/275/bike+sharing+dataset.zip' -o data/bike.zip
python -B src/prepare_trace.py data/guang.csv data/trace.npz
python -B src/external.py data/bike.zip data/days.csv
python -B src/holdout.py data/bike.zip data/new.csv
python -B src/third_panel.py data/bike.zip data/third.csv
JOBS=6 bash src/rerun.sh
python -B src/audit.py
python -B src/tables.py --pack
JOBS=6 python -B extensions/study.py
python -B extensions/summarize.py
```

完整重跑会产生新的机器计时与程序摘要。请在副本执行，已有实验目录将拒绝覆盖。复现版本的联合控制器包含原始同步路径和异步路径，可以同时得到两者的结果。最初两次独立运行的一致性检查使用 audit.py 的可选参数 --initial，新的单次独立复现不会产生该计数。查询上限实验在 bin/bounded 中应用独立源码差异，保留原控制器。公开结果校验清单对应发布时版本。

## 源码与实验顺序

1. [联合控制器](src/controller.hpp)、[资源日历](src/kernel.hpp)、[分组选址](src/group.inc)和[实验驱动](src/joint.cpp)实现 H 多块混合、A4 路况批次与 B4 单块流。参数集中在 protocol.json、extension.json、src/demand.hpp 和各驱动。查找费用为 25 Mcycles，按时条件包含最后一块传输。
2. [Zhu 等](docs/zhu.md)实现 CoRe-S、VaRe-C 和预计算。[He 等](docs/he.md)实现缓存子问题、交替更新、分流与 CPU 的投影迭代，以及单独的离散回放。均为按论文独立实现，非作者代码。两种模型各有自己的假设，不能用不同输入的绝对数值进行三方排名。
3. [穷举检验](docs/micro.md)与[外部曲线](docs/external.md)检验局部选址和流量波动。X 的结果促成[事件驱动修改](docs/revision.md)，用 C 的新种子和 [Y 的新日期](docs/holdout.md)复验。然后才做[查询上限实验](docs/limits.md)，用 Z 作新增规则留出组。三个面板分别报告。

## 资料来源

- Zhu 等，[Optimized Task Offloading and Result Caching in Compute-Storage Cooperative Edge Networks](https://doi.org/10.1109/TMC.2025.3649412)。
- He 等，[Online Adaptive Computation Reuse in Collaborative Edge Computing: A Two-Timescale Approach](https://arxiv.org/abs/2610.11224)，依据 v1。
- Wang 等，*Experience: Understanding Long-Term Evolving Patterns of Shared Electric Vehicle Networks*，MobiCom 2019。[深圳轨迹来源及使用限制](https://people.cs.rutgers.edu/~dz220/data.html)。
- H. Fanaee-T，2013，[Bike Sharing](https://doi.org/10.24432/C5W894)，UCI Machine Learning Repository，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本项目选取日期并将小时计数映射为模拟强度。关联文献为 Fanaee-T 与 Gama 的 [Event labeling combining ensemble detectors and background knowledge](https://doi.org/10.1007/s13748-013-0040-3)。
