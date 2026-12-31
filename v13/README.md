旧版仅保留模拟研究和算法源码。执行实验数据已撤出，旧版完整验证与论文构建依赖已撤出的文件。请使用 v14 的统计和稿件。

# v13 · 共享查询后的调度与远程执行

[中文结论](REPORT.md) · [适配与证据范围](AUDIT.md) · [数据表](results/tables/) · [参数](protocol.json)

从完整仓库的 v13 目录运行。需要 Linux、GCC C++17、zlib、libbz2、Python 3.12、NumPy 和 pandas 2.2。沿用 v6–v12 的源码与 v7 压缩语料，保留断言。bash verify.sh 校验文件、编译仿真、测试剪枝、复算统计并核对文献键。单独汇总执行 python3 -B src/report.py。编译论文见 [说明](paper/README.md)。

## 重新采样

在独立副本中以空 results 和 bin 目录开始。控制端依次运行下列命令。每次跨机编译后在中继机执行对应命令，等待结束后再开始下一项。中继使用已设置的 SSH 别名及两端 v13 绝对目录，执行端需要 cross/worker.py。时钟结果会受背景负载影响。

~~~sh
python3 -B src/sim.py
python3 -B src/run.py
python3 -B src/live.py local
python3 -B src/live.py bound
python3 -B src/live.py cheap
python3 -B src/live.py remote
# 中继
python3 -B cross/relay.py "$CONTROL" "$WORKER" "$DIR1" "$DIR2" multi remote 53200 8 25
# 控制
python3 -B src/live.py sustain
# 中继
python3 -B cross/relay.py "$CONTROL" "$WORKER" "$DIR1" "$DIR2" multi sustain 53300 1 1500
# 控制，需原始归档
python3 -B src/ci.py "$NOVEMBER_V6_TRACE"
python3 -B src/dec.py "$DECEMBER_V5_JSONL"
python3 -B src/report.py
~~~

CI 使用既有 Firefox 归档。仓库保留每天及整月的统计，未重新分发原始任务。缺少归档时仍可使用发布的 results 复算，或指定 src/report.py local sim remote sustain bound cheap 跳过 CI。实验条件及代码字段沿用 [v12](../v12/README.md)，本次 gain/loss 以 Swift 为参照。
