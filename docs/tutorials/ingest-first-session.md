# 教程：导入你的第一个 NWB 文件

本教程带你完成将一个 NWB 文件导入 neurostore 的完整流程，从初始化存储到验证数据完整性。

> **前提**：
> - 已安装 neurostore（`pip install -e .`）
> - 手上有一个 NWB-HDF5 文件（`.nwb`）
> - 文件路径符合 neurostore 的[目录结构约定](../reference/data-flow.md#路径解析)（或准备使用 overrides）

---

## 第 1 步：初始化存储

首先创建 Delta Lake 表目录结构。只需做一次。

```python
from neurostore.storage.config import StorageConfig
from neurostore.storage.writer import create_all_tables

# 指定数据存放的根目录
config = StorageConfig(base_path="/data/neurostore_data")

# 创建全部 11 张 Delta Lake 表（如果目录已存在则跳过）
create_all_tables(config)
```

执行后，`/data/neurostore_data/` 下会出现 11 个子目录，每个对应一张表：

```
/data/neurostore_data/
├── sessions/
├── probes/
├── channels/
├── units/
├── spikes/
├── trials/
├── behavior/
├── hand_trajectories/
├── events/
├── markers/
└── paradigm_schemas/
```

---

## 第 2 步：导入 NWB 文件

```python
from neurostore.ingestion.pipeline import ingest_session

nwb_path = "/data/share_rw/Neucyber/Max/Brain_control/260321_Interception_001/formatted_data/standard_data_bmi.nwb"

result = ingest_session(config, nwb_path)
```

`ingest_session()` 会依次调用 10 个 extractor，按顺序将数据写入各张 Delta Lake 表。

---

## 第 3 步：检查导入结果

```python
if result.success:
    print(f"导入成功！session_id: {result.session_id}")
    print("各表写入行数：")
    for table, count in result.row_counts.items():
        print(f"  {table}: {count} 行")
else:
    print(f"导入失败：{result.error}")
```

输出示例：

```
导入成功！session_id: Max_260321_Interception_001_bmi
各表写入行数：
  probes: 1 行
  channels: 96 行
  units: 42 行
  spikes: 128543 行
  trials: 120 行
  markers: 248 行
  behavior: 18000 行
  events: 0 行
  sessions: 1 行
```

> `events` 为 0 行是正常的 — 该表当前为占位表，extractor 返回空数据。

---

## 第 4 步：验证数据完整性（可选）

导入完成后，可以运行 round-trip 验证，对比 Delta Lake 中的数据与源 NWB 文件：

```python
from neurostore.validation.integrity import validate_round_trip

report = validate_round_trip(config, nwb_path, result.session_id)

if report.all_passed:
    print("验证通过 ✓")
else:
    print("验证失败：")

for check in report.checks:
    status = "✓" if check.passed else "✗"
    print(f"  [{status}] {check.name}: {check.detail}")
```

验证项目包括：

| 检查项 | 内容 |
|--------|------|
| `session_exists` | sessions 表中存在该会话记录 |
| `spike_counts` | 总 spike 数量与 NWB 匹配 |
| `spike_timestamps` | 第 0 个 unit 的时间戳与 NWB 匹配（精度 1e-10）|
| `trial_count` | trial 数量与 NWB 匹配 |
| `channel_count` | 通道数量与 NWB 匹配 |

---

## 第 5 步：浏览导入的数据

导入完成后，用 Catalog 验证数据是否可以正常访问：

```python
from neurostore.storage.catalog import Catalog

catalog = Catalog(config)

# 查看 sessions
print(catalog.sessions())

# 查看 units
units = catalog.units(session_id=result.session_id)
print(f"共 {len(units)} 个 units")

# 查看 trials
trials = catalog.trials(session_id=result.session_id)
print(f"共 {len(trials)} 个 trials")

# 获取 spikes
spikes = catalog.get_spikes(session_id=result.session_id, t_start=0.0, t_end=10.0)
print(f"前 10 秒内有 {len(spikes.timestamps)} 个 spikes")

# 获取可选的 Vicon 手部轨迹
hand = catalog.hand_trajectories(session_id=result.session_id)
print(f"手部轨迹有 {len(hand)} 行")
```

---

## 下一步

- 继续阅读 [常见 Ingestion 操作指南](../how-to/ingest.md) 了解强制重导、sorter 过滤、批量导入等进阶用法
- 查看 [Ingestion API 参考](../reference/ingestion-api.md) 了解所有参数说明
- 查看 [数据流参考](../reference/data-flow.md) 了解 NWB → Delta Lake 的完整映射逻辑
