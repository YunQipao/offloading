旧版仅保留模拟研究和算法源码。执行实验数据已撤出，旧版完整验证与论文构建依赖已撤出的文件。请使用 v14 的统计和稿件。

# v12 · 共享付费查询与有限联合调度

[结果与判断](REPORT.md) · [三篇参考算法核验](AUDIT.md) · [实验参数](protocol.json) · [配对区间和分层表](results/tables/)

本版通过源码生成方式沿用 v7 语料、v8 放置器、v9 调度及执行器、v10 预测和转发程序、v11 分层开关。需保留完整仓库。生成目录 bin 不入库。使用 Linux、GCC C++17、libbz2、zlib、Python 3.12、pandas 2.2 和 NumPy。请保留断言。纸稿使用 Tectonic 和 ReportLab，见 [编译办法](paper/README.md)。

## 复算与重采样

在 v12 运行 bash verify.sh 可检查清单、重建仿真程序、运行独立小例、重算原始数据并检查文献键。仅复算统计表可运行 python3 -B src/analyze.py。原始样本参与清单，派生表可以重新生成。实机时钟不能逐位复现。

若重采样，请在独立副本中使用新的 results 目录。跨机由一台中继机执行下列函数，CONTROL 和 WORKER 是预先配置的 SSH 别名，DIR1 和 DIR2 为相应主机的 v12 绝对目录。控制主机须有完整依赖，远端只需 cross/worker.py。中继端不解码压缩块。每次编译后完成对应的实测再开始下一项，避免干扰。

~~~sh
# 控制主机
mkdir -p bin results
python3 -B src/live.py long
# 中继机
relay_trial() {
    python3 -B cross/relay.py "$CONTROL" "$WORKER" "$DIR1" "$DIR2" "$@"
}
relay_trial multi long 52300 2 3000
# 控制主机
python3 -B src/live.py remote
# 中继机
relay_trial multi remote 52200 12 30
# 控制主机
python3 -B src/live.py local
python3 -B src/sim.py
JOBS=6 python3 -B src/run.py
python3 -B src/live.py confirm
# 中继机
relay_trial transport 120
# 控制主机
python3 -B src/analyze.py
~~~

## 方法和指标

- 仿真主矩阵为 30 个种子、3 个带宽、4 种负载和 36 种方法。每 400 ms 到达一次。负载码 2、6 为每批固定数，0 为五批 12/2/2/2/2，−4 为 20/0/0/0/0。每条流预热 12 秒、计分 96 秒。每站 3.6 MB，6 秒写额同容量，有效期 24 秒。版本共享概率 60%，不等于实际命中率。统一 15 ms 单向传播和 5 MC 查询，最多 40 ms 读窗口。逐段到期清理和预算继承 v11。独立计算基数计入全部到达块，补算上限为其 20%。执行阶段实际开始后完整计费。
- 仿真 sim.csv.gz 中 n、good、rejected、gain、loss 仅计预热后，后两项对照 lite。按时成功用同一应用全部结果到达判断。资源和规划时间含预热，按 all 分摊。plan_us 是每应用规划微秒，部分方法另有维护工作，尤其 He 的槽更新不全在这一时段内。d99_us 为计入查询排程、维护与建议计算的整批决策 P99 再平均。cpu 为每应用百万周期，kb 为每应用十进制 kB。check 为付费查询次数占全部引用的百分比。时间在仿真中旁路计量。
- 原决策版 native、仅加超时退路 eft，累计增强 adm、reuse、dup、fallback 和旧框架 all。统一加速预算和执行规则，不替原方法添加提前拒绝或补算。all 涉及多项改变。每个实例检查输入指纹、计数、预算和日历无重叠。模拟器有确定的服务时长，不用它衡量预测器效果。
- 实机 local 为十进程，confirm 是见到首轮后独立追加的四方法对照。remote 是三个本地压缩 worker 与一个转发至远端执行压缩的逻辑站，long 为同一结构的两条长流。远端查询仍在控制机的逻辑站执行。每条短流 30 批，每条长流 3000 批，每批 8 个应用、每个应用 4 个块。逻辑链路按端口限速，另有真实 SSH 传输。每 120 ms 允许写入 96 kB，TTL 240 ms。已付查询合并只限同一批的相同不可变版本，超时没有命中权限。
- 实测 direct 为四次试排、固定本地校准和逐引用查询。shared 只改为同版本一次查询。online 让本地负载预测直接参与 Direct 准入。old 为原并发预测 AR。lite 为共享查询、静态本地准入和最多三次试排，仅在接收集相同时允许风险项择优。混合部署中各方法都保留远端耗时反馈。one 为共享查询的单轮 EDF，norisk 关掉二次比较的风险项，fifo 关闭优先级，nocopy 禁止补算。实测 plan_us 是每批规划时间，controller_us 是目录、规划、维护和写入计时之和，未覆盖完整事件循环。cpu 是每应用工作进程 CPU 毫秒，network_kb 是逻辑流量，真实 RPC 字节另计。p95_ms 对已接收应用统计。
- 各方法共用同一条输入流。先按种子内各场景等权平均，再按种子配对重采样 10,000 次。pairs 表为 arm 减 ref，区间未做多重比较校正。两条长流仅描述。discordance 是逐到达配对的拒绝与成功交叉计数，不能作为同队列反事实误拒率。transport.csv 是观察到长流远端调用过少后单独追加的持续链路压力测试，最多 4 个在途块，单独计时，不参与策略排名。
