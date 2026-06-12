# Neurostore 数据格式文档

Neurostore 是一个基于 **NWB (Neurodata Without Borders)** 和 **Delta Lake** 的神经数据管理系统。它将 NWB-HDF5 文件中的多模态神经记录数据转换为 11 张规范化的 Delta Lake 表，支持通过 Catalog API、SQL (DuckDB) 和 PyArrow/Polars/NumPy 进行高效查询。

---

## 文档导航

本文档遵循 [Diataxis](https://diataxis.fr/) 框架组织，分为四个象限：

### 教程（学习导向）

从零开始，跟随步骤学习。

- [导入你的第一个 NWB 文件](tutorials/ingest-first-session.md) — 初始化存储、导入、验证完整性
- [探索你的第一份数据集](tutorials/explore-data.md) — 初始化配置、浏览数据、执行查询、分析 spikes

### 操作指南（任务导向）

解决具体问题的实用步骤。

- [Ingestion 操作指南](how-to/ingest.md) — 幂等检查、强制重导、sorter 过滤、overrides、批量/并行导入、删除 session、验证
- [自动化 Ingestion](how-to/automate-ingestion.md) — `daily_ingest.py`、守护进程、cron 定时任务
- [查询与操作数据](how-to/query-data-formats.md) — 按 subject/paradigm/brain_region 过滤、跨表 JOIN、spike 对齐、数据导出

### 参考（信息导向）

完整的技术规格。

- [Ingestion API 参考](reference/ingestion-api.md) — `ingest_session()`、`IngestResult`、`PathMetadata`、`validate_round_trip()` 等完整签名
- [表结构参考](reference/table-schemas.md) — 11 张表的字段定义、类型、分区键、排序键、表间关系
- [数据流与转换映射](reference/data-flow.md) — NWB → Extractor → Delta Lake 的完整映射、路径解析规则、写入顺序

### 解释（理解导向）

设计背后的思考与权衡。

- [数据格式设计决策](explanation/design-decisions.md) — 为什么选择 Delta Lake、为什么拆分 11 张表、分区策略、JSON 字段权衡、sessions 作为完成标记

---

## 快速概览

### 数据流

```
NWB-HDF5 文件
    ↓  路径解析 + 10 个 Extractor
Delta Lake 表 (11 张)
    ↓
Catalog API / SQL (DuckDB) / PyArrow / Polars / NumPy
```

### 核心表

| 表 | 内容 | 典型行数 |
|----|------|---------|
| sessions | 录制会话元数据 | 每 session 1 行 |
| probes | 探针设备信息 | 每 session 1-4 行 |
| channels | 电极通道位置 | 每 session 32-384 行 |
| units | 分选后的神经元 | 每 session 10-200 行 |
| spikes | 脉冲时间戳 | 每 session 数十万-数百万行 |
| trials | 行为试次 | 每 session 20-500 行 |
| behavior | 行为时间序列 | 每 session 数千-数万行 |
| hand_trajectories | 手部三维运动轨迹（可选） | 每 session 0-数十万行 |
| markers | 事件标记 | 每 session 数十-数百行 |
| events | 可选事件 | 预留 |
| paradigm_schemas | 范式字段定义 | 全局少量行 |

### 快速开始

```python
from neurostore.storage.config import StorageConfig
from neurostore.storage.catalog import Catalog

config = StorageConfig(base_path="/path/to/neurostore_data")
catalog = Catalog(config)

# 浏览 sessions
print(catalog.sessions())

# 获取 spikes
spikes = catalog.get_spikes(session_id="Max_260321_Interception_001_bmi")
```

详细步骤见 [教程](tutorials/explore-data.md)。
