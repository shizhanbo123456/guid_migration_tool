# Unity GUID 迁移工具

将 **团结引擎（Tuanjie）的 41 字节 Base64 GUID** 批量迁移为 **标准 Unity 的 32-hex（128-bit）GUID**。

适用于：项目从团结引擎迁回标准 Unity、统一 GUID 格式、修复混合 GUID、或任何需要对整个 `Assets/` 做 GUID 重映射的场景。

---

## 前置条件

1. **项目已设为 Force Text**
   `Edit > Project Settings > Editor > Asset Serialization > Mode` 设为 `Force Text`。
   只有文本模式下的 `.unity`/`.prefab`/`.asset`/`.mat`/`.meta` 等才是 YAML，可被本工具扫描与替换。
2. **Python 3.6+**（仅用标准库，无需安装依赖）。
3. **先做版本控制提交**（git commit），以便回滚。

---

## 工作原理

Unity 所有原生资源的引用都以 `guid: <value>` 形式存在于文本中：

- `.meta` 文件里的 `guid:` 是该资源**自己的身份（定义点）**。
- 场景/预制体/材质等消费文件里的 `guid:` 是**指向其它资源的引用（引用点）**。

本工具在全局构建一张**双射表** `旧 GUID → 新 GUID`，并保证：

- 同一旧 GUID 在定义点和所有引用点被替换成**同一个**新 GUID（一致性）。
- 新 GUID 为 128-bit 随机 hex，**集合内唯一**，且**不与项目已有的 32-hex GUID 冲突**。
- 长度差异（41 字符 → 32 字符）不影响正确性，因为引用只认 token 字符串。

---

## 快速开始

```bash
# 1) 扫描：生成映射表 + 检测问题，不改动任何文件
python guid_migrate.py scan --root /path/to/Assets --mapping mapping.json --report report.txt

# 2) 审视 report.txt 与 mapping.json，确认无误后——
#    先预览会影响哪些文件（不写入）
python guid_migrate.py replace --root /path/to/Assets --mapping mapping.json --dry-run

# 3) 实际替换
python guid_migrate.py replace --root /path/to/Assets --mapping mapping.json

# 4) 校验：无残留旧 GUID、引用均有定义、无重复新 GUID
python guid_migrate.py verify --root /path/to/Assets --mapping mapping.json
```

替换完成后，**删除 `Library/` 文件夹让 Unity 重新导入**，并在 Editor 中检查是否有 Missing 引用。

---

## 命令详解

### `scan`
| 参数 | 说明 |
|------|------|
| `--root` | `Assets` 目录（必填） |
| `--mapping` | 输出映射表路径，默认 `mapping.json` |
| `--report` | 人类可读报告路径（可选） |
| `--old-pattern` | 覆盖旧 GUID 正则（见下方"校准模式"） |
| `--std-pattern` | 覆盖标准 GUID 正则（默认 `[0-9a-f]{32}`） |
| `--deterministic` | 用 `SHA-256(旧)` 截取 16 字节生成新 GUID，映射可复现（便于审计）；否则随机 |

scan **不会修改任何文件**，只会输出：旧 GUID 总数、有定义/仅引用（孤儿）数量、重复定义数量、新 GUID 唯一性、与现有 32-hex 冲突情况，以及重复/孤儿清单。

### `replace`
| 参数 | 说明 |
|------|------|
| `--root` | `Assets` 目录（必填） |
| `--mapping` | 映射表路径（需先 scan 生成） |
| `--dry-run` | 只预览，不写入 |
| `--verbose` | 打印每个文件替换了几处 |

### `verify`
| 参数 | 说明 |
|------|------|
| `--root` | `Assets` 目录（必填） |
| `--mapping` | 映射表路径（用于 cross-check 孤儿新 GUID） |

---

## ⚠️ 必须校准：OLD_GUID_PATTERN

工具顶部的默认值仅为占位，运行前**必须用真实 `.meta` 采样确认团结引擎 GUID 的真实格式**：

```python
# guid_migrate.py 顶部配置区
OLD_GUID_PATTERN = r"[A-Za-z0-9+/]{41}"   # ← 按真实格式修改
```

核对要点：

- **长度**：是否确实 41 字符？还是含 `=` padding、或带前缀？
- **字符集**：是否仅 Base64（`A-Za-z0-9+/`），还是含其它字符？
- 校验方法：打开一个团结引擎生成的 `.meta`，复制其 `guid:` 值，确认正则能精确匹配、且不会误匹配其它文本。

> 若 scan 报告里的"旧 GUID 总数"与你预期相差很大，几乎一定是这个正则没对准。

---

## 已知风险与处理

| 风险 | 说明 | 处理 |
|------|------|------|
| **重复定义 (DUPLICATE_DEF)** | 多个 `.meta` 共用同一旧 GUID（常见于复制 `.meta`） | scan 会列出；工具不会自动去重，需人工删除多余 `.meta` 或重新导入 |
| **孤儿 (ORPHAN)** | 某 GUID 只有引用点、没有 `.meta` 定义（如你之前误删的 4 个文件夹） | 替换前先从 git/备份**恢复对应 `.meta`**；否则 Unity 重导入会生成新 GUID，引用断裂 |
| **与现有 32-hex 冲突** | 新 GUID 撞上项目已有标准 GUID | 工具已内置排除，生成时跳过冲突值 |
| **误伤非 Unity 文本** | `.cs`/`.json`/`.txt` 里"像 GUID 的字符串" | 工具只在 `guid:` 上下文、且限定 Unity 资产扩展名内替换；仍建议先 `--dry-run` 审查 |
| **Library 缓存** | `Library/` 含二进制缓存，含旧 GUID | 替换后删 `Library/` 重导入，不要扫描该目录（已在排除列表） |

---

## 自测

```bash
# 生成仿真项目（正常引用 + 重复 + 孤儿 + 已存在 32-hex）
python make_test_project.py

# 跑完整流程，验证检测与替换
python guid_migrate.py scan    --root test_project/Assets --mapping mapping.json --report report_scan.txt
python guid_migrate.py replace --root test_project/Assets --mapping mapping.json --dry-run
python guid_migrate.py replace --root test_project/Assets --mapping mapping.json
python guid_migrate.py verify  --root test_project/Assets --mapping mapping.json
```

预期：脏项目能检测出 1 个重复定义 + 1 个孤儿，verify 报告这两处待人工处理；
`clean_project/`（无重复/无孤儿）则 verify **PASSED**，且内置的 32-hex 资源被保留、不冲突。

---

## 文件结构

```
guid_migration_tool/
├── guid_migrate.py      # 工具本体（scan / replace / verify）
├── make_test_project.py # 生成仿真测试项目
├── README.md            # 本文件
├── mapping.json         # scan 生成的映射表（含 def/ref 位置与 flags）
├── report_scan.txt      # 扫描报告
├── test_project/        # 脏测试项目（含重复 + 孤儿）
└── clean_project/       # 干净测试项目（验证绿路径）
```
