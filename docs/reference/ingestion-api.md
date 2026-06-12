# Ingestion API 参考

本文档列出 ingestion 相关的所有公共 API。

---

## ingest_session()

将单个 NWB 文件导入 neurostore Delta Lake 表。

```python
from neurostore.ingestion.pipeline import ingest_session
```

**签名：**

```python
def ingest_session(
    config: StorageConfig,
    nwb_path: str,
    sorter_filter: str | None = None,
    force: bool = False,
    overrides: PathMetadata | None = None,
) -> IngestResult
```

**参数：**

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `config` | `StorageConfig` | — | 存储配置（指向 Delta Lake 根目录） |
| `nwb_path` | `str` | — | NWB 文件路径（自动转为绝对路径） |
| `sorter_filter` | `str \| None` | `None` | 若设置，只导入 NWB units 表中 `sorter` 列等于此值的单元 |
| `force` | `bool` | `False` | 为 `True` 时先删除该 session 的已有数据再重新导入 |
| `overrides` | `PathMetadata \| None` | `None` | 覆盖路径解析结果中指定的字段 |

**返回：** `IngestResult`

**行为说明：**

1. 调用 `parse_nwb_path()` 从文件路径提取 `PathMetadata`，再合并 `overrides`
2. 若 `force=False` 且 `session_exists()` 为 `True`，直接返回 `error="already_ingested"`
3. 若 `force=True`，先调用 `delete_session()` 删除旧数据
4. 使用 `NWBHDF5IO` 打开文件，调用 10 个 extractor 提取数据
5. 按固定写入顺序写入各表，sessions 表最后写入
6. 捕获任何异常，在 `IngestResult.error` 中返回错误信息

**写入顺序（固定）：**
`probes → channels → units → spikes → trials → markers → behavior → hand_trajectories → events → paradigm_schemas → sessions`

---

## IngestResult

不可变的导入操作结果。

```python
from neurostore.ingestion.pipeline import IngestResult
```

**定义：**

```python
@dataclass(frozen=True)
class IngestResult:
    session_id: str
    source_nwb: str
    success: bool
    row_counts: dict[str, int]
    error: str | None = None
```

**字段：**

| 字段 | 类型 | 说明 |
|------|------|------|
| `session_id` | `str` | 导入的 session ID |
| `source_nwb` | `str` | 源 NWB 文件的绝对路径 |
| `success` | `bool` | 是否成功（`already_ingested` 和 `no_matching_units` 也返回 `True`） |
| `row_counts` | `dict[str, int]` | 各表实际写入行数；跳过时为空 dict |
| `error` | `str \| None` | 错误信息；成功时为 `None` |

**常见 error 值：**

| 值 | success | 含义 |
|----|---------|------|
| `None` | `True` | 正常完成 |
| `"already_ingested"` | `True` | 文件已存在，跳过 |
| `"no_matching_units"` | `True` | sorter_filter 无匹配，跳过 |
| 异常字符串 | `False` | 导入过程中发生错误 |

---

## PathMetadata

从 NWB 文件路径解析出的元数据。也用于构造 `overrides`。

```python
from neurostore.ingestion.path_parser import PathMetadata
```

**定义：**

```python
@dataclass(frozen=True)
class PathMetadata:
    dataset: str | None = None
    subject: str | None = None
    category: str | None = None
    date: str | None = None
    paradigm: str | None = None
    session_number: str | None = None
    control_mode: str | None = None   # 'bmi', 'manual', 或 'np'
    session_id: str | None = None
```

**字段：**

| 字段 | 说明 | 示例 |
|------|------|------|
| `dataset` | 数据集名称（目录层级提取） | `"Neucyber"` |
| `subject` | 受试者名称 | `"Max"` |
| `category` | 分类目录（仅 4 级结构） | `"Brain_control"` |
| `date` | 录制日期字符串 | `"260321"` |
| `paradigm` | 实验范式名称 | `"Interception"` |
| `session_number` | 会话编号 | `"001"` |
| `control_mode` | 控制模式 | `"bmi"`, `"manual"`, `"np"` |
| `session_id` | 完整会话 ID | `"Max_260321_Interception_001_bmi"` |

**session_id 生成规则：**

```
session_id = f"{subject}_{date}_{paradigm}_{session_number}_{control_mode}"
```

当通过 `overrides` 传入时，`session_id` 会根据覆盖后的字段重新生成，除非 `overrides.session_id` 本身被显式设置。

---

## parse_nwb_path()

从 NWB 文件路径解析 `PathMetadata`。

```python
from neurostore.ingestion.path_parser import parse_nwb_path
```

**签名：**

```python
def parse_nwb_path(
    nwb_path: str,
    overrides: PathMetadata | None = None,
) -> PathMetadata
```

**路径结构识别规则：**

以 `formatted_data` 为锚点向上数层级：

