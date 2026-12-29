# 深圳轨迹输入复现

数据取自 Rutgers 的 [Electric Vehicle Data Release V0](https://people.cs.rutgers.edu/~dz220/data.html)，限学术研究。请先确认使用条件并取得相应授权。按发布方要求引用 Wang、Chen、Zhang、Wang 与 Zhang，*Experience: Understanding Long-Term Evolving Patterns of Shared Electric Vehicle Networks*，MobiCom 2019。代码仓库不附原始轨迹、车辆编号、逐条位置或派生请求。

## 在私有目录生成输入

参考环境为 Python 3.12、NumPy 1.26.4、pandas 2.2.3、scikit-learn 1.6.1、SciPy 1.15.2，使用 64 位小端平台。原始压缩包 ETData.rar 的 SHA-256 为 `1f3461fc4f936593bef650ea15be00b4019ebae53bb84f3e330978caf844d219`。从压缩包原样解出 guang.csv，在项目根目录运行以下第一行。若使用支持 RAR5 的 bsdtar，改用第二行即可。二者任选其一。输出路径应尚不存在。

```sh
python3 -B src/prepare_trace.py /private/guang.csv ../input/trace.npz
bsdtar -xOf /private/ETData.rar guang.csv | python3 -B src/prepare_trace.py - ../input/trace.npz
```

使用 `python3 -B src/stage_a.py ../input/trace.npz runs/A 6` 生成本轮请求输入。若完整执行脚本已包含这一步，请避免重复生成。不要向公开仓库提交 `trace.npz` 或 `runs/A/private`。

## 校验与解释

- 脚本核对原 CSV 摘要。原始列名 lat 对应经度，lon 对应纬度。去重并按同车同秒保留文件中首条，稳定按秒排序。2014 年 10 月 22 日共 1,155,653 条原始数据，保留 1,155,477 条独立车辆秒。
- 取东经 114.06°、北纬 22.54° 附近约五公里见方区域，保留 654 辆车、200,857 条记录、75,366 个不同秒值。空间聚类单线程运行，20 个簇，随机状态 42，初始化 10 次。全日空间拟合只用于离线负载校准。模拟任务、权限与服务需求不属于真实车辆观测。
- 输出顺序为 sec、site、homes、catalog。前两项分别是相对当日零时的秒数和空间簇编号，供本轮生成器使用。后两项分别含每簇最近 5 簇和 25 个代表网格，保留以匹配历史输入。
- 参考 `trace.npz` 的 SHA-256 为 `0212bc8a47f906f80298f29eb817b0dc436f423a838a27329baadfc3ea16de5f`。脚本按 `protocol.json` 核验，摘要不符时不写文件。NumPy 1.26.4 采用固定 ZIP 时间戳。若复现环境的聚类、浮点、压缩库或版本不同，摘要仍可能变化。程序打印每个数组按 C 顺序原始字节的 SHA-256，供区分数组内容变化与封装差异。请保留原有校验。

参考输入由 macOS arm64 上的 Python 3.12.14 生成。在实验主机读取已校验文件后，各数组的摘要如下，计算方式为 `hashlib.sha256(array.tobytes(order="C")).hexdigest()`。

| 数组 | 形状 | 类型 | SHA-256 |
|---|---|---|---|
| sec | 200857 | int32 | `41597fdb3351464618a1c5ffea641d2775104556fc2b7ac5fba1ff90cf6f704f` |
| site | 200857 | int16 | `041dde01d81efd2acb4545b7156c65acda3d8c849a52eb51d2bb6de433126099` |
| homes | 20 × 5 | int64 | `9a7c9515afe92adab8c2ce4b91e87747202ccb7b429bb686e40f58f2c90fe044` |
| catalog | 20 × 25 | int32 | `be9b3296944582585e98357277cb6a403f2e701b7a589eb28ee721590fc8858f` |
