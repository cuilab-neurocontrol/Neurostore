# 数据格式设计决策

本文档解释 neurostore 数据格式背后的设计决策与权衡。

---

## 为什么选择 Delta Lake

### 对比方案

| 方案 | 优势 | 劣势 |
|------|------|------|
| 直接读 NWB-HDF5 | 零转换成本 | 查询慢、无法跨文件聚合、不支持 SQL |
| 纯 Parquet 文件 | 列式存储、查询快 | 无 ACID 事务、无 schema 演进、无删除/更新 |
| SQLite / PostgreSQL | 成熟的 SQL、事务支持 | 大规模数值数据存储效率低、不适合列式扫描 |
| **Delta Lake** | 列式存储 + ACID 事务 + schema 演进 + 删除/更新 | 需要额外依赖 |

### 选择理由

1. **ACID 事务**：ingestion pipeline 按顺序写入多张表，sessions 表最后写入作为完成标记。Delta Lake 的事务日志保证中途失败不会留下不一致状态。

2. **Predicate pushdown**：按 `session_id` 分区后，查询单个会话的数据只需读取对应分区，而非扫描整个表。对于 spikes 表（可能有数百万行），这是关键性能优化。

3. **Schema 演进**：随着实验范式的变化，表结构可能需要增加字段。Delta Lake 原生支持向后兼容的 schema 演进。

4. **删除支持**：`force=True` 重新导入需要删除旧数据。Delta Lake 的 `delete()` 操作可以按条件删除，纯 Parquet 无法做到。

5. **多引擎兼容**：同一份 Delta Lake 数据可以被 PyArrow、Polars、DuckDB、Spark 同时读取，不需要转换格式。

---

## 为什么拆分为 11 张表

### 范式化 vs 宽表

**方案 A（宽表）**：将所有数据塞入一张大表，每行一个 spike，附带该 spike 对应的 session/unit/channel 全部信息。

**方案 B（范式化，当前方案）**：将数据拆分为多张表，通过 `session_id` 等键关联。

选择范式化的原因：

1. **存储效率**：spikes 表可能有数百万行。如果每行都重复 session 元数据（subject、paradigm、duration 等），存储膨胀严重。

2. **独立查询**：大多数分析只需要部分表。浏览 sessions 不需要加载 spikes；分析 spike timing 不需要 probe 几何信息。范式化允许只读取需要的表。

3. **独立更新**：修正某个 session 的元数据不需要重写 spikes 表。

4. **语义清晰**：每张表有明确的语义边界 — probes 是物理设备、channels 是电极位置、units 是分选结果、spikes 是时间序列。

### 11 张表的划分逻辑

```
物理层：probes → channels
分选层：units → spikes
行为层：trials → behavior → hand_trajectories → markers → events
元数据层：sessions → paradigm_schemas
```

每张表对应 NWB 文件中的一个独立数据结构，映射关系直观。

---

## 分区策略

### 为什么按 session_id 分区

绝大多数查询场景都是「查看某个 session 的数据」。按 `session_id` 分区使得：

- **单 session 查询**只读取一个分区目录（一组 Parquet 文件），跳过所有其他 session 的数据
- **删除 session** 可以直接删除对应分区，不影响其他数据
- **并行导入**多个 session 时，写入不同分区，无冲突

### 例外

| 表 | 分区策略 | 原因 |
|----|---------|------|
| sessions | 无分区 | 数据量小（每个 session 一行），全表扫描即可 |
| paradigm_schemas | 无分区 | 数据量极小，全局元数据 |

---

## JSON metadata 字段的设计权衡

### 问题

不同实验范式的 trial 参数不同：
- Interception 有 `target_direction`、`target_speed`
- CenterOut 有 `target_position`、`hold_time`
- 未来的范式可能有完全不同的字段

### 方案对比

| 方案 | 优缺点 |
|------|--------|
| 为每个范式创建不同的表 | 类型安全，但表数量爆炸，代码复杂 |
| 宽表 + 大量 nullable 列 | 简单，但 schema 不断膨胀，空值浪费 |
| **JSON 字符串列** | 灵活，支持异构数据，但失去类型安全和列式过滤 |

### 当前选择

采用 JSON 字符串列（`metadata`、`params`、`values_json`），原因：

1. **灵活性优先**：神经科学实验范式多变，无法预定义所有字段
2. **配合 paradigm_schemas 表**：通过 `paradigm_schemas` 表提供字段的语义描述，弥补 JSON 缺乏类型信息的不足
3. **DuckDB 的 JSON 支持**：可以在 SQL 中用 `json_extract()` 查询 JSON 字段
4. **数值数据不走 JSON**：真正的高频数值数据（spike timestamps、coordinates）使用原生类型列，JSON 只用于低频的元数据

---

## sessions 表作为完成标记

### 设计

在 ingestion pipeline 中，sessions 表**最后写入**。如果 ingestion 中途失败（比如提取 spikes 时出错），sessions 表中不会有这个 session 的记录。

### 好处

1. **幂等性检查**：`session_exists()` 只需检查 sessions 表是否有对应记录，一次 predicate pushdown 查询即可
2. **失败恢复**：中途失败的 session 在 sessions 表中无记录，不会被误认为已完成。重新运行 ingestion 时，系统知道需要重新处理
3. **无需额外状态表**：不需要维护单独的「导入状态」或「任务队列」表

### 代价

中途失败会留下「孤儿数据」（probes、channels 等已写入但 sessions 未写入）。这些数据在功能上无害（不会被 `session_exists()` 认为已完成），但会占用存储空间。`force=True` 重新导入时会先清理这些数据。

---

## 时间戳使用 float64 秒

### 为什么不用 int64 纳秒或 timestamp 类型

1. **NWB 兼容**：NWB 文件中的 spike_times 和 trial 时间均为 float64 秒，保持一致可避免转换误差
2. **精度足够**：float64 有 ~15 位有效数字，对于秒级表示的时间戳，亚微秒精度绑定有余
3. **计算便利**：NumPy 和 DuckDB 中的时间运算直接使用浮点加减，无需单位转换
4. **例外**：`sessions.date` 使用 `timestamp[us]`，因为它表示的是日历日期而非录制内的时间点

---

## 不可变数据模型

所有核心数据类使用 `@dataclass(frozen=True)`：

- `StorageConfig`：存储路径配置
- `PathMetadata`：路径解析结果
- `IngestResult`：导入操作结果
- `SpikeSlice`：spike 查询结果
- `CheckResult` / `ValidationReport`：验证结果
- `TableConfig`：表配置

不可变设计的好处：
- 消除隐式副作用
- 支持安全的并发访问
- 创建后即可信任，不会被意外修改
- 作为 dict key 或放入 set（frozen dataclass 自动获得 `__hash__`）