| 结构 | 层级深度（`share_rw` 到 `formatted_data`）| 解析结果 |
|------|----------------------------------------|---------|
| 4 级（Neucyber） | ≥ 5 | dataset / subject / category / session_dir |
| 3 级（Neuropixels） | 4 | dataset / subject / session_dir（无 category）|

`control_mode` 从 NWB 文件名推断：
- 含 `manual` → `"manual"`
- 含 `_np` 或文件名为 `neural_data.nwb` → `"np"`
- 其他 → `"bmi"`

---

## validate_round_trip()

对比 Delta Lake 中的数据与源 NWB 文件，验证导入完整性。

```python
from neurostore.validation.integrity import validate_round_trip
```

**签名：**

```python
def validate_round_trip(
    config: StorageConfig,
    nwb_path: str,
    session_id: str,
) -> ValidationReport
```

**参数：**

| 参数 | 类型 | 说明 |
|------|------|------|
| `config` | `StorageConfig` | 存储配置 |
| `nwb_path` | `str` | 源 NWB 文件路径 |
| `session_id` | `str` | 要验证的 session ID |

**返回：** `ValidationReport`

---

## ValidationReport

不可变的验证报告。

```python
from neurostore.validation.integrity import ValidationReport, CheckResult
```

**定义：**

```python
@dataclass(frozen=True)
class ValidationReport:
    session_id: str
    source_nwb: str
    checks: tuple[CheckResult, ...]
    all_passed: bool

@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    detail: str
```

**验证项（checks）：**

| name | 验证内容 | 通过条件 |
|------|---------|---------|
| `session_exists` | sessions 表中有该 session | 恰好 1 行 |
| `spike_counts` | 总 spike 数量 | NWB 与 Delta Lake 相等 |
| `spike_timestamps` | unit 0 的时间戳 | `numpy.allclose(atol=1e-10)` |
| `trial_count` | trial 数量 | NWB 与 Delta Lake 相等 |
| `channel_count` | 通道数量 | NWB 与 Delta Lake 相等 |

---

## create_all_tables()

初始化所有 Delta Lake 表目录结构。

```python
from neurostore.storage.writer import create_all_tables
```

**签名：**

```python
def create_all_tables(config: StorageConfig) -> None
```

对已存在的表为幂等操作（no-op）。通常只需在首次使用时调用一次。

---

## delete_session()

删除某个 session 在所有表中的数据。

```python
from neurostore.storage.writer import delete_session
```

**签名：**

```python
def delete_session(config: StorageConfig, session_id: str) -> None
```

遍历 `TABLE_REGISTRY` 中所有包含 `session_id` 字段的表，执行 Delta Lake 事务性删除。`paradigm_schemas` 表不含 `session_id`，自动跳过。

---

## copy_sessions()

将给定 sessions 的所有数据复制到另一个 neurostore 存储目录，以方便下载数据库到本地使用。

```python
from neurostore.storage.writer import copy_sessions
```

**签名：**

```python
def copy_sessions(
    source_config: StorageConfig,
    dest_config: StorageConfig,
    session_ids: list[str],
    overwrite: bool = False,
) -> None
```

**参数：**

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `source_config` | `StorageConfig` | — | 源存储 |
| `dest_config` | `StorageConfig` | — | 目标存储；为空目录时自动建表 |
| `session_ids` | `list[str]` | — | 要复制的 session ID，非空 |
| `overwrite` | `bool` | `False` | 目标已存在同 ID 时是否先删后写 |

**行为：**

- 目标缺少 `sessions` 表时自动调用 `create_all_tables()` 建立完整结构
- 按 `INGESTION_ORDER` 复制所有含 `session_id` 的表，`sessions` 表最后写入
- 同步复制涉及到的 `paradigm_schemas` 行，按 `(paradigm, field_name)` 去重

---

## session_exists()

检查指定 NWB 文件是否已导入。

```python
from neurostore.storage.writer import session_exists
```

**签名：**

```python
def session_exists(config: StorageConfig, source_nwb: str) -> bool
```

通过 `source_nwb` 路径匹配 sessions 表中的记录，使用 predicate pushdown 高效查询。

---

## StorageConfig

存储配置，指向 Delta Lake 数据根目录。

```python
from neurostore.storage.config import StorageConfig
```

**定义：**

```python
@dataclass(frozen=True)
class StorageConfig:
    base_path: str

    def table_path(self, table_name: str) -> str: ...

    @classmethod
    def from_env(cls, env_var: str = "NEUROSTORE_DATA_DIR") -> "StorageConfig": ...

    @classmethod
    def default(cls, base_path: str = "./neurostore_data") -> "StorageConfig": ...
```

**创建方式：**

| 方式 | 场景 |
|------|------|
| `StorageConfig(base_path="/path")` | 直接指定路径 |
| `StorageConfig.from_env()` | 从环境变量 `NEUROSTORE_DATA_DIR` 读取 |
| `StorageConfig.default()` | 使用默认路径 `./neurostore_data` |
