# 教程：探索你的第一份数据集

本教程将带你从零开始，使用 neurostore 浏览已导入的神经数据。完成后你将了解如何：

- 初始化存储配置
- 浏览 sessions、units、trials
- 执行 SQL 查询
- 获取和分析 spike 数据

> **前提**：
> - 已安装 neurostore（`pip install -e .`）
> - 已完成至少一个 NWB 文件的导入（`ingest_session()`）
> - Delta Lake 数据目录已有数据

---

## 第 1 步：初始化存储配置

neurostore 的所有操作都需要一个 `StorageConfig` 对象，它指向 Delta Lake 数据的根目录。

```python
from neurostore.storage.config import StorageConfig

# 指向你的数据目录
config = StorageConfig(base_path="/data/neurostore_data")
```

如果你设置了环境变量 `NEUROSTORE_DATA_DIR`，也可以这样：

```python
config = StorageConfig.from_env()
```

这个目录下应该有多个子目录，每个子目录对应一张 Delta Lake 表：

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

## 第 2 步：用 Catalog 浏览数据

`Catalog` 是最直观的浏览接口，所有方法都返回 Polars DataFrame。

```python
from neurostore.storage.catalog import Catalog

catalog = Catalog(config)
```

### 查看所有 sessions

```python
sessions = catalog.sessions()
print(sessions)
```

输出类似：

```
shape: (3, 9)
┌──────────────────────────────┬─────────┬─────────────────────┬──────────────┬─────────────┬──────────┬──────────────────────────────┬───────────┬──────────┐
│ session_id                   │ subject │ date                │ paradigm     │ n_channels  │ duration │ source_nwb                   │ has_trials│ metadata │
│ ---                          │ ---     │ ---                 │ ---          │ ---         │ ---      │ ---                          │ ---       │ ---      │
│ str                          │ str     │ datetime[μs]        │ str          │ i32         │ f64      │ str                          │ bool      │ str      │
╞══════════════════════════════╪═════════╪═════════════════════╪══════════════╪═════════════╪══════════╪══════════════════════════════╪═══════════╪══════════╡
│ Max_260321_Interception_001… │ Max     │ 2026-03-21 00:00:00 │ Interception │ 96          │ 1800.5   │ /data/share_rw/Neucyber/Max… │ true      │ {...}    │
│ ...                          │ ...     │ ...                 │ ...          │ ...         │ ...      │ ...                          │ ...       │ ...      │
└──────────────────────────────┴─────────┴─────────────────────┴──────────────┴─────────────┴──────────┴──────────────────────────────┴───────────┴──────────┘
```

### 按条件过滤

```python
# 只看 Max 的 sessions
max_sessions = catalog.sessions(subject="Max")

# 只看 Interception 范式
interception = catalog.sessions(paradigm="Interception")
```

### 查看某个 session 的 units

选一个 `session_id`，查看其中的神经元单元：

```python
session_id = max_sessions["session_id"][0]  # 取第一个

units = catalog.units(session_id=session_id)
print(units)
print(f"共 {len(units)} 个 units")
```

### 查看 trials

```python
trials = catalog.trials(session_id=session_id)
print(trials)
print(f"共 {len(trials)} 个 trials")
```

---

## 第 3 步：用 SQL 查询数据

`QueryEngine` 将所有表注册为 DuckDB 视图，支持任意 SQL 查询。

```python
from neurostore.query.engine import QueryEngine

qe = QueryEngine(config)
```

### 统计每个 session 的 unit 数量

```python
df = qe.sql("""
    SELECT session_id, COUNT(*) as n_units
    FROM units
    GROUP BY session_id
    ORDER BY n_units DESC
""")
print(df)
```

### 查看 trial 参数

trials 表的 `params` 字段是 JSON 格式，可以用 DuckDB 的 `json_extract()` 解析：

```python
df = qe.sql(f"""
    SELECT
        trial_id,
        start_time,
        end_time,
        json_extract(params, '$.outcome') as outcome
    FROM trials
    WHERE session_id = '{session_id}'
    LIMIT 10
""")
print(df)
```

### 跨表 JOIN

```python
df = qe.sql(f"""
    SELECT u.unit_id, u.brain_region, c.x, c.y
    FROM units u
    JOIN channels c
      ON u.session_id = c.session_id
      AND u.channel_id = c.channel_id
    WHERE u.session_id = '{session_id}'
""")
print(df)
```

用完后记得关闭：

```python
qe.close()
```

或者使用 context manager：

```python
with QueryEngine(config) as qe:
    df = qe.sql("SELECT COUNT(*) FROM spikes")
    print(df)
```

---

## 第 4 步：获取 spike 数据

spike 分析是最常见的操作场景。

### 方式 A：通过 Catalog

```python
# 获取指定 units 在指定时间窗口的 spikes
spike_slice = catalog.get_spikes(
    session_id=session_id,
    unit_ids=[0, 1, 2],
    t_start=10.0,
    t_end=30.0,
)

print(f"获取到 {len(spike_slice.timestamps)} 个 spikes")
print(f"时间范围: {spike_slice.time_range}")
print(f"涉及 units: {set(spike_slice.unit_ids)}")
```

`SpikeSlice` 返回的是 NumPy 数组，可以直接用于后续计算：

```python
import numpy as np

# 计算每个 unit 的发放率
for uid in set(spike_slice.unit_ids):
    mask = spike_slice.unit_ids == uid
    n_spikes = mask.sum()
    duration = spike_slice.time_range[1] - spike_slice.time_range[0]
    rate = n_spikes / duration
    print(f"Unit {uid}: {rate:.1f} Hz")
```

### 方式 B：按 trial 获取 spikes

```python
with QueryEngine(config) as qe:
    # 获取第一个 trial 内的 spikes
    trial_id = trials["trial_id"][0]

    result = qe.get_spikes_by_trial(
        session_id=session_id,
        trial_id=trial_id,
    )
    print(f"Trial {trial_id} 内有 {len(result['timestamp'])} 个 spikes")
```

### 方式 C：按 marker 对齐 spikes

```python
with QueryEngine(config) as qe:
    result = qe.get_spikes_by_marker(
        session_id=session_id,
        marker_type="trial_start",
        window_before=0.2,
        window_after=1.0,
    )
    # result 包含 unit_id, timestamp, marker_timestamp
    # 可以计算相对于 marker 的时间
    relative_time = result["timestamp"] - result["marker_timestamp"]
```

---

## 下一步

- 查看 [表结构参考](../reference/table-schemas.md) 了解每张表的完整字段定义
- 查看 [查询与操作指南](../how-to/query-data-formats.md) 了解更多查询场景
- 查看 [设计决策](../explanation/design-decisions.md) 理解数据格式的设计原因
