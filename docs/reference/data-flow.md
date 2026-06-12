# 数据流与转换映射

本文档描述数据从 NWB 源文件到 Delta Lake 表的完整转换过程。

---

## 整体数据流

```
NWB-HDF5 文件 (pynwb)
       │
       ├── 文件路径 ──→ [路径解析器] ──→ PathMetadata
       │                                   (dataset, subject, paradigm, ...)
       │
       └── NWB 内容 ──→ [10 个 Extractor] ──→ 10 张 NWB 派生 PyArrow Table
                              │
                              ▼
                     [Delta Lake Writer]
                     按固定顺序写入，schema 校验
                              │
                              ▼
                     Delta Lake 表（Parquet + 事务日志）
                              │
                     ┌────────┼────────┐
                     ▼        ▼        ▼
                  Catalog  QueryEngine  Reader
                 (浏览API)  (SQL查询)  (直接读取)
                     │        │        │
                     ▼        ▼        ▼
                  Polars   Polars    PyArrow
                DataFrame  DuckDB   NumPy
```

---

## Extractor 映射表

每个 extractor 从 NWB 文件的特定结构中提取数据，转换为对应的 PyArrow Table。

| Extractor | NWB 源结构 | 目标表 | 关键逻辑 |
|-----------|-----------|--------|---------|
| `probe_extractor` | `nwb.electrode_groups` | probes | 每个 electrode_group 映射为一条 probe 记录 |
| `channel_extractor` | `nwb.electrodes` | channels | 提取 x/y/z 坐标，从 `location` 字段解析 `brain_region` |
| `unit_extractor` | `nwb.units` | units | 支持 `sorter_filter` 过滤，返回选中行的索引供 spike 提取使用 |
| `spike_extractor` | `nwb.units["spike_times"]` | spikes | 将多单元的 spike_times 展平为 `(session_id, unit_id, timestamp)` 三元组 |
| `trial_extractor` | `nwb.trials` | trials | 异构的 trial 参数序列化为 JSON `params` |
| `marker_extractor` | `nwb.processing`, `nwb.epochs`, `nwb.trials` | markers | 从 BehavioralEvents、epochs、trial 边界创建标记 |
| `behavior_extractor` | `nwb.processing` (BehavioralTimeSeries/Events) | behavior | 数值 → `values` 列表，非数值 → `values_json` 字符串 |
| `hand_trajectory_extractor` | `nwb.processing["behavior"].data_interfaces["ViconMotion"]` | hand_trajectories | 可选 Vicon motion 数据，前三列映射为 `x/y/z` |
| `event_extractor` | — | events | 占位实现，返回空表 |
| `session_extractor` | NWB 元数据 + PathMetadata | sessions | 合并 NWB 内在元数据和路径推导的元数据 |

### Extractor 源码位置

所有 extractor 位于 `src/neurostore/ingestion/extractors/` 目录下。

---

## 写入顺序

Ingestion pipeline 按以下固定顺序写入表，**sessions 表最后写入**作为完成标记：

```
1. probes
2. channels
3. units
4. spikes
5. trials
6. markers
7. behavior
8. hand_trajectories
9. events
10. paradigm_schemas
11. sessions          ← 最后写入（完成标记）
```

> 此顺序定义在 `src/neurostore/schemas/registry.py` 的 `INGESTION_ORDER` 常量中。
> 实际写入实现在 `src/neurostore/ingestion/pipeline.py` 的 `_extract_and_write()` 函数中。

如果 ingestion 中途失败，sessions 表中不会有该会话的记录，因此可以用 `session_exists()` 检查 ingestion 是否完成。

---

## 路径解析

### 支持的目录结构

neurostore 支持两种目录结构，通过 `formatted_data` 锚点自动检测：

**4 级结构（Neucyber）：**

```
/.../share_rw/{dataset}/{subject}/{category}/{date}_{paradigm}_{number}/formatted_data/{nwb_file}
```

示例：
```
/data/share_rw/Neucyber/Max/Brain_control/260321_Interception_001/formatted_data/standard_data_bmi.nwb
```

解析结果：
- `dataset` = `Neucyber`
- `subject` = `Max`
- `category` = `Brain_control`
- `date` = `260321`
- `paradigm` = `Interception`
- `session_number` = `001`

**3 级结构（Neuropixels）：**

```
/.../share_rw/{dataset}/{subject}/{date}_{paradigm}_{number}/formatted_data/{nwb_file}
```

示例：
```
/data/share_rw/Neuropixels/Monkey01/260326_NPCenterOut_001/formatted_data/standard_data_np.nwb
```

解析结果：
- `dataset` = `Neuropixels`
- `subject` = `Monkey01`
- `category` = `""` （空）
- `date` = `260326`
- `paradigm` = `NPCenterOut`
- `session_number` = `001`

### 检测逻辑

路径解析器通过 `share_rw` 锚点到 `formatted_data` 的层级深度来区分两种结构：
- 深度 >= 5 → 4 级结构
- 深度 = 4 → 3 级结构

> 源码：`src/neurostore/ingestion/path_parser.py`

---

## NWB 文件名约定

文件名决定了 `control_mode` 和推荐的 sorter：

| 文件名模式 | control_mode | sorter |
|-----------|-------------|--------|
| `standard_data_bmi.nwb` | `bmi` | `kilosort2.5` |
| `standard_data_no_sort_bmi.nwb` | `bmi` | `consensus` |
| `standard_data_manual.nwb` | `manual` | `kilosort2.5` |
| `standard_data_no_sort_manual.nwb` | `manual` | `consensus` |
| `standard_data_bhv_bmi.nwb` | `bmi` | — （仅行为数据） |
| `continuous_behavior_manual.nwb` | `manual` | — （仅行为数据） |
| `standard_data_np.nwb` | `np` | — （Neuropixels） |
| `neural_data.nwb` | `np` | — （Neuropixels 原始） |

判断逻辑：
- 文件名包含 `manual` → `control_mode = "manual"`
- 文件名包含 `_np` 或等于 `neural_data.nwb` → `control_mode = "np"`
- 其他情况 → `control_mode = "bmi"`

---

## session_id 构成

```
session_id = "{subject}_{date}_{paradigm}_{session_number}_{control_mode}"
```

示例：`Max_260321_Interception_001_bmi`

可通过 `PathMetadata` 的 `overrides` 参数覆盖任意字段（用于路径结构不标准的文件，如 Blackrock 格式）。

---

## 幂等性保证

| 机制 | 说明 |
|------|------|
| `session_exists()` | 基于 `source_nwb` 路径检查 sessions 表，利用 predicate pushdown |
| 重复导入跳过 | 已存在的会话默认跳过，返回 `error="already_ingested"` |
| `force=True` | 先调用 `delete_session()` 删除旧数据，再重新导入 |
| `delete_session()` | 使用 Delta Lake 的 delete 操作，按 `session_id` 删除所有表的相关数据 |

---

## 输出接口

导入完成后，数据可通过以下方式访问：

| 接口 | 类 | 返回格式 | 典型场景 |
|------|------|---------|---------|
| Catalog API | `Catalog` | Polars DataFrame / SpikeSlice | 浏览式查询，快速探索 |
| SQL 查询 | `QueryEngine` | Polars DataFrame / NumPy dict | 复杂 JOIN 查询，跨表分析 |
| 直接读取 | `read_table()` | PyArrow Table | 底层数据访问 |
| Polars 读取 | `read_table_as_polars()` | Polars DataFrame | DataFrame 操作 |
| NumPy 列读取 | `read_column_as_numpy()` | NumPy ndarray | 数值计算 |
