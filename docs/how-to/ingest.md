# Ingestion 操作指南

本指南涵盖常见的 ingestion 场景。每个场景独立，可直接跳到你需要的部分。

> **前提**：已调用过 `create_all_tables(config)` 初始化存储。

---

## 基本导入

```python
from neurostore.storage.config import StorageConfig
from neurostore.ingestion.pipeline import ingest_session

config = StorageConfig(base_path="/data/neurostore_data")
result = ingest_session(config, "/path/to/file.nwb")
```

---

## 检查导入是否已完成（幂等性）

重复调用 `ingest_session()` 是安全的。如果该 NWB 文件已经导入过，会直接跳过：

```python
result = ingest_session(config, nwb_path)

if result.error == "already_ingested":
    print(f"已跳过（之前已导入）：{result.session_id}")
elif result.success:
    print(f"导入完成：{result.session_id}")
```

判断依据是 `source_nwb` 路径是否已存在于 sessions 表中。同一文件路径只会导入一次。

---

## 强制重新导入

当源 NWB 文件有更新，或导入参数需要变更时，使用 `force=True`：

```python
result = ingest_session(config, nwb_path, force=True)
```

`force=True` 会先删除该 session 在所有表中的数据，再重新导入。删除操作使用 Delta Lake 的事务性 `delete()`，按 `session_id` 精确删除，不影响其他 session 的数据。

---

## 按 sorter 过滤 units

NWB 文件中可能包含多种 spike sorter 的结果。使用 `sorter_filter` 只导入特定 sorter 的 units：

```python
# 只导入 kilosort2.5 分选的 units
result = ingest_session(
    config,
    nwb_path,
    sorter_filter="kilosort2.5",
)

# 只导入人工审核（consensus）的 units
result = ingest_session(
    config,
    nwb_path,
    sorter_filter="consensus",
)
```

如果指定的 sorter 没有匹配的 units，导入会跳过并返回 `error="no_matching_units"`：

```python
if result.error == "no_matching_units":
    print(f"文件中没有 sorter='{sorter_filter}' 的 units")
```

> 匹配逻辑：NWB units 表中 `sorter` 列的字符串值与 `sorter_filter` 完全匹配。

---

## 使用 overrides 覆盖路径元数据

当 NWB 文件不在标准目录结构下（如 Blackrock 格式），路径解析可能不准确，可以通过 `overrides` 手动指定元数据：

```python
from neurostore.ingestion.path_parser import PathMetadata

# 覆盖部分字段
overrides = PathMetadata(
    subject="Max",
    dataset="Blackrock",
    paradigm="Interception",
)

result = ingest_session(config, nwb_path, overrides=overrides)
```

- 只需提供要覆盖的字段，未指定的字段仍从路径自动解析
- `session_id` 会根据覆盖后的字段重新生成
- 如果需要完全自定义 `session_id`，直接设置 `overrides.session_id`：

```python
overrides = PathMetadata(session_id="custom_session_20260321")
```

---

## 批量导入多个文件

### 顺序导入

```python
import glob

nwb_files = glob.glob("/data/share_rw/**/*.nwb", recursive=True)

results = []
for nwb_path in nwb_files:
    result = ingest_session(config, nwb_path)
    results.append(result)
    status = "OK" if result.success else f"FAIL: {result.error}"
    print(f"[{status}] {result.session_id}")

# 统计
success = sum(1 for r in results if r.success and not r.error)
skipped = sum(1 for r in results if r.error == "already_ingested")
failed = sum(1 for r in results if not r.success)
print(f"完成：{success} 成功 / {skipped} 已跳过 / {failed} 失败")
```

### 并行导入

多个 session 写入不同分区，可以安全并行：

