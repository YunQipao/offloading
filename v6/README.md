# TOP2 v6　共享带宽下的缓存和卸载

[中文研究报告](REPORT.md) · [试验方案与理论边界](docs/design.md) · [补算和资源保护](docs/guard.md) · [Serverless 查询](docs/sql.md) · [Firefox 采样](docs/fire.md) · [产物与网络回放](docs/fire_replay.md) · [复验均值](results/tables/Confirm_means.csv) · [末轮压力检验](results/tables/Stress_means.csv)

研究两件事。后台更新抢占前台带宽时，怎样限制单次等待。多项任务争用同一个结果时，何时合并、何时就近再算一份。实现基于 CPU 离散事件模拟、历史频率估计和有限候选搜索，不需要 GPU 或模型训练。

## 不下载任何数据，复核发布版

从完整仓库根目录开始。参考环境为 Linux x86-64，GCC 13.3、libstdc++、Python 3.12.3。统计表可单独在 macOS 复算。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install numpy==1.26.4 pandas==2.2.3
cd v6
python -B src/verify6.py
python -B src/analyze.py
python -B src/verify6.py
```

统计脚本从发布的逐种子、逐实例和按日汇总计算表格。校验程序会在 bin/include 下从早期版本生成独立头文件。源码有固定依赖，保留仓库根目录的 src 和 v5。若只做不依赖输入的 C++17 单测，在 v6 下执行下列命令。

```sh
python -B src/build6.py guard_test dual_test link_test
bin/guard_test
bin/dual_test
bin/link_test
```

## 从头重跑

使用全新工作副本，沿用上述虚拟环境，在 v6 下执行。需要 Bash、curl、C++17 和公开数据访问权限，保留 C++ 及 Python 断言。每个模拟阶段并发六个进程。完整流程覆盖已有结果文件，新运行的处理器计时、编译器指纹和动态任务 API 不保证逐字节相同。

```sh
python -m pip install pyarrow==19.0.1
python -B src/prepare_sql.py
python -B src/fire.py collect --no-prior
python -B src/fire.py prepare --no-prior
bash src/full.sh
```

正式采集在隔离环境先 collect，prepare 时使用 `--prior ../v5/data/firedata/manifest.json` 核对了 21 个旧任务组。若保存了旧清单，可把两处 `--no-prior` 都换为该参数。没有旧清单时不会验证跨版本重复。公开索引可能变更或过期，重新采集要比对 [样本摘要](results/fire_observed.json)。新 SQL 只用 20 个 Serverless 分区，开发集沿用 11 个预置实例。分区 SHA-256 和使用限制见 [数据说明](docs/sql.md)。不分发原始查询、任务明细、目录快照或逐项按时标志。

## 结果索引

- [Guard](results/tables/Guard_means.csv) 隔离保护和补算。[Joint](results/tables/Joint_means.csv) 合并前后台带宽。[Extra](results/tables/Extra_means.csv) 补测整批放行。[Confirm](results/tables/Confirm_means.csv) 用新种子、额外带宽和混合到达复验。[Stress](results/tables/Stress_means.csv) 预先固定随机间隔、积压判断和同上限对照，结束后冻结参数。主试验设定、后续变化见 [protocol.json](protocol.json)、[追加设置](stress.json) 和 [方案说明](docs/design.md)。每个阶段的同名 pairs 表给出配对差值和区间，directions 表给出主比较的胜负和校正结果。
- [SQL 总量](results/tables/sql_totals.csv)、[实例差](results/tables/sql_instances.csv)、[逐一剔除](results/tables/sql_omit.csv) 分开回答按引用数加权、按实例等权和对单实例依赖的问题。 [Firefox 总表](results/tables/fire.csv) 和 [按日配对](results/tables/fire_pairs.csv) 区分全程任务数和按日均值。
- results 下的 scores.csv.gz 按流和策略，pairs.csv.gz 按流及任意两方法，net.csv.gz 为前后台网络和写入。on_pct 是百分数，p95_ms 为每条流的第 95 百分位，cpu_mc 为每项前台计算量，fg_mb 只含计分任务。write_mb、all_fg_mb、wire_mb、bg_mb、direct_s、peak_ms 统计完整时域，含预热和尾部排空。wire_mb 含前后台。peak_ms 在表内为各流峰值的平均。MB 采用十进制。bypass_pct 与 sync_pct 按含预热的输入项数计算。所有时间记账与计算代价假设见方案。
- run.json 和 audit.json 带有相应阶段前缀。recheck.json 是修正 FIFO 直接阻塞计量前后两轮主实验的一致性记录，单次复跑不会重建它。可用 `python -B src/compare6.py 首次目录 修正目录` 验证两份运行归档。主实验方案事先固定，追加与复验均明确标记。公开统计无法单独恢复逐事件轨迹。
