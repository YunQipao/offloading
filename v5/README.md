# TOP2 v5　降低缓存写入与保护后续任务

[中文结果](REPORT.md) · [设计与推导](docs/design.md) · [资源保护](docs/guard.md) · [SQL](docs/sql.md) · [Firefox CI](docs/ci.md) · [结果表](results/tables)

延续 [v4 联合调度](../docs/joint.md)，保留有偿查询、异步放行、在途合并、选站、分组补算和 20% 预算。加入基于 He 更新成本的逐站缓存决策和按预约增量验收的保护。全程为经典在线估计和离散事件仿真。v4 的两篇论文实现仍在上层目录。本轮的 He 对照只替换目录，未重新比较 Zhu。各实验操作的对象不同，请勿合并计算一个“整体提升”。

## 复核公开数字

在仓库根目录开始。只复算统计表不需要原始数据或编译器。环境为 Python 3.12、NumPy 1.26.4 和 pandas 2.2.3。verify.py 也会从上层源码重建隔离的头文件并核对正式运行摘要。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install numpy==1.26.4 pandas==2.2.3
cd v5
python -B src/verify.py
python -B src/summarize.py
python -B src/verify.py
```

独立运行放置和保护测试需 C++17。下列命令在 v5 下执行。

```sh
python -B src/build.py placement_test guard_test
bin/placement_test
bin/guard_test
```

## 在新副本中重跑实验

参考环境为 Linux x86-64，GCC 13.3、libstdc++、Python 3.12.3，6 个工作进程。使用 CPU，不依赖 GPU。保留断言，不用 python -O 或 -DNDEBUG。下列命令回到仓库根目录，沿用上述虚拟环境。需 curl、Bash、互联网访问和三个来源允许的使用方式。已有对应私有输入时跳过下载和转换。查看 [UCI](../docs/external.md)、[Redset](docs/redset.md)、[Taskcluster](docs/firefox.md) 的来源、筛选与使用限制。此流程无须深圳轨迹。

```sh
python -m pip install pyarrow==19.0.1
mkdir -p v5/data
curl -fL 'https://archive.ics.uci.edu/static/public/275/bike+sharing+dataset.zip' -o v5/data/bike.zip
python -B src/external.py v5/data/bike.zip v5/data/days.csv
python -B src/holdout.py v5/data/bike.zip v5/data/new.csv
python -B src/third_panel.py v5/data/bike.zip v5/data/third.csv
python -B v5/src/redset.py v5/data/reddata
python -B v5/src/firefox.py v5/data/firedata
JOBS=6 bash v5/src/rerun.sh
```

完整运行会在本副本中重新生成 results 下的结果。编译环境、单核计时和动态 API 会影响指纹。比较清洗文件和输入哈希，再比较业务指标。Taskcluster 页序或保留期限变化可能导致无法取得相同样本。原始输入、任务明细、按时位图和构建产物均未发布。公开复算验证冻结的发布文件，重新采样后不应期待原有校验和完全一致。

## 找到对照和数据

- [protocol.json](protocol.json) 给出初始参数和种子，区间左闭右开。先运行 Cache 和 Guard。6200 只复核 v4。看过主结果后用 hold.py 在未用过的 8300–8329 复验 g_burst、g_dense 的 5、10、25 Mbps。后缀数字是带宽。三档带宽共用到达，不能加起来当成 90 个独立样本。额外 [SQL 分区实验](docs/sql_extra.md) 和同帧诊断均为事后分析。
- [scores.csv.gz](results/scores.csv.gz) 含 3690 行方法结果。[pairs.csv.gz](results/pairs.csv.gz) 有 11610 行同流配对。rescued 与 harmed 为只在一方按时的任务数，net 为净差。[updates.csv.gz](results/updates.csv.gz) 包含 25920 个帧与方法组合。hash 是输入指纹。write_kb 统计新增写入，tx_kb 为前台结果传输，两个量不能视为相同成本。us_job 与 plan_ms 为运行计时诊断，存在共享预处理与审计开销，不能替代在线端到端时延。
- [均值](results/tables/means.csv) 和 [差值](results/tables/deltas.csv) 按种子或日期等权。on_pct 在均值中为百分数，在差值中为百分点。P95 先在每条流上取排序后从 0 起的第 floor(0.95n) 项，再求均值。cpu_mc 为每任务的基础计算、补算及查询之和。U_frame 仅用于单块试验。GB 用十进制。[分帧](results/tables/frames.csv) 与 [含预热写入](results/tables/cache.csv) 可单独查看。
- [SQL 汇总](results/tables/sql.csv) 按可追溯复用数加权，[实例差值](results/tables/sql_by_instance.csv) 对 11 个实例等权。[时间窗分解](results/windows.csv) 独立计算下一次更新前已到达的复用。 [Firefox 观测](results/observed.json) 和 [回放](results/tables/ci.csv) 分开。[日配对](results/tables/ci_by_day.csv) 对有样本的 20 日等权，救回和受损是完整样本的计数。lo 和 hi 为逐项 95% 配对百分位区间，未校正多重比较。
- [主核验](results/audit.json)、[补充复验](results/hold.json) 和 [生产数据核验](results/real_audit.json) 保留检查范围。SQL 核验中 88 项为主回放配置，分区补测另有 44 项。逐任务私有标志能复核按时与配对，无法单靠这些标志重建资源日历、尾延迟或历史缓存的完整反事实。

本次发布同时保留 [计时修订的核对记录](results/clock.json)。它来自两轮独立运行的比对。常规重跑只运行修正后的计时，无法生成旧运行的对照记录。取两份运行目录时，可用 `python -B src/compare_clock.py 旧版运行目录 新版运行目录` 复核两个目录中 Cache 和 Verify 的非计时字段及按时位图。
