# 自动化 Ingestion 指南

`scripts/` 目录提供了三个工具，用于在服务器（ComputeA6000）上自动化运行每日导入任务。

```
scripts/
├── daily_ingest.py        # 主脚本：扫描并导入所有新 NWB 文件
├── auto_ingest_daemon.sh  # 后台守护进程：每天 2:00 AM 自动触发
└── setup_cron.sh          # Cron 安装工具：注册系统级定时任务
```

---

## daily_ingest.py — 主导入脚本

递归扫描 NWB 源目录，找到所有符合命名规范的新文件，按优先顺序导入并输出日志。

### 基本用法

```bash
# 使用默认路径（/AMAX/cuihe_lab/share_rw/NP_database）
python scripts/daily_ingest.py

# 指定源目录
python scripts/daily_ingest.py --source /path/to/nwbs

# 指定数据目录
python scripts/daily_ingest.py --data-dir /path/to/neurostore_data

# 只扫描，不实际导入（dry run）
python scripts/daily_ingest.py --dry-run
```

### 参数说明

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--source` | `/AMAX/cuihe_lab/share_rw/NP_database` | NWB 源文件根目录 |
| `--data-dir` | `/AMAX/cuihe_lab/share_rw/neurostore/data` | Delta Lake 数据目录 |
| `--log-dir` | `/AMAX/cuihe_lab/share_rw/neurostore/logs` | 日志输出目录 |
| `--dry-run` | `False` | 仅扫描并打印，不写入任何数据 |

### NWB 文件扫描规则

脚本递归查找所有 `formatted_data/` 子目录，按以下优先级匹配文件：

**Spike + Units 文件（带 sorter 过滤）：**

| 文件名 | sorter_filter |
|--------|--------------|
| `standard_data_bmi.nwb` | `kilosort2.5` |
| `standard_data_manual.nwb` | `kilosort2.5` |
| `standard_data_no_sort_bmi.nwb` | `consensus` |
| `standard_data_no_sort_manual.nwb` | `consensus` |
| `standard_data_np.nwb` | `kilosort4` |
| `standard_data.nwb` | `kilosort4` |

**仅行为数据文件（无 sorter 过滤）：**

- `standard_data_bhv_bmi.nwb`
- `standard_data_bhv_manual.nwb`
- `continuous_behavior_manual.nwb`

已导入的文件会被自动跳过（幂等）。

### 日志和报告

每次运行生成两类输出到 `--log-dir`：

- **日志文件**：`ingest_YYYYMMDD.log` — 每行记录一个文件的处理结果
- **JSON 报告**：`report_YYYYMMDD_HHMMSS.json` — 本次运行的汇总统计

```json
{
  "timestamp": "2026-03-21T02:15:32+00:00",
  "total": 120,
  "ingested": 3,
  "skipped": 117,
  "failed": 0,
  "errors": []
}
```

### 退出码

| 退出码 | 含义 |
|--------|------|
| `0` | 全部成功（或跳过） |
| `1` | 至少有一个文件导入失败 |

---

## auto_ingest_daemon.sh — 后台守护进程

在后台持续运行，每天 2:00 AM 触发一次 `daily_ingest.py`。适合不需要系统级 cron 权限的情况。

### 用法

```bash
# 启动守护进程（后台运行）
bash scripts/auto_ingest_daemon.sh start

# 查看状态 / 日志
cat logs/daemon.log

# 停止守护进程
bash scripts/auto_ingest_daemon.sh stop
```

### 工作原理

- 每 30 分钟检查一次当前小时数
- 若当前小时 = `RUN_HOUR`（默认 2），执行 `daily_ingest.py`
- 执行后 sleep 23 小时，避免同一小时内重复触发
- PID 写入 `logs/auto_ingest.pid`，用于 `stop` 命令

### 配置项

直接编辑脚本顶部的变量：

```bash
CONDA_ENV="neurostore_env"                         # Conda 环境名
CONDA_BASE="/AMAX/cuihe_lab/share_rw/anaconda3"   # Conda 安装路径
RUN_HOUR=2                                          # 触发时间（24 小时制）
```

### 进程管理

```bash
# 确认进程是否在运行
cat logs/auto_ingest.pid
ps aux | grep auto_ingest_daemon

# 查看最近日志
tail -f logs/daemon.log
```

---

## setup_cron.sh — Cron 定时任务

将 `daily_ingest.py` 注册为系统 cron 任务（每天 2:00 AM 运行）。适合有 crontab 权限的用户。

### 用法

```bash
# 安装 cron 任务
bash scripts/setup_cron.sh

# 查看当前 cron 条目
bash scripts/setup_cron.sh status

# 移除 cron 任务
bash scripts/setup_cron.sh remove
```

### 安装的 cron 条目

```
0 2 * * * bash -c 'source /AMAX/.../activate neurostore_env && python .../daily_ingest.py >> .../cron.log 2>&1'
```

### 验证安装

```bash
bash scripts/setup_cron.sh status
# 输出类似：
# Current neurostore cron entries:
# 0 2 * * * bash -c '...' # neurostore-daily-ingest
```

---

## 选择哪种方式

| 方式 | 适合场景 |
|------|---------|
| `daily_ingest.py` 直接运行 | 单次手动执行，测试，CI |
| `auto_ingest_daemon.sh` | 无 root 权限，长期后台运行 |
| `setup_cron.sh` | 有 crontab 权限，系统级调度 |

> 两种自动化方式（daemon 和 cron）不应同时启用，否则可能同一时刻并发写入。

---

## 日常运维

### 检查上次运行是否成功

```bash
# 查看最新报告
ls -lt logs/report_*.json | head -1 | xargs cat

# 查看今日日志
cat logs/ingest_$(date +%Y%m%d).log | grep -E "FAILED|OK|SKIPPED" | tail -20
```

### 手动补跑某个目录

```bash
python scripts/daily_ingest.py --source /AMAX/.../NP_database/Max/Brain_control
```

### dry run 预览

在修改配置后，用 dry run 确认脚本能正确识别文件：

```bash
python scripts/daily_ingest.py --dry-run 2>&1 | grep "Would ingest"
```
