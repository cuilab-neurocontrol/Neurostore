# 查询与操作数据指南

本指南展示常见的数据查询和操作场景。每个场景独立，可直接跳到你需要的部分。

> **前提**：已完成至少一个 session 的 ingestion，Delta Lake 表中有数据。

---

## 初始化

所有操作都需要先创建 `StorageConfig`：

```python
from neurostore.storage.config import StorageConfig

# 方式 1：指定路径
config = StorageConfig(base_path="/path/to/neurostore_data")

# 方式 2：从环境变量
config = StorageConfig.from_env("NEUROSTORE_DATA_DIR")

# 方式 3：默认路径 ./neurostore_data
config = StorageConfig.default()
```

---

## 使用 Catalog API 浏览数据

`Catalog` 提供高层浏览接口，返回 Polars DataFrame。

```python
from neurostore.storage.catalog import Catalog

catalog = Catalog(config)
```

### 按 subject 过滤 sessions

```python
# 所有 sessions
all_sessions = catalog.sessions()

# 指定 subject
max_sessions = catalog.sessions(subject="Max")

# 指定 paradigm
interception = catalog.sessions(paradigm="Interception")

# 同时过滤
result = catalog.sessions(subject="Max", paradigm="Interception")
```

### 按 brain_region 检索 units

```python
# 某个 session 的所有 units
units = catalog.units(session_id="Max_260321_Interception_001_bmi")

# 按脑区过滤
m1_units = catalog.units(brain_region="M1")

# 同时指定 session 和脑区
result = catalog.units(session_id="Max_260321_Interception_001_bmi", brain_region="M1")
```

### 获取 channels 和 probes

```python
session_id = "Max_260321_Interception_001_bmi"

channels = catalog.channels(session_id)
probes = catalog.probes(session_id)
```

### 获取 trials 和 markers

```python
# 按 session 获取 trials
trials = catalog.trials(session_id="Max_260321_Interception_001_bmi")

# 按 paradigm 获取所有 trials
all_interception_trials = catalog.trials(paradigm="Interception")

# 获取 markers
markers = catalog.markers(session_id="Max_260321_Interception_001_bmi")
```

### 获取 spike 数据

```python
# 获取整个 session 的所有 spikes
spike_slice = catalog.get_spikes(session_id="Max_260321_Interception_001_bmi")

# 指定 unit 和时间范围
spike_slice = catalog.get_spikes(
    session_id="Max_260321_Interception_001_bmi",
    unit_ids=[0, 1, 5],
    t_start=10.0,
    t_end=20.0,
)

# SpikeSlice 包含 NumPy 数组，可直接用于计算
print(spike_slice.unit_ids)     # np.ndarray
print(spike_slice.timestamps)   # np.ndarray
print(spike_slice.time_range)   # (10.0, 20.0)
```

### 获取手部运动轨迹

`hand_trajectories` 是可选表；没有 Vicon motion 数据的 session 会返回 0 行。

```python
session_id = "Max_260609_NPInterception_001_np"

hand = catalog.hand_trajectories(session_id)

print(hand.select(["timestamp", "x", "y", "z"]).head())
```

### 浏览 paradigm_schemas

```python
# 所有范式的字段定义
all_schemas = catalog.paradigm_schemas()

# 指定范式
interception_schema = catalog.paradigm_schemas(paradigm="Interception")
```

---

## 使用 QueryEngine 执行 SQL 查询

`QueryEngine` 将所有 Delta Lake 表注册为 DuckDB 视图，支持任意 SQL。

```python
from neurostore.query.engine import QueryEngine

with QueryEngine(config) as qe:
    # 返回 Polars DataFrame
    df = qe.sql("SELECT * FROM sessions WHERE subject = 'Max'")

    # 返回 NumPy dict
    arrays = qe.sql_to_numpy("SELECT unit_id, timestamp FROM spikes LIMIT 1000")
```

### 按 trial 获取 spikes

```python
with QueryEngine(config) as qe:
    # 获取某个 trial 内的所有 spikes
    result = qe.get_spikes_by_trial(
        session_id="Max_260321_Interception_001_bmi",
        trial_id="trial_001",
        unit_ids=[0, 1, 2],  # 可选：过滤特定 unit
    )
    print(result["unit_id"])     # np.ndarray
    print(result["timestamp"])   # np.ndarray
```

### 按 marker 获取时间窗口内的 spikes

```python
with QueryEngine(config) as qe:
    # 获取 marker 前后各 0.5 秒的 spikes
    result = qe.get_spikes_by_marker(
        session_id="Max_260321_Interception_001_bmi",
        marker_type="trial_start",
        window_before=0.5,
        window_after=0.5,
        unit_ids=[0, 1],  # 可选
    )
    print(result["unit_id"])           # np.ndarray
    print(result["timestamp"])         # np.ndarray
    print(result["marker_timestamp"])  # np.ndarray（对齐参考点）
```

### 自定义 SQL 查询

```python
with QueryEngine(config) as qe:
    # 读取某个时间窗内的 Vicon 手部轨迹
    hand = qe.sql("""
        SELECT timestamp, x, y, z
        FROM hand_trajectories
        WHERE session_id = 'Max_260609_NPInterception_001_np'
          AND timestamp BETWEEN 10.0 AND 20.0
        ORDER BY timestamp
    """)

    # 统计每个 session 的 unit 数量
    df = qe.sql("""
        SELECT session_id, COUNT(*) as n_units
        FROM units
        GROUP BY session_id
        ORDER BY n_units DESC
    """)

    # 跨表 JOIN：获取每个 unit 的通道位置
    df = qe.sql("""
        SELECT u.unit_id, u.brain_region, c.x, c.y, c.z
        FROM units u
        JOIN channels c
          ON u.session_id = c.session_id
          AND u.channel_id = c.channel_id
        WHERE u.session_id = 'Max_260321_Interception_001_bmi'
    """)

    # 查询 JSON 字段（DuckDB 的 json_extract）
    df = qe.sql("""
        SELECT trial_id, json_extract(params, '$.outcome') as outcome
        FROM trials
        WHERE session_id = 'Max_260321_Interception_001_bmi'
    """)
```

---

## 使用底层 Reader API

当需要更精细的控制时，可以直接使用 reader 函数。

```python
from neurostore.storage.reader import (
    read_table,
    read_table_as_polars,
    read_column_as_numpy,
)

# 返回 PyArrow Table（支持列选择和过滤）
arrow_table = read_table(
    config, "spikes",
    columns=["unit_id", "timestamp"],
    filters=[("session_id", "=", "Max_260321_Interception_001_bmi")],
)

# 返回 Polars DataFrame
df = read_table_as_polars(
    config, "units",
    filters=[("session_id", "=", "Max_260321_Interception_001_bmi")],
)

# 返回单列 NumPy 数组
timestamps = read_column_as_numpy(config, "spikes", "timestamp")
```

---

## 导出为其他格式

### 导出为 Polars DataFrame

```python
df = catalog.sessions()
# Polars 原生操作
filtered = df.filter(df["subject"] == "Max")
```

### 导出为 Pandas DataFrame

```python
df = catalog.sessions()
pandas_df = df.to_pandas()
```

### 导出为 NumPy 数组

```python
spike_slice = catalog.get_spikes(session_id="Max_260321_Interception_001_bmi")

# 直接使用 NumPy 数组
import numpy as np
mean_rate = len(spike_slice.timestamps) / (spike_slice.time_range[1] - spike_slice.time_range[0])
```

### 导出为 CSV

```python
df = catalog.sessions()
df.write_csv("sessions_export.csv")
```
