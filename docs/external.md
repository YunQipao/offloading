# 独立日期和跨城市负载检验

## 数据与引用

本轮使用 Hadi Fanaee-T (2013) 的 [Bike Sharing 数据集](https://archive.ics.uci.edu/dataset/275/bike%2Bsharing%2Bdataset)，UCI Machine Learning Repository，[数据 DOI](https://doi.org/10.24432/C5W894)，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 授权。依据数据包中的 Readme.txt，原始计数来自美国华盛顿特区 Capital Bikeshare 的 2011 和 2012 年租车记录。关联论文为 H. Fanaee-T 与 J. Gama 的 [Event labeling combining ensemble detectors and background knowledge](https://doi.org/10.1007/s13748-013-0040-3)。

本项目的处理包括选择完整日期、将各小时计数重排为日曲线、分配确定性模拟种子。仓库不包含数据压缩包、逐小时输入文件或个人标识。数据来源、授权和上述处理说明应随复用的实验材料保留。

## 重建入站曲线

在项目根目录执行以下命令。第二个参数可以换成空目录下的目标 CSV 文件，生成器拒绝覆盖已有文件。

```sh
curl --fail --location 'https://archive.ics.uci.edu/static/public/275/bike+sharing+dataset.zip' -o bike.zip
python3 -B src/external.py bike.zip days.csv
```

- zip 的 SHA-256 为 `b70182d0d0508e9abbb79306ce5c0cec34869000f8220175ac83d11dbe845401`。脚本校验两个 CSV 的内容摘要、小时唯一性、分类之和、每个自然日的合计与工作日标签。
- 2011 年仅用于确定基准尺度。所有实际记录的 8,645 个小时均值为 143.79444765760556 次租车/小时。缺少记录的小时不补零。2012 年不参与此均值估计。
- 2012 年 366 天中有 350 天含 0 至 23 时全部小时记录。剔除 16 个小时数不全的日期，对其余日期按日期升序排列，取从零起算的下标 `floor((2i+1)×350/60)`，其中 i 取 0 至 29。此等距选日规则由本项目制定，与模型输出无关。覆盖 12 个月，含 21 个工作日、9 个非工作日。遗漏不完整日期会降低对异常日的代表性。
- 输出表头为 `seed,date,workday,h0,...,h23`。第 i 行数据对应种子 7200+i，逐小时列为原始 cnt 整数。本轮数据版本生成 720 个小时观测，最小 1、最大 922、均值 236.525。输出文件的 SHA-256 为 `769537a4ee36abcdebcf5e64f2e22a5e8ff686b286d97dd94eb8c101ca306046`。

## 如何解读

单车租用量仅提供外部需求的时变形状和强弱。服务器负载的换算、小时内部到达时刻、任务身份、可复用性、资源和截止时间均由模拟器设定。该检验反映算法对另一城市、多日期负载曲线的适应性，不能据此断言已完成真实计算卸载部署或跨城市空间轨迹复现。每个日期只配一个种子，日期和模拟随机性同时变化，比较应在同一天和同一输入流内配对进行。
