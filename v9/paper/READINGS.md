# 文献筛选与引文核验

## 选择原则

依据[中国计算机学会计算机网络目录](https://www.ccf.org.cn/Academic_Evaluation/CN/)筛选 TMC、ToN、INFOCOM 和 NSDI。目录沿用 IEEE/ACM Transactions on Networking 名称，2026 年两篇的出版记录使用 IEEE Transactions on Networking。下表按正式卷期年或已标明的在线版本年分组。重点看 2025–2026 年的论文，并保留与单机场景、结果重复和时限最相关的早期工作。TVT、IoT-J、TWC 是补充来源，不纳入本次近两年 A 类来源的统计。CCF 分类只用于文献筛选，英文稿不以分类评价算法强弱。

本次从出版方题录检索 offloading、deadline、caching、scheduling、admission 和 replication。接着对照 IEEE 的原始摘要、作者公开稿、USENIX 全文和用户提供的五份 PDF。卷期页码以正式发表版本为准。仅有题录或摘要时不推断伪代码、实验规模或遗漏的约束。这里是有目的的相关工作筛选，未做穷尽检索或正式系统综述。

## 近两年直接相关的来源

| 引用键与来源 | 资料层次 | 对本研究的作用 |
|---|---|---|
| [slam2025](https://doi.org/10.1109/TMC.2025.3547256) · TMC 24(8) | [作者稿](https://arxiv.org/pdf/2502.16495)，摘要、引言、实验数据部分 | Zhang 等将边缘视觉定位的压缩、卸载和调度联系起来，以轨迹和视觉序列评估。用于说明具体工作负载对决策的影响。本稿没有声称复现 SLAM。 |
| [dong2025](https://doi.org/10.1109/TMC.2025.3540413) · TMC 24(7) | [IEEE 摘要](https://ieeexplore.ieee.org/abstract/document/10879322) | Dong 等用串联传输和计算队列分析违约概率，并结合强化学习优化成本。本文按每项任务的最后一块交付时刻逐项计分。两种违约指标需要分开解释。 |
| [zhu2026](https://doi.org/10.1109/TMC.2025.3649412) · TMC 25(6) | 用户提供正式 PDF，摘要、CoRe-S、VaRe-C、主动预计算 | 直接相关的任务分解、可复用调度与数据年龄。论文中的成本与缓存命中指标不能直接代替整项按时率。DOI 含 2025，正式卷期为 2026。 |
| [chen2026](https://doi.org/10.1109/TMC.2026.3665729) · TMC 25(7) | 用户提供正式 PDF，图编码、协作强化学习与评估部分 | DGMA 处理依赖图和资源优化。本文采用分叉汇合任务并另建跨任务精确共享关系。策略适配与原算法目标应明确区分。 |
| [ahmad2026](https://doi.org/10.1109/TMC.2026.3759127) · TMC | [出版方登记题录](https://api.crossref.org/works/10.1109/TMC.2026.3759127)与[IEEE 文章记录](https://ieeexplore.ieee.org/document/11820967/)，未取得全文 | 题名已明确将时限、缓存与多层卸载结合，因此不能把三者联合本身作为首创性主张。正文仅引用研究范围。正式投稿前应核对具体约束、算法和最终页码，必要时补做对比。 |
| [zhang2026](https://doi.org/10.1109/TON.2026.3724386) · ToN 34 | [作者稿](https://arxiv.org/pdf/2506.13626)，摘要、流守恒与拥塞控制 | Zhang、Liu 和 Yeh 联合建模输入与结果流、执行位置及拥塞成本。本文明确已有双向路由先例，进一步考察单次传输占用两端口的离散时间预约。 |
| [zheng2026](https://doi.org/10.1109/TON.2026.3703029) · ToN 34 | [IEEE 摘要](https://ieeexplore.ieee.org/abstract/document/11560997) | Zheng 等允许接收与计算并行，联合优化目的地和顺序，以总完成时间为目标。本稿同时改变排序和放置，并用同权 direct 对照区分两者贡献。 |
| [jitserve2026](https://www.usenix.org/conference/nsdi26/presentation/zhang-wei) · NSDI | [会议论文](https://www.usenix.org/system/files/nsdi26-zhang-wei.pdf)，摘要和附录的时限计分讨论 | JITServe 在请求信息不精确时优化服务目标下的有效吞吐。本文每项等权且拒绝计失败，不将 token 收益换算为任务收益。 |
| [galileo2026](https://www.usenix.org/conference/nsdi26/presentation/saxena) · NSDI | [会议论文](https://www.usenix.org/system/files/nsdi26-saxena.pdf)，摘要与准入控制应用 | Galileo 用尾时延统计界指导控制器。本文的容量筛查是在给定预约下检查必要条件，不能解读为随机工作负载的尾时延保证。 |

## 必要的经典与补充来源

| 来源 | 阅读范围和引用边界 |
|---|---|
| [moore1968](https://doi.org/10.1287/mnsc.15.1.102)、[vehicular2025](https://ieeexplore.ieee.org/abstract/document/10878130) | Moore 的单机迟交数量问题与 Gao 等 TVT 2025 的在线车辆卸载。IEEE 摘要确认纳入 Moore–Hodgson。本文只用本地处理量代理形成排序，既不声称完整复现车辆信息采集过程，也不移植其最优性。 |
| [nguyen2024](https://doi.org/10.1109/JIOT.2024.3425854)、[heft2002](https://doi.org/10.1109/71.993206) | [Nguyen 等作者稿](https://arxiv.org/abs/2507.18864)说明快速接纳问题，正式 IoT-J 为 2024 年。HEFT 的优先排序和空隙插入见[原论文第 4.1 节](https://disco.ethz.ch/courses/fs14/seminar/paper/Jochen/4.pdf)。本稿中的最早交付选站还需考虑返回路径。 |
| [amadeo2024](https://doi.org/10.1109/TMC.2023.3237765)、[lou2024](https://doi.org/10.1109/TMC.2023.3238868) | 用户提供的两份 TMC 23(2) 原文。前者关注可复用计算放置和输入传输成本，后者研究带宽受限及启动成本下的依赖任务调度。以正式卷期为准，早期 DOI 含 2023。 |
| [he2024](https://doi.org/10.1109/INFOCOM52122.2024.10621100)、[he2026](https://arxiv.org/abs/2610.11224) | 先前 INFOCOM 工作的[作者公开版](https://arxiv.org/abs/2401.03620)与用户提供的五人合著预印本是不同工作。后者同时处理更新开销与双时间尺度决策，按预印本引用，未认定为已录用的 TMC 论文。 |
| [li2020](https://doi.org/10.1109/TWC.2020.2985039)、[sun2021](https://doi.org/10.1109/TWC.2020.3030889)、[dai2024](https://ieeexplore.ieee.org/document/9999483/) | [下行与重复执行的权衡](https://arxiv.org/abs/1903.10837)、[车辆中的首个响应](https://arxiv.org/abs/2002.08833)及 Dai 等的异构复制与作业中断概率。补算并非新概念。本稿关注同一版本额外执行在多消费者与共用端口下是否改变整项交付数量。 |

## 与实验设计的对应

- **直接比较对象**使用相同查询、准入、额外执行额度和端口预约。首次触发补算并非 AR 独占。对既有论文的原生验证、适配性能和同一调度框架内的策略消融应分表。
- **比较尺度**以原始到达的完整任务为分母。被拒绝的任务保留在计分中。主比较只有 AR 对 direct，按种子配对并等权平均各场景。带宽、缓存与其他调度变体的差异均属探索性结果。
- **论文组织**先给一个能手算的选择冲突，再说明现有工作能解决的部分、剩余问题和可证边界。图表分别说明目标、方法、数据与代价。叙述和例子独立撰写，不沿用参考论文的文字或图片。
- **资料限制**本文未把只有摘要或题录的论文当成已完成代码复现的证据。正式定稿前需用全文复查最接近的近期工作，尤其是 Ahmad 等，并更新在线发表记录。
