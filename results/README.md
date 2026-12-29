# 数据字典

tables 下的 CSV 可直接打开。压缩 CSV 为复算输入。所有标记和数据均来自模拟器。日期来源和转换见[负载说明](../docs/external.md)。

| 表 | 内容 |
|---|---|
| methods、paired | 各场景按时率和资源量，差值与区间、净增人数及有逐任务位标的救回和损失 |
| zhu、he、native_paired | 按论文目标统计。He 的全时段目标只对没有失稳的种子有效，成对统计看 units |
| days、daytypes | X、Y 原始与异步路径的日期及工作日分组 |
| limits、limit_pairs、limit_daytypes | 三组外部日期的查询上限附加试验 |
| micro | 固定顺序下的受限穷举 |

- A4 对应批输入，H 为模拟的多块动态流。B4 和 C 依次是单块主组和追加组，对应原生 He、HeC。X、Y、Z 对应第一次、第二次和最后一次外部日期。原始 trace 和逐任务二进制标记不公开。
- 方法名 full 是批同步，async_full 按任务就绪时刻放行，async_bounded 再限制查询等待。open 与 unprotected 去掉跨时刻保护，first 只按首人需求补算，gate 禁补算，merge 只合并。前缀 async_ 表示按就绪事件处理。不同模型的 adaptive 区别见报告。
- n、on_time 是合计，rate 是各种子或日期百分比的等权均值。diff、lo、hi 以新方法减参考方法计算，按时率差的单位是百分点。higher、equal、lower 统计单位对的升、平、降数量。论文成本降低有利。空白是未测或无适用值，不是零。rescued 和 harmed 仅在保留逐任务位标时可得，总数差 net 始终可算。
- mean_ms、p95_ms 分别为全体请求平均时延与各种子 P95 的均值，单位毫秒。cpu_mc 为每任务 Mcycles，含付费查询、基础计算和补算。extra_pct 单独用独算量作分母。lookup_pct、hit_pct 以全部引用块为分母。tx_kb_job 为每任务前台 kB。writes_gb 是每个种子计分期的全网新增写入，原生 He 表则按帧报告。
- copies 为每个种子的平均开副本数，readers 为后续读副本的引用，cross_readers 为其中不同于副本触发应用的数量。offers、accepted 是有净改善候选及接受的时刻数量。us_per_job 是总决策计时除任务数，仅代表当前 CPU 实现。p95 和方法耗时没有混入仿真服务预算。
- runs.json、limits.json 记录构建、源文件摘要和耗时。audit.json、streams.csv 与 dates.csv 记录主流程核验计数、请求指纹及前两组日期元数据。SHA256SUMS 在项目根目录。使用 gzip 压缩的表包含未汇总的单种子记录，limits.csv.gz 另含第三组日期及工作日标签。