```python
from concurrent.futures import ProcessPoolExecutor, as_completed

def ingest_one(nwb_path: str) -> dict:
    config = StorageConfig(base_path="/data/neurostore_data")  # 每个进程独立创建
    result = ingest_session(config, nwb_path)
    return {"path": nwb_path, "session_id": result.session_id, "success": result.success}

nwb_files = glob.glob("/data/share_rw/**/*.nwb", recursive=True)

with ProcessPoolExecutor(max_workers=4) as executor:
    futures = {executor.submit(ingest_one, p): p for p in nwb_files}
    for future in as_completed(futures):
        r = future.result()
        print(f"[{'OK' if r['success'] else 'FAIL'}] {r['session_id']}")
```

> 注意：`StorageConfig` 对象不能跨进程共享，需在每个进程内单独创建。

---

## 验证导入完整性

导入后对比 Delta Lake 数据与源 NWB 文件：

```python
from neurostore.validation.integrity import validate_round_trip

report = validate_round_trip(config, nwb_path, result.session_id)

for check in report.checks:
    status = "✓" if check.passed else "✗"
    print(f"[{status}] {check.name}: {check.detail}")

if not report.all_passed:
    # 失败时可以强制重导
    result = ingest_session(config, nwb_path, force=True)
```

验证的 5 项检查：`session_exists`、`spike_counts`、`spike_timestamps`、`trial_count`、`channel_count`。

---

## 删除 session 数据

### 删除单个 session

```python
from neurostore.storage.writer import delete_session

delete_session(config, "Max_260321_Interception_001_bmi")
```

此操作会在所有包含 `session_id` 字段的表中删除对应行，使用 Delta Lake 事务性 `delete()`，精确按 `session_id` 匹配。`paradigm_schemas` 表不含 `session_id`，自动跳过。

受影响的表（共 10 张）：`sessions`、`probes`、`channels`、`units`、`spikes`、`trials`、`behavior`、`hand_trajectories`、`events`、`markers`

### 删除并重新导入

```python
# 方式 A：delete_session + ingest_session（手动两步）
delete_session(config, "Max_260321_Interception_001_bmi")
result = ingest_session(config, nwb_path)

# 方式 B：直接使用 force=True（等价，推荐）
result = ingest_session(config, nwb_path, force=True)
```

### 批量删除多个 session

```python
sessions_to_delete = [
    "Max_260321_Interception_001_bmi",
    "Max_260322_Interception_001_bmi",
]

for session_id in sessions_to_delete:
    delete_session(config, session_id)
    print(f"已删除：{session_id}")
```

### 验证删除结果

```python
from neurostore.storage.catalog import Catalog
from neurostore.storage.reader import read_table

catalog = Catalog(config)

# sessions 表中该 session 应不再存在
remaining = catalog.sessions()
assert "Max_260321_Interception_001_bmi" not in remaining["session_id"].to_list()

# 或直接查询各表
spikes = read_table(
    config, "spikes",
    filters=[("session_id", "=", "Max_260321_Interception_001_bmi")]
)
assert spikes.num_rows == 0
```

### 注意事项

- 删除操作**不可逆**，Delta Lake 的事务日志保留操作记录但不自动还原数据
- 删除后若需恢复，需重新运行 `ingest_session()`（源 NWB 文件须仍然存在）
- 删除期间其他进程对同一 session 的读操作仍然安全（Delta Lake MVCC 并发控制）

---

## 查看 IngestResult

每次 `ingest_session()` 都返回一个不可变的 `IngestResult`：

```python
result = ingest_session(config, nwb_path)

print(result.session_id)    # 会话 ID
print(result.source_nwb)    # 源文件绝对路径
print(result.success)       # 是否成功（bool）
print(result.row_counts)    # 各表写入行数 dict
print(result.error)         # 错误信息（None 或字符串）
```

常见的 `error` 值：

| 值 | 含义 |
|----|------|
| `None` | 成功 |
| `"already_ingested"` | 该文件已导入，跳过 |
| `"no_matching_units"` | sorter_filter 无匹配，跳过 |
| 其他字符串 | 导入过程中抛出的异常信息 |
