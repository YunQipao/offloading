# Redset 多日计算任务与已观测的结果复用

## 哪些信息来自生产系统

[Amazon Redset 官方数据说明](https://github.com/amazon-science/redset)提供三个月的 Redshift 查询元数据，涵盖 200 个预置实例和 200 个无服务器实例。它记录了真实查询、到达时刻、执行时长、是否命中结果缓存，以及命中时最初填充缓存的查询编号。据此可以回答“这次查询过去确实复用了哪次计算”。该数据不含请求方指定的截止时间、边缘节点间的带宽、每个结果实际占用的字节数或相同任务换到另一台机器时的运行时间。

| 字段 | 适用范围 |
|---|---|
| `instance_id`、`query_id` | 查询编号在实例内唯一，不能跨实例直接合并。 |
| `arrival_timestamp` | 决定原始请求顺序和日期。各实例覆盖的活动日期可能不同。 |
| `was_cached`、`cache_source_query_id` | 命中时将来源编号与同实例的查询编号连接，识别已观测复用。 |
| `was_aborted` | 区分中止与完成，中止不能直接认定为超期。 |
| `execution_duration_ms`、`queue_duration_ms`、`compile_duration_ms` | 分别反映执行、排队、编译用时。这些都是观测值，不代表用户期限。 |

例如实例内的查询 B 和 C 都指向 A，说明它们复用了 A 生成的同一版结果。它们到达的时刻可能相隔数天，不能由此推断同时有人排队。查询指纹 `feature_fingerprint` 仅表示相似性，官方明确提醒会高估重复程度。缺少来源时不能凭指纹补造复用关系。一次没有命中也不表示它在其他缓存策略下必定不可复用。历史关系受原系统的实际放置与失效规则影响。

在回放中应把引用关系用作可复用对象的标识，把模拟器实际维护的目录作为命中判断依据。不能提前让策略知道哪些查询将来会有消费者。命中请求的短执行时间只反映当时的缓存服务，不能直接当作重算代价。若依据来源查询估算重算量、另设目标延迟、统一结果大小或缩放到达间隔，都属于模型假设。由此得到的按时率只适用于所选设置。

## 获取及校验

为保留同一实例中生产者与消费者间的联系，采用完整实例分区，避免逐行随机采样。按下载前的[官方对象清单](https://redshift-downloads.s3.amazonaws.com/?list-type=2&prefix=redset/provisioned/parts/)在 200 个预置实例分区中，选择文件长度满足 5,000,000 ≤ 字节数 < 10,000,000 的全部 11 个文件。编号为 10、37、66、73、101、104、105、113、135、139、157，合计 76,962,667 字节。该规则不参考命中率、算法成绩或日期。它限制了文件大小和实例类型，不能代表所有 Redshift 工作负载或真实移动边缘应用。

在仓库根目录执行以下命令。使用 Python 3 和 curl。下载目标可换成私有目录。脚本只读已存在文件，默认至多尝试三次，下载完成并校验后才存盘。

```sh
python3 -B v5/src/redset.py v5/data/reddata
python3 -B v5/src/redset.py v5/data/reddata --check-only
```

[校验脚本](../src/redset.py)固定文件列表、字节数和 SHA-256，检查 Parquet 文件头尾以及内容摘要。若上游改版，应保留本次清单并另做版本核验。原始分区和逐请求映射不应加入公开仓库。

## 来源和许可

Redset © 2024 Amazon，[CC BY-NC 4.0 国际许可](https://creativecommons.org/licenses/by-nc/4.0/)。本研究对原分区做子集筛选、实例内关联、模拟回放和聚合统计。数据适用其原有许可，发布统计结果不代表 Amazon 认可本项目。原作者建议引用 Alexander van Renen 等，VLDB 2024，[Why TPC is not enough: An analysis of the Amazon Redshift fleet](https://www.amazon.science/publications/why-tpc-is-not-enough-an-analysis-of-the-amazon-redshift-fleet)。
