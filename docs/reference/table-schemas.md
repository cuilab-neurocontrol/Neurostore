# 表结构参考

本文档列出 neurostore 所有 Delta Lake 表的完整 schema 定义。所有 schema 均使用 [PyArrow](https://arrow.apache.org/docs/python/) 类型系统。

---

## 总览

| 表名 | 用途 | 分区键 | 排序键 |
|------|------|--------|--------|
| [sessions](#sessions) | 录制会话元数据 | — | `date` |
| [probes](#probes) | 探针/设备信息 | `session_id` | — |
| [channels](#channels) | 电极通道位置与属性 | `session_id` | `channel_id` |
| [units](#units) | 分选后的神经元单元 | `session_id` | `unit_id` |
| [spikes](#spikes) | 脉冲时间戳 | `session_id` | `unit_id`, `timestamp` |
| [trials](#trials) | 行为试次元数据 | `session_id` | `start_time` |
| [behavior](#behavior) | 行为时间序列 | `session_id` | `group_name`, `series_name`, `timestamp` |
| [hand_trajectories](#hand_trajectories) | 手部三维运动轨迹（可选） | `session_id` | `timestamp` |
| [markers](#markers) | 试次/epoch 边界与行为事件 | `session_id` | `timestamp` |
| [events](#events) | 事件标记（可选） | `session_id` | `timestamp` |
| [paradigm_schemas](#paradigm_schemas) | Agent 语义发现元数据 | — | `paradigm` |

---

## 表间关系

`session_id` 是贯穿所有表的核心外键。关系如下：

```
sessions (1)
  ├── probes (N)      — session_id
  ├── channels (N)    — session_id, probe_id → probes.probe_id
  ├── units (N)       — session_id, channel_id → channels.channel_id
  ├── spikes (N)      — session_id, unit_id → units.unit_id
  ├── trials (N)      — session_id
  ├── behavior (N)    — session_id
  ├── hand_trajectories (N, 可选) — session_id
  ├── markers (N)     — session_id
  └── events (N)      — session_id
```

> 注意：Delta Lake 不强制外键约束。上述关系通过 ingestion pipeline 的写入顺序和 extractor 逻辑来保证。

---

## 各表详细定义

### sessions

录制会话的元数据。**写入顺序中最后写入**，作为 ingestion 完成标记。

| 字段 | 类型 | 说明 |
|------|------|------|
| `session_id` | `string` | 会话唯一标识符，格式：`{subject}_{date}_{paradigm}_{number}_{control_mode}` |
| `subject` | `string` | 受试者名称 |
| `date` | `timestamp[us]` | 录制日期（微秒精度时间戳） |
| `paradigm` | `string` | 实验范式名称（如 `Interception`、`NPCenterOut`） |
| `n_channels` | `int32` | 通道数量 |
| `duration` | `float64` | 录制时长（秒） |
| `source_nwb` | `string` | 源 NWB 文件的绝对路径 |
| `has_trials` | `bool` | 是否包含 trials 数据 |
| `metadata` | `string` | JSON 序列化的附加元数据 |

- **分区键**：无
- **排序键**：`date`

---

### probes

探针（电极阵列设备）信息。从 NWB 的 `electrode_groups` 提取。

| 字段 | 类型 | 说明 |
|------|------|------|
| `probe_id` | `string` | 探针唯一标识符 |
| `session_id` | `string` | 所属会话 |
| `manufacturer` | `string` | 制造商 |
| `model_name` | `string` | 型号名称 |
| `serial_number` | `string` | 序列号 |
| `ndim` | `int32` | 空间维度数（通常为 2 或 3） |
| `si_units` | `string` | 坐标单位（如 `um`） |
| `n_shanks` | `int32` | 探针杆数量 |
| `metadata` | `string` | JSON 序列化的附加元数据 |

- **分区键**：`session_id`
- **排序键**：无

---

### channels

电极通道的空间位置和属性。从 NWB 的 `electrodes` 表提取，坐标基于 [probeinterface](https://probeinterface.readthedocs.io/) 格式。

| 字段 | 类型 | 说明 |
|------|------|------|
| `channel_id` | `int32` | 通道编号 |
| `session_id` | `string` | 所属会话 |
| `probe_id` | `string` | 所属探针 |
| `shank_id` | `string` | 探针杆标识 |
| `contact_id` | `string` | 触点标识 |
| `x` | `float64` | X 坐标（微米） |
| `y` | `float64` | Y 坐标（微米） |
| `z` | `float64` | Z 坐标（微米） |
| `brain_region` | `string` | 脑区位置 |
| `metadata` | `string` | JSON 序列化的附加元数据 |

- **分区键**：`session_id`
- **排序键**：`channel_id`

---

### units

经过 spike sorting 后的神经元单元。

| 字段 | 类型 | 说明 |
|------|------|------|
| `unit_id` | `int64` | 单元 ID（全局唯一） |
| `session_id` | `string` | 所属会话 |
| `channel_id` | `int32` | 主通道编号 |
| `brain_region` | `string` | 脑区位置 |
| `metadata` | `string` | JSON 序列化的附加元数据 |

- **分区键**：`session_id`
- **排序键**：`unit_id`

---

### spikes

单个脉冲的时间戳。这是数据量最大的表，从 NWB `units["spike_times"]` 展平而来。

| 字段 | 类型 | 说明 |
|------|------|------|
| `session_id` | `string` | 所属会话 |
| `unit_id` | `int64` | 所属神经元单元 |
| `timestamp` | `float64` | 脉冲时间（秒） |

- **分区键**：`session_id`
- **排序键**：`unit_id`, `timestamp`

---

### trials

行为试次的元数据。从 NWB 的 `trials` 表提取。

| 字段 | 类型 | 说明 |
|------|------|------|
| `trial_id` | `string` | 试次唯一标识符 |
| `session_id` | `string` | 所属会话 |
| `start_time` | `float64` | 试次开始时间（秒） |
| `end_time` | `float64` | 试次结束时间（秒） |
| `paradigm` | `string` | 实验范式 |
| `params` | `string` | JSON 序列化的试次参数（异构字段，如 `target_direction`、`outcome`） |

- **分区键**：`session_id`
- **排序键**：`start_time`

---

### behavior

行为时间序列数据。从 NWB processing modules 中的 `BehavioralTimeSeries` 和 `BehavioralEvents` 提取。

| 字段 | 类型 | 说明 |
|------|------|------|
| `session_id` | `string` | 所属会话 |
| `timestamp` | `float64` | 时间戳（秒） |
| `group_name` | `string` | 数据组名（如 `pos`、`coeff`、`state`、`trial`、`frame`） |
| `series_name` | `string` | 序列名（如 `pos`、`vel`、`target pos`、`FrameInfoTable`） |
| `values` | `list<float64>` | 数值数据（如 `[x, y]` 或 `[v1, v2, ...]`） |
| `values_json` | `string` | JSON 数据（帧信息、试次信息等非数值数据） |

- **分区键**：`session_id`
- **排序键**：`group_name`, `series_name`, `timestamp`

> `values` 和 `values_json` 互补使用：数值型数据存入 `values`（零拷贝访问），非数值型存入 `values_json`。

---

### hand_trajectories

手部三维运动轨迹数据。从 NWB `processing["behavior"]` 中的 `ViconMotion` `SpatialSeries` 提取。该表为可选数据表：没有 Vicon motion 数据的 session 写入 0 行，不创建该 session 的数据分区。

| 字段 | 类型 | 说明 |
|------|------|------|
| `session_id` | `string` | 所属会话 |
| `timestamp` | `float64` | 时间戳（秒） |
| `x` | `float64` | X 坐标 |
| `y` | `float64` | Y 坐标 |
| `z` | `float64` | Z 坐标 |

- **分区键**：`session_id`
- **排序键**：`timestamp`

---

### markers

试次边界、epoch 边界和行为事件标记。从 NWB processing modules、epochs 和 trial boundaries 提取。

| 字段 | 类型 | 说明 |
|------|------|------|
| `marker_id` | `string` | 标记唯一标识符 |
| `session_id` | `string` | 所属会话 |
| `timestamp` | `float64` | 标记时间（秒） |
| `marker_type` | `string` | 标记类型 |
| `metadata` | `string` | JSON 序列化的附加元数据 |

- **分区键**：`session_id`
- **排序键**：`timestamp`

---

### events

可选的事件标记表。当前为占位表，extractor 返回空表。

| 字段 | 类型 | 说明 |
|------|------|------|
| `event_id` | `string` | 事件唯一标识符 |
| `session_id` | `string` | 所属会话 |
| `timestamp` | `float64` | 事件时间（秒） |
| `event_type` | `string` | 事件类型 |
| `metadata` | `string` | JSON 序列化的附加元数据 |

- **分区键**：`session_id`
- **排序键**：`timestamp`

---

### paradigm_schemas

实验范式的字段定义，用于 Agent 语义发现。

| 字段 | 类型 | 说明 |
|------|------|------|
| `paradigm` | `string` | 范式名称 |
| `field_name` | `string` | 字段名称 |
| `field_type` | `string` | 字段类型描述 |
| `description` | `string` | 字段语义说明 |

- **分区键**：无
- **排序键**：`paradigm`

---

## 通用约定

### ID 命名

| ID 字段 | 类型 | 唯一性范围 | 生成规则 |
|---------|------|-----------|---------|
| `session_id` | `string` | 全局 | `{subject}_{date}_{paradigm}_{number}_{control_mode}` |
| `probe_id` | `string` | 会话内 | 来自 NWB electrode_group 名称 |
| `channel_id` | `int32` | 会话内 | NWB electrodes 表索引 |
| `unit_id` | `int64` | 会话内 | NWB units 表索引 |
| `trial_id` | `string` | 会话内 | 自动生成 |
| `marker_id` | `string` | 会话内 | 自动生成 |
| `event_id` | `string` | 会话内 | 自动生成 |

### 时间戳

- 类型统一为 `float64`，单位为**秒**
- 表示录制内的绝对时间（或会话内相对时间）
- `sessions.date` 例外，使用 `timestamp[us]` 类型表示日历日期

### JSON metadata 字段

多个表包含 `metadata` 或 `params` 字段，存储为 JSON 序列化字符串：

- 用于存放异构数据（不同会话/范式的字段可能不同）
- 读取后需 `json.loads()` 解析
- 允许为空字符串 `""` 或空对象 `"{}"`

---

## 源码位置

每张表的 schema 定义位于独立文件中：

| 文件 | 定义 |
|------|------|
| `src/neurostore/schemas/sessions.py` | `SESSIONS_SCHEMA` |
| `src/neurostore/schemas/probes.py` | `PROBES_SCHEMA` |
| `src/neurostore/schemas/channels.py` | `CHANNELS_SCHEMA` |
| `src/neurostore/schemas/units.py` | `UNITS_SCHEMA` |
| `src/neurostore/schemas/spikes.py` | `SPIKES_SCHEMA` |
| `src/neurostore/schemas/trials.py` | `TRIALS_SCHEMA` |
| `src/neurostore/schemas/behavior.py` | `BEHAVIOR_SCHEMA` |
| `src/neurostore/schemas/hand_trajectories.py` | `HAND_TRAJECTORIES_SCHEMA` |
| `src/neurostore/schemas/events.py` | `EVENTS_SCHEMA` |
| `src/neurostore/schemas/markers.py` | `MARKERS_SCHEMA` |
| `src/neurostore/schemas/paradigm_schemas.py` | `PARADIGM_SCHEMAS_SCHEMA` |

中央注册表位于 `src/neurostore/schemas/registry.py`，通过 `TABLE_REGISTRY` 提供只读访问。
