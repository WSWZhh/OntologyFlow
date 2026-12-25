# OntologyFlow Studio

**把企业本体从概念图，变成可实例化、可治理、可编排、可运行、可导出的工程对象。**

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Tests](https://img.shields.io/badge/tests-188%20passed-2ea44f)
![BFO 2020](https://img.shields.io/badge/BFO-2020-6f42c1)
![PyEcore](https://img.shields.io/badge/PyEcore-0.15.2-3b82f6)
![pydantic-graph](https://img.shields.io/badge/pydantic--graph-2.83-e92063)
![Pydantic AI](https://img.shields.io/badge/Pydantic%20AI-2.83-e92063)
![Tkinter](https://img.shields.io/badge/GUI-Tkinter%20%2F%20SQLite-f59e0b)

OntologyFlow Studio 是一个纯 Python 的桌面可视化建模与执行工作台，位于仓库 `OntologyFlow/` 目录（Python 包名 `ontologyflow`）。它把一条完整的工程闭环装进同一个原生 Tkinter 窗口：

> **BFO 2020 形式化本体 → 企业自定义类与属性 → PyEcore 动态元模型校验实例 → 单链业务流程 → 整洁架构 7×7 权限治理 → Pydantic AI 智能体工具循环 → SQLite 规范化持久化 → 一键导出可运行的 Python 包。**

不需要数据库服务、前端构建或任何 API Key 即可启动；默认离线模式通过 Pydantic AI `FunctionModel` 走**真实的工具调用协议**，需要真实大模型时在界面右上角「AI 设置」中切换即可。本目录是独立项目，不修改仓库中的 F#/.NET 项目 `OntologyStudio/` 或其他已有工程。

## 为什么值得看

| 精髓 | 你会看到什么 |
| --- | --- |
| **有形式化根基的建模** | 内置 BFO 2020 官方 36 个核心类作为顶层本体；新建类直接继承 BFO 类或自定义父类，属性沿继承链汇总；BFO 内置类只读、不可篡改、不可实例化 |
| **模型不是画着看的** | 每个类被 PyEcore 实时编译为真实的 `EPackage / EClass / EAttribute`；实例保存前必须由动态 `EObject` 完成类型转换与校验 |
| **治理写进架构，而不是写在文档里** | 六类整洁架构工具 + 7×7 调用权限矩阵；统一的 `ToolRuntime.execute` 是流程与 Pydantic AI 工具循环的唯一执行入口，规则只有一份 |
| **画出来的流程可以真跑** | 画布拖拽生成单链流程（拒绝分叉、汇合、环），运行时由 pydantic-graph 动态建图；逐节点记录状态、耗时、错误与输出，并合并上下文 |
| **智能体是架构中的一等公民** | 每个智能体类自动获得权限范围内的真实 Pydantic AI 工具；决策智能体通过老板视图对话并可调用全部 10 个工具（含嵌套调用执行型智能体） |
| **建模结果可以带走** | 一键导出 6 个文件，`python main.py` 独立运行；导出类保留 BFO 继承、实例即模块级对象、流程仍由 pydantic-graph 执行 |
| **持久化是可查询的规范数据** | SQLite 里不是一坨 JSON：每个类、属性、实例、实例值、流程节点与连线各自成行，同时保留完整快照备份、旧库自动迁移与外部修改自动重同步 |

## 界面实拍

> 以下 8 张截图均由 `OntologyFlowApp` 真实运行时截取（1520×880，演示工作区与默认示例一致），不是设计稿。截图中的实例、追踪表、控制台输出与导出文件都来自实际执行结果。截图位于 `docs/screenshots/`。

### ① 本体类 · 在 BFO 2020 上生长企业本体

![本体类：BFO 2020 层级、自绘本体图谱与 Order 类检查器](docs/screenshots/01-ontology.png)

图里选中的是领域模型 `Order`：左侧是 36 个 BFO 2020 内置类 + 9 个企业类组成的层级树，中间是按 BFO 分支着色的自绘本体图谱（可滚轮缩放、拖动平移、拖节点布局），右侧检查器显示它已被实时编译为 PyEcore `EClass: Order`（`eSuperTypes: Object`，9 个 `EAttribute`），并给出 BFO 祖先链 `entity → continuant → independent continuant → material entity → object`。顶部的「＋ 新建根类 / ＋ 新建子类 / 自动布局 / 恢复示例 / 仅保留 BFO」覆盖了完整的建模操作；BFO 内置类只读。

### ② 实例 · 表单由动态元模型生成，PyEcore 校验后才落库

![实例：Order 的 order_001 表单与 PyEcore EObject 预览](docs/screenshots/02-instances.png)

选中 `Order` 的 `order_001`（华星科技 / VIP / ORD-2026-001）：表单字段来自类的全部 `EAttribute`（含继承），下方实时展示「PyEcore 动态元模型与 EObject 预览」——`EClass 继承链`、`45 个 EClass · 27 个自身 EAttribute`，以及 `EObject` 的每个字段与 Python 类型。点击「保存修改」或「创建实例」前都会先实例化为 PyEcore `EObject` 完成校验；非法输入会中文报错且不污染已有数据。

### ③ 业务流程 · 画出来的链，由 pydantic-graph 真正执行

![业务流程：五节点订单审批流程的画布、pydantic-graph 追踪与上下文输出](docs/screenshots/03-flows.png)

`OrderRepository.get → PricingService.run → RiskAgent.decide → EmployeeQuoteView.process → BossDashboard.present` 五个节点串成业务闭环。点击「▶ 运行流程」后，后台线程用 pydantic-graph 的 `GraphBuilder` 动态注册异步步骤并执行；追踪表逐行记录节点、操作、状态与耗时，输出区展示合并后的完整上下文。示例订单算出 `680 × 12 = 8160`，VIP 15% 折扣后 `total = 6936.0`，风控结论 `approved`。

### ④ 治理与权限（一）· 六类工具各司其职

![治理与权限：六类整洁架构工具卡片](docs/screenshots/04-governance-kinds.png)

领域模型、仓储、服务、老板视图、员工视图、智能体（执行型 / 决策型）六张卡片直接读取 `core/permissions.py` 的单一规则源：定位、支持操作、可调用/禁止调用范围与当前工作区中的代表类。老板视图只能调用决策智能体；员工视图像服务一样处理信息但不发起工具调用；仓储是纯存储边界；决策智能体可调用全部工具。

### ⑤ 治理与权限（二）· 7×7 调用矩阵，点击逐格解释

![治理与权限：7×7 工具调用权限矩阵与选中格中文解释](docs/screenshots/05-governance-matrix.png)

行 = 调用方，列 = 被调用方。当前选中「老板视图 → 仓储」这一格被拒绝，下方立即解释：「老板视图不直接调用仓储；它只通过决策智能体完成业务决策」。这份矩阵不是展示用的：`ToolRuntime.execute(...)` 的执行前校验、Pydantic AI 工具暴露、嵌套智能体调用和 GUI 都读取同一份规则，不存在界面与运行时各写一套的问题。

### ⑥ 智能体 · Pydantic AI 工具调用循环 + 权限内工具集

![智能体：DecisionAgent 的权限与工具清单、运行结果与工具调用追踪](docs/screenshots/06-agents.png)

选中决策智能体 `DecisionAgent`：权限键 `agent:decision_maker`，可调用全部类型、无禁止类型，实时发现 10 个 Pydantic AI 工具（`order_repository_get`、`pricing_service_run`、`risk_agent_decide`、`boss_dashboard_present` 等）。运行 `order_001` 后，Agent 在真实工具调用循环中调用 6 个工具，输出 `AgentDecision(decision="approved", confidence=0.88, …)` 与中文审批依据（订单金额 ¥6,936.00 未超过信用额度 ¥50,000.00，自动批准）。右上角徽标显示当前使用离线 `FunctionModel`，可一键切换到真实 LLM。

### ⑦ Python 代码 · 导出即可独立运行的工程包

![Python 代码：导出文件列表、models.py 预览与 main.py 真实运行输出](docs/screenshots/07-code.png)

导出 6 个文件：`models.py`（1022 行，含 BFO 与自定义类的 `@dataclass` 层级）、`business_logic.py`（逐字复制的纯标准库业务逻辑）、`flows.py`（生成的 pydantic-graph 流程）、`main.py`、`README.md`、`__init__.py`。左侧选文件、上方预览源码（可以看到 `class Order(Object):` 直接继承 BFO `Object`），下方控制台是点击「▶ 运行 main.py」后的真实输出：退出码 0、耗时 1.51 秒，并打印完整决策简报。导出包不依赖 Tkinter 或 SQLite，只需 `pydantic` 与 `pydantic-graph`。

### ⑧ 接入真实大模型 · AI 设置

![AI 设置：提供商预设、模型名称、Base URL、API Key 与测试连接](docs/screenshots/08-ai-settings.png)

「AI 设置」内置 DeepSeek、OpenAI、通义千问、Moonshot/Kimi、智谱 GLM、SiliconFlow、OpenRouter、Anthropic Claude、Google Gemini、Ollama、LM Studio 与任意 OpenAI 兼容接口预设。可修改模型名与 Base URL，点击「测试连接」经 Pydantic AI 发起一次最小真实请求；「保存并启用」只把模型标识与 Base URL 写入 SQLite，**API Key 只保留在进程内存**（截图中为演示占位符，不落库、不进日志、不进导出代码）。真实模型与离线模式共享同一套权限过滤、工具实现与 `AgentDecision` 结构。

---

## 目录

1. [为什么值得看](#为什么值得看)
2. [界面实拍](#界面实拍)
3. [快速开始](#快速开始)
4. [命令行入口](#命令行入口)
5. [图形界面总览](#图形界面总览)
6. [示例工作区](#示例工作区)
7. [整体架构设计](#整体架构设计)
8. [核心设计与实现](#核心设计与实现)
   - [BFO 2020 的导入、可视化与只读约束](#bfo-2020-的导入可视化与只读约束)
   - [二维分类：BFO 父类与架构类型](#二维分类bfo-父类与架构类型)
   - [整洁架构类型与工具治理](#整洁架构类型与工具治理)
   - [PyEcore 动态元模型](#pyecore-动态元模型)
   - [可替换仓储与 SQLite 持久化](#可替换仓储与-sqlite-持久化)
   - [pydantic-graph 流程引擎](#pydantic-graph-流程引擎)
   - [Pydantic AI 智能体运行时](#pydantic-ai-智能体运行时)
   - [Python 代码生成与导出](#python-代码生成与导出)
9. [项目结构](#项目结构)
10. [测试](#测试)
11. [扩展指南](#扩展指南)
12. [已知限制与设计取舍](#已知限制与设计取舍)
13. [BFO 2020 来源与许可](#bfo-2020-来源与许可)
14. [许可与归属](#许可与归属)

---

## 快速开始

### 环境要求

- Python **3.11 及以上**（当前开发与验证环境：Python 3.12.10）
- Tkinter（Python 官方 Windows 安装包自带；Linux 需安装系统的 `python3-tk`）
- 依赖版本固定于 `requirements.txt`：

| 依赖 | 版本 | 用途 |
| --- | --- | --- |
| `pyecore` | `0.15.2` | 动态 Ecore 元模型与 `EObject` 实例化 |
| `pydantic` | `2.12.5` | 结构化结果 `AgentDecision` 等 |
| `pydantic-graph` | `2.83.0` | 流程图的动态图编译与执行 |
| `pydantic-ai` | `2.83.0` | 智能体与工具调用循环 |

测试额外依赖 `pytest==9.0.2`（见 `requirements-dev.txt`）。

### 安装与启动

在 `OntologyFlow/` 目录下执行：

```powershell
# 1. 创建并激活虚拟环境（可选，推荐）
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. 安装依赖
pip install -r requirements.txt
# 或安装含测试依赖：
pip install -r requirements-dev.txt

# 3. 启动桌面工作台
python -m ontologyflow
```

首次启动时如果数据库为空，会自动载入完整示例工作区（36 个 BFO 类 + 9 个企业自定义类 + 3 个实例 + 2 条流程）。默认数据位置：

| 内容 | 默认路径 |
| --- | --- |
| SQLite 数据库 | `OntologyFlow/workspace/ontologyflow.db` |
| 导出目录 | `OntologyFlow/workspace/exports/generated/` |

`workspace/` 与 `*.db*` 已写入 `.gitignore`，不会进入版本库。

也可以安装为本地命令（`pyproject.toml` 已声明 `ontologyflow = "ontologyflow.__main__:main"`）：

```powershell
pip install -e .
ontologyflow
```

> 在 Windows 上，`ontologyflow/__main__.py` 会在 GUI 启动前启用 DPI 感知，避免 125% / 150% 缩放下界面模糊。

---

## 命令行入口

CLI 与 GUI 共用同一个 `StudioWorkspace`、流程引擎和智能体运行时；无界面参数适合脚本化导出、CI 检查与演示。

```text
python -m ontologyflow [-h] [--version] [--db DB] [--export-dir EXPORT_DIR]
                       [--backend {sqlite,memory}] [--reset {none,sample,bfo}]
                       [--model MODEL] [--api-key API_KEY] [--base-url BASE_URL]
                       [--export-only] [--run-flow FLOW_ID_OR_NAME]
                       [--check-ai] [--db-stats]
```

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--db DB` | `workspace/ontologyflow.db` | SQLite 数据库路径，仅 `--backend sqlite` 生效 |
| `--export-dir DIR` | `workspace/exports/generated` | 导出 Python 包的目录 |
| `--backend {sqlite,memory}` | `sqlite` | 仓储后端：SQLite 持久化或进程内内存工作区 |
| `--reset {none,sample,bfo}` | `none` | 启动时重置工作区：不重置 / 恢复完整示例 / 仅保留 36 个 BFO 内置类 |
| `--model MODEL` | `offline` | 真实 LLM 标识「提供商:模型名」，如 `deepseek:deepseek-chat`、`openai:gpt-4o-mini`、`ollama:qwen2.5:7b`；`offline` 为离线模式 |
| `--api-key KEY` | 读取环境变量 | 本次进程使用的 API Key，不写入数据库（推荐改用 `ONTOLOGYFLOW_API_KEY` 或提供商环境变量） |
| `--base-url URL` | 提供商默认值 | OpenAI 兼容接口/自定义网关/本地服务的 Base URL |
| `--export-only` | 关闭 | 不启动界面，生成并导出 Python 包后退出 |
| `--run-flow FLOW_ID_OR_NAME` | 无 | 不启动界面，按流程 ID 或显示名称运行并打印追踪与输出 JSON |
| `--check-ai` | 关闭 | 不启动界面，检查当前/指定 AI 配置并发起一次最小真实请求（离线模式不联网） |
| `--db-stats` | 关闭 | 不启动界面，输出 SQLite 规范化实体表行数并核对与工作区数据一致 |
| `--version` | — | 显示版本号 |

### 常用示例

```powershell
# 启动 GUI（使用默认 SQLite）
python -m ontologyflow

# 使用全新的临时数据库并载入示例
python -m ontologyflow --db .\tmp_demo.db --reset sample

# 无界面导出（输出 6 个文件）
python -m ontologyflow --export-only --export-dir .\out

# 在内存工作区仅保留 BFO 类后导出
python -m ontologyflow --backend memory --reset bfo --export-only --export-dir .\out_bfo

# 无界面运行示例流程（可以用流程 ID 或显示名称）
python -m ontologyflow --backend memory --reset sample --run-flow flow_order_approval
python -m ontologyflow --backend memory --reset sample --run-flow "订单定价与审批流程"

# 导出并同时运行流程；两者都成功时退出码为 0
python -m ontologyflow --backend memory --reset sample --export-only --export-dir .\out --run-flow flow_decision_agent

# 检查数据库规范化持久化：每个概念/属性/实例/实例值/流程节点与连线都有独立行
python -m ontologyflow --db-stats

# 测试真实 AI 连接（Key 通过环境变量提供，不落库）
$env:ONTOLOGYFLOW_API_KEY = "sk-..."
python -m ontologyflow --model deepseek:deepseek-chat --check-ai

# 使用真实 LLM 运行含智能体的流程
python -m ontologyflow --model deepseek:deepseek-chat --run-flow flow_order_approval
```

`--run-flow` 输出示例（节选）：

```text
流程：订单定价与审批流程（flow_order_approval）
  1. 读取订单 [OrderRepository.get] ✓ 0.42 ms
  2. 定价计算 [PricingService.run] ✓ 0.11 ms
  3. 风控决策 [RiskAgent.decide] ✓ 4.87 ms
  4. 生成报价单 [EmployeeQuoteView.process] ✓ 0.05 ms
  5. 老板看板呈现 [BossDashboard.present] ✓ 0.04 ms
✓ 执行成功（5.71 ms）
-- 输出 JSON --
{ ... "subtotal": 8160.0, "discount": 1224.0, "total": 6936.0, "decision": "approved" ... }
```

找不到流程或流程执行失败时返回非零退出码（未知流程为 `2`，失败为 `1`）。

---

## 图形界面总览

> 上方「[界面实拍](#界面实拍)」已给出六个标签页与 AI 设置对话框的真实截图；本节补充每个页面的完整交互细节。

主窗口采用原生 Tkinter + `ttk`（`clam` 主题）深色界面，大小约 1460×900，最小 1180×760。顶部显示类/实例/流程计数与当前仓储后端；底部状态栏显示最近操作结果、存储位置、导出目录与版本号。

六个标签页可用 `Ctrl+1` … `Ctrl+6` 快速切换：

| 快捷键 | 标签页 | 主要职责 |
| --- | --- | --- |
| `Ctrl+1` | 本体类 | 浏览 BFO 2020 层级、创建/编辑企业类、管理属性与图谱布局 |
| `Ctrl+2` | 实例 | 根据动态 `EAttribute` 自动生成表单，创建/修改/删除 PyEcore 实例 |
| `Ctrl+3` | 业务流程 | 拖拽绘制单链流程图、配置节点/连线、运行 pydantic-graph 并查看追踪 |
| `Ctrl+4` | 治理与权限 | 查看六类架构工具说明与 7×7 工具调用矩阵、逐格解释 |
| `Ctrl+5` | 智能体 | 查看智能体的可用工具、编辑任务与上下文、运行 Pydantic AI Agent |
| `Ctrl+6` | Python 代码 | 预览/导出生成的 Python 包，并直接运行生成的 `main.py` |

各标签页通过 `app.notify_change(source)` 在数据变更后互相刷新；切换标签页时会调用 `on_show()` 刷新延迟数据。耗时运行（流程、智能体、导出与 `main.py` 执行）在后台线程中执行，通过 `queue.Queue` + `after(...)` 轮询回主线程更新界面，不阻塞 Tk 事件循环。

### 1. 本体类

- 左侧「类层级」树展示 `BFO 2020 · 自定义类` 两级结构，支持搜索/清除过滤，双击节点在画布中聚焦。
- 中间「本体图谱」是基于 Tk Canvas 自绘的层级图：可滚轮缩放、拖空白平移、拖动节点调整位置；自定义类节点按 BFO 分支和架构类型着色。
- 右侧「类检查器」显示定义、示例、BFO 祖先链、自身属性、继承属性（只读）与对应的 PyEcore 类名。
- 顶部操作：
  - `＋ 新建根类`：创建一个新的企业根类（默认 `NewClass`，架构类型默认领域模型）；
  - `＋ 新建子类`：以当前选中类为父类创建子类；BFO 内置类检查器中也提供「以该 BFO 类为父类新建子类」；
  - `自动布局`：使用分层树布局重新排布全部本体节点；
  - `恢复示例` / `仅保留 BFO`：重置工作区（带确认）。
- 自定义类可编辑：类名、命名空间、架构类型、智能体角色（仅智能体类型可选执行型/决策型）、父类、定义、示例，以及自身属性（名称、类型 `str/int/float/bool`、默认值）。BFO 2020 内置类只读，不能改名、改属性、删除或实例化。
- 支持删除自定义类：子类会提升到被删类的父类，相关实例被删除，引用该类的流程节点及连线被移除。

### 2. 实例

- 左侧仅列出**可实例化的自定义类**（BFO 内置顶层类不可实例化）。
- 中间列出当前类的实例；右侧根据类的全部属性（包含继承属性）自动生成表单。
- `创建实例` / `保存修改` 前都会先通过 PyEcore 动态元模型实例化 `EObject` 完成类型转换与校验，失败时给出中文错误并保持原数据不变。
- 右侧「PyEcore 动态元模型与 EObject 预览」实时展示当前动态类、属性、继承链与实例对象内容，表单字段变化后可刷新/自动更新预览。
- 示例：为 `Customer` 填写 `name=界面客户`、`level=VIP`、`credit_limit=10000`，实例 ID 自动按类名生成如 `customer_01`、`customer_02`。

### 3. 业务流程

- 顶部可新建流程、删除流程，或点「追加默认链路」一键把示例工具按标准顺序（仓储 → 领域 → 服务 → 员工视图 → 智能体 → 老板视图）追加为连续节点并连线。
- 左侧「工具面板」仅列出非 BFO 自定义类；双击工具或点击「＋ 添加到流程」将当前流程节点（按所选类的默认操作）加入画布。
- 中间是自绘流程图：
  - 拖动节点右侧圆点到另一个节点即可创建有向连线；
  - 拖动节点调整位置，空白处拖动平移，滚轮缩放；
  - 双击空白处按当前选中工具添加节点；
  - 选中节点或连线后按 `Delete` 删除；
  - 画布拒绝自环、重复边、分叉、汇合与环，只允许单链。
- 右侧检查器在选中节点/连线/流程时切换：
  - 流程设置：流程名称、描述、示例输入 JSON；
  - 节点配置：标签、引用类、操作、描述、节点参数 JSON、坐标；
  - 连线配置：方向与标签。
- 底部或右侧「运行与追踪」：
  - 「输入 JSON」留空时使用流程的示例输入，节点参数会在该步骤覆盖同名上下文键；
  - `▶ 运行流程` 通过 pydantic-graph 异步执行，实时显示步骤进度、每步耗时/状态/错误、最终合并上下文 JSON；
  - 输出区域可查看完整运行结果，失败步骤会在追踪表中标红并给出失败原因。

### 4. 治理与权限

- 展示整洁架构的七种调用方/被调用方：领域模型、仓储、服务、老板视图、员工视图、执行智能体、决策智能体。
- 7×7 矩阵的每一格都可点击，右侧/下方显示该格「允许/禁止」的中文规则解释与规则来源说明。
- 卡片区解释六种架构类型（以及 BFO 内置类）的定位、操作与调用规则。
- 同时展示当前工作区的仓储实现信息、存储路径/大小，以及流程编排的治理说明。

### 5. 智能体

- 左侧列出当前工作区中的智能体类（`RiskAgent`、`DecisionAgent` 等），选中后显示：
  - 该智能体的权限键（`agent:worker` / `agent:decision_maker`）与可调用类型范围；
  - 由 `AgentRuntime.build_descriptors()` 实时计算出的 Pydantic AI 工具清单（`<类名 snake>_<operation>`，例如 `order_repository_get`、`pricing_service_run`、`boss_dashboard_present`）；
  - 当前模型模式徽标（默认离线 `FunctionModel`；通过右上角「AI 设置」或 `ONTOLOGYFLOW_MODEL` 切换真实 LLM）。
- 右上角「AI 设置」对话框：
  - 支持 OpenAI、DeepSeek、通义千问（DashScope）、Moonshot/Kimi、智谱 GLM、SiliconFlow、OpenRouter、Anthropic Claude、Google Gemini、Ollama（本地）、LM Studio（本地）以及任意 OpenAI 兼容接口；
  - 可填写模型名称、Base URL 与 API Key，点击「测试连接」通过 Pydantic AI 发起一次真实最小请求；
  - 「保存并启用」把模型标识/Base URL 保存到数据库 `repository_meta` 的 `app_settings`（不含 API Key），并立刻切换当前运行时；
  - API Key 只保存在当前进程内存；留空时自动读取 `ONTOLOGYFLOW_API_KEY` 或对应提供商环境变量（例如 `DEEPSEEK_API_KEY`、`OPENAI_API_KEY`、`DASHSCOPE_API_KEY`）。
- 运行区：
  - 可编辑任务描述与上下文 JSON；
  - 「从实例载入上下文」选择实例后把其字段合并进上下文 JSON；
  - 「恢复默认任务与上下文」重置为示例内容；
  - `▶ 运行智能体` 在后台执行真实的 Pydantic AI `Agent.run()` 与工具调用循环，展示：
    - 最终 `AgentDecision`（`decision`、`reason`、`confidence`）；
    - 工具调用追踪（调用名、目标类、操作、耗时、结果预览）；
    - 原始 JSON 结果（包含 `called_tools`、`allowed_tools`、`allowed_kinds`、`agent_mode` 等）。
- 非法 JSON 会在启动前拦截并弹出错误提示。

### 6. Python 代码

- 左侧列出即将生成的 6 个文件，选择后在中间预览源码（带行号/滚动），顶部可修改导出目录。
- `重新生成预览`：基于当前工作区快照在内存中重新生成（不写磁盘）。
- `导出 Python 包`：写入导出目录并反馈导出日志。
- `▶ 运行 main.py`：用当前 Python 解释器在导出目录下执行生成的 `main.py`，把标准输出/错误显示在下方控制台，并报告退出码。
- 支持复制导出路径与打开导出目录。

---

## 示例工作区

`ontologyflow/core/sample.py` 在空数据库上构建以下示例，方便直接体验完整闭环。

### 类（45 个）

- **BFO 2020 内置类：36 个**（只读，`BFO:0000001` 至 `BFO:0000203` 的 36 个核心类，含 35 条继承边）。
- **企业自定义类：9 个**：

| 类 | BFO 父类 | 架构类型 | 说明 |
| --- | --- | --- | --- |
| `Customer` | `BFO:0000030` object | 领域模型 | 客户主数据（名称、等级、信用额度） |
| `Product` | `BFO:0000030` object | 领域模型 | 产品主数据（名称、单价、库存） |
| `Order` | `BFO:0000030` object | 领域模型 | 销售订单（客户、产品、单价、数量、信用额度、总额等） |
| `OrderRepository` | `BFO:0000031` generically dependent continuant | 仓储 | 按实例 ID 读取或列出实例，`get/list/save` |
| `PricingService` | `BFO:0000015` process | 服务 | 固定定价算法（VIP 15% / 批量 5% 折扣） |
| `RiskAgent` | `BFO:0000034` function | 智能体 · 执行型 | 通过 Pydantic AI 评估订单风险 |
| `DecisionAgent` | `BFO:0000034` function | 智能体 · 决策型 | 通过老板视图对话，可调用全部工具 |
| `EmployeeQuoteView` | `BFO:0000031` generically dependent continuant | 员工视图 | 像服务一样整理字段并生成报价单文本 |
| `BossDashboard` | `BFO:0000031` generically dependent continuant | 老板视图 | 生成管理者决策简报，并作为决策智能体的对话通道 |

### 实例（3 个）

| 实例 ID | 类 | 关键字段 |
| --- | --- | --- |
| `customer_01` | `Customer` | 华星科技 / VIP / 信用额度 50,000 |
| `product_01` | `Product` | 工业传感器 / 680 元 / 库存 120 |
| `order_001` | `Order` | ORD-2026-001 / 华星科技 / VIP / 工业传感器 × 12 / 单价 680 / 信用额度 50,000 |

### 流程（2 条）

| 流程 ID | 名称 | 节点顺序 | 示例输入 |
| --- | --- | --- | --- |
| `flow_order_approval` | 订单定价与审批流程 | `OrderRepository.get` → `PricingService.run` → `RiskAgent.decide` → `EmployeeQuoteView.process` → `BossDashboard.present` | `{"instance_id": "order_001"}` |
| `flow_decision_agent` | 老板视图 · 决策智能体全工具流程 | `OrderRepository.get` → `PricingService.run` → `DecisionAgent.decide` → `BossDashboard.present` | `{"instance_id": "order_001"}` |

### 示例计算与结果

定价服务的固定规则：

- `subtotal = unit_price(or price) × quantity`；
- VIP 客户（等级包含 `VIP` / `高级` / `贵宾` / `VVIP`）享受 **15%** 折扣；否则数量 `≥ 10` 享受 **5%** 折扣；否则无折扣；
- `discount = subtotal × 折扣率`，`total = subtotal − discount`。

订单 `order_001`：`680 × 12 = 8,160.00`，VIP 15% 折扣 `1,224.00`，应付 **`6,936.00`**，未超过信用额度 `50,000.00`，离线风控规则给出 `approved`（已批准）。

离线决策规则（`core/business_logic.py: offline_decision`，被桌面端离线 `FunctionModel` 与导出流程共用）：

| 条件 | 结论 |
| --- | --- |
| 上下文中没有可解析的 `total` | `acknowledged`（已确认） |
| `total <= 0` | `rejected`（已拒绝） |
| `total > credit_limit` 且 `total <= credit_limit × 1.5` | `manual_review`（待人工复核） |
| `total > credit_limit × 1.5` | `rejected`（已拒绝） |
| 在额度内且客户为 VIP | `approved`（已批准） |
| 非 VIP 且 `total <= 5000` | `approved`（已批准） |
| 非 VIP 且 `total > 5000` | `manual_review`（待人工复核） |

两条示例流程均可在 GUI、CLI 或导出包中直接运行成功。`DecisionAgent` 的离线工具计划会跨类型调用 6 个工具（仓储读取、服务定价、员工视图、领域描述、执行型智能体、老板视图呈现），以演示「决策智能体可调用全部工具」。

---

## 整体架构设计

项目遵循「表现层 → 应用服务层 → 核心领域层 → 仓储端口 → 适配器」的依赖方向。GUI 不直接操作 SQLite 或文件，所有变更经过 `StudioWorkspace`；流程与智能体共享同一个 `ToolRuntime` 执行入口。

```mermaid
flowchart TB
    subgraph GUI["表现层 · 原生 Tkinter（gui/）"]
        APP["OntologyFlowApp<br/>六标签页 / 状态栏 / 事件广播"]
        TABS["tabs/*<br/>本体 / 实例 / 流程 / 治理 / 智能体 / 代码"]
        CANVAS["flowchart.py<br/>自绘本体图与流程图画布"]
        THEME["theme.py / widgets.py"]
    end

    subgraph SERVICES["应用服务层"]
        WS["StudioWorkspace<br/>快照校验、变更、持久化、导出"]
        FR["FlowRunner<br/>pydantic-graph 动态编排"]
        TR["ToolRuntime<br/>统一工具执行入口 + 权限校验"]
        AR["AgentRuntime<br/>Pydantic AI Agent 构建与运行"]
    end

    subgraph CORE["核心领域层（core/）"]
        MODEL["model.py<br/>ClassSpec / InstanceSpec / FlowSpec"]
        ONTO["ontology.py / naming.py<br/>继承、属性、命名、类型转换"]
        PERM["permissions.py<br/>架构类型与调用矩阵"]
        META["metacore.py<br/>PyEcore 动态 EPackage / EClass"]
        LOGIC["business_logic.py<br/>纯标准库工具逻辑与离线决策"]
        CODEGEN["codegen.py<br/>Python 代码生成"]
        VALID["validation.py<br/>全快照校验"]
    end

    subgraph PORT["仓储端口（repository/）"]
        REPO["StudioRepository（抽象端口）"]
    end

    SQLITE[("SqliteRepository<br/>workspace/ontologyflow.db")]
    MEM["MemoryRepository<br/>进程内临时工作区"]

    APP --> TABS
    TABS --> CANVAS
    TABS --> THEME
    TABS --> WS
    TABS --> FR
    TABS --> TR
    TABS --> AR
    APP --> WS
    WS --> MODEL
    WS --> ONTO
    WS --> META
    WS --> VALID
    WS --> CODEGEN
    WS --> REPO
    FR --> TR
    TR --> LOGIC
    TR --> PERM
    TR --> AR
    AR --> PERM
    AR --> LOGIC
    CODEGEN --> LOGIC
    REPO --> SQLITE
    REPO --> MEM
```

### 分层职责

| 层 | 模块 | 职责 |
| --- | --- | --- |
| 入口 | `__main__.py`、`project.py` | 参数解析、DPI 设置、CLI/GUI 启动、默认路径 |
| 表现层 | `gui/app.py`、`gui/tabs/*`、`gui/flowchart.py`、`gui/theme.py`、`gui/widgets.py` | 六标签页、交互事件、画布绘制、后台任务队列与主线程刷新 |
| 应用服务 | `services/workspace.py` | 唯一的工作区变更入口：类/属性/实例/流程 CRUD、校验、自动持久化、PyEcore 运行时重建、导出 |
| 流程运行时 | `flow/runner.py`、`flow/tools.py`、`flow/chain.py`、`flow/definitions.py`、`flow/templates.py` | 单链校验与排序、GraphBuilder 动态建图、工具调度、追踪、进度事件 |
| 智能体运行时 | `agents/runtime.py` | 根据智能体类动态构建 Pydantic AI Agent、工具描述符、权限过滤、离线/真实模型运行 |
| 核心领域 | `core/model.py`、`core/ontology.py`、`core/naming.py`、`core/permissions.py`、`core/validation.py`、`core/layout.py` | 纯数据模型、继承/属性、命名与类型转换、架构治理、快照校验、布局算法 |
| 动态元模型 | `core/metacore.py` | 将 `ClassSpec` 实时编译为 PyEcore `EPackage/EClass/EAttribute` 并实例化 `EObject` |
| 业务逻辑 | `core/business_logic.py` | 只用标准库的确定性工具逻辑（仓储、定价、视图、离线决策），可原样复制进导出包 |
| 代码生成 | `core/codegen.py` | 生成 `models.py`、`flows.py`、`main.py` 等，并在导出前校验语法与快照 |
| 仓储 | `repository/base.py`、`sqlite_repository.py`、`memory_repository.py`、`factory.py` | 可替换持久化端口、SQLite 适配器、内存适配器、工厂 |

### 关键运行时组合

`OntologyFlowApp` 在初始化时创建：

```text
StudioWorkspace(repository)
  └── ToolRuntime(workspace)
        └── AgentRuntime(tool_runtime)
  └── FlowRunner(workspace, tool_runtime)
```

因此，GUI、CLI `--run-flow`、流程节点中的智能体步骤、智能体工具调用循环，全部通过同一个 `ToolRuntime.execute(...)` 进入业务逻辑或 `AgentRuntime.run(...)`，权限校验和错误处理不会因入口不同而分叉。

---

## 核心设计与实现

### BFO 2020 的导入、可视化与只读约束

- **数据来源**：`ontologyflow/core/bfo2020.py` 中的 `BFO_ROWS` 包含从 BFO 2020 官方发布 `BFO-ontology/BFO-2020`（tag `release-2024-01-29`）的 `src/owl/bfo-core.owl` 抽取的 **36 个核心类**，每行保存 BFO 编号、父类编号、英文标签、curation、定义（`IAO_0000115` / elucidation）与示例（`IAO_0000112`）。
- **启动导入**：`build_bfo_classes()` 把 36 行转换为只读 `ClassSpec`：`id` 形如 `BFO:0000030`，`bfo_id` 相同，`iri` 为 `http://purl.obolibrary.org/obo/BFO_0000030`，`is_builtin=True`，`kind="bfo"`；`apply_ontology_layout()` 按层级计算画布坐标。
- **离线自包含**：程序运行时不需要网络或外部 OWL 文件；BFO 数据直接内置在 Python 模块中，首次初始化写入工作区快照并随 SQLite 持久化。
- **可视化**：本体图谱按 BFO 祖先链和分支着色，检查器显示 BFO ID、IRI、英文标签、定义、示例、BFO 祖先链与 PyEcore 类名；`bfo_ancestry()` / `top_bfo_id()` 支持在树、画布、实例预览中展示混合继承链（BFO 祖先 → 企业自定义类）。
- **只读与边界**：
  - BFO 类不能被修改、删除、添加属性，也不能被实例化（`WorkspaceError`）；
  - BFO 类不能作为流程工具节点，也不能被智能体作为工具调用（`ToolRuntime` 返回 `bfo_not_tool`）；
  - 自定义类可以继承任意 BFO 类或自定义类；继承链由 `_validate_parent` 和快照校验共同防止成环。
- **重置**：`--reset bfo` 或 GUI「仅保留 BFO」会恢复为只包含 36 个 BFO 类、空实例、空流程的工作区；`--reset sample` / 「恢复示例」恢复完整示例。
- **当前边界**：项目已内置官方便携导入结果，但**没有**运行时通用 OWL 文件解析器或 OWL 导出器；如需升级 BFO 版本，应重新生成 `bfo2020.py` 的 `BFO_ROWS`（见[扩展指南](#扩展指南)）。

### 二维分类：BFO 父类与架构类型

每个 `ClassSpec` 同时拥有两个正交维度：

1. **BFO 2020 父类**（本体归属）：`parent_id` 指向 BFO 类或另一个自定义类，形成形式化继承链，决定 `EAttribute` 继承、实例字段和 BFO 祖先展示。
2. **架构类型**（软件角色，`kind`）：
   - `bfo`：仅 BFO 2020 内置类；
   - `domain_model`：领域模型；
   - `repository`：仓储（存储工具）；
   - `service`：服务（固定流程/算法工具）；
   - `boss_view`：老板视图；
   - `employee_view`：员工视图；
   - `agent`：智能体，进一步由 `agent_role` 区分 `worker`（执行型）与 `decision_maker`（决策型）。

只有非 BFO 自定义类（`ClassSpec.is_tool`）才能实例化、作为流程工具节点或成为智能体工具。所有自定义类属性名为 snake_case，类型限 `str / int / float / bool`，属性不能与继承属性重名。

### 整洁架构类型与工具治理

#### 类型定位

| 架构类型 | 中文名 | 定位 | 支持操作 | 出向调用规则 |
| --- | --- | --- | --- | --- |
| `repository` | 仓储 | 存储工具，隔离底层存储 | `get` / `list` / `save` | 不调用任何工具 |
| `domain_model` | 领域模型 | 业务数据与纯业务逻辑 | `describe` | 可调用领域模型、智能体 |
| `service` | 服务 | 固定流程/算法工具，编排业务用例 | `run` | 可调用领域模型、仓储、服务、员工视图、智能体；不可调用老板视图 |
| `boss_view` | 老板视图 | 面向管理者的展示/交互与对话通道 | `present` | 仅可调用决策智能体 |
| `employee_view` | 员工视图 | 面向员工的展示/交互；像服务一样处理信息 | `process` | 自身不发起工具调用 |
| `agent`（worker） | 执行型智能体 | 可被其他工具调用的业务执行/决策工具 | `decide` | 可调用领域模型、仓储、服务、员工视图、智能体；不可调用老板视图 |
| `agent`（decision_maker） | 决策型智能体 | 通过老板视图对话的业务决策者 | `decide` | 可调用全部工具（含仓储、视图、其他智能体） |

操作说明：

- **领域模型 `describe`**：从当前上下文/记录中提取标量字段并生成 `summary` 与 `fields`；
- **仓储 `get`**：按 `instance_id` 从工作区实例中读取记录，`found=True` 并回写记录字段；
- **仓储 `list`**：列出全部或按 `class_name` 过滤的实例记录；
- **仓储 `save`**：在应用运行时通过 `StudioWorkspace.instantiate` 校验并**真正写入工作区快照/SQLite**，返回新实例 ID 与记录（导出包的纯逻辑版本只返回待保存内容，不写文件）；
- **服务 `run`**：存在 `price/unit_price` 时执行固定定价算法（小计、VIP/批量折扣、总额）；否则执行通用数值汇总；
- **员工视图 `process`**：整理规范化字段并生成报价单/信息处理单文本（`quote`、`normalized`）；
- **老板视图 `present`**：把金额、决策结论、依据与报价单整合为决策简报（`brief`、`brief_text`）；
- **智能体 `decide`**：通过 Pydantic AI 运行智能体，返回 `AgentDecision` 及其工具调用轨迹。

#### 7×7 调用权限矩阵

行 = 调用方，列 = 被调用方（`core/permissions.py:_CALL_MATRIX`）：

| 调用方 ＼ 被调用方 | 领域模型 | 仓储 | 服务 | 老板视图 | 员工视图 | 执行智能体 | 决策智能体 |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **领域模型** | ✅ | — | — | — | — | ✅ | ✅ |
| **仓储** | — | — | — | — | — | — | — |
| **服务** | ✅ | ✅ | ✅ | — | ✅ | ✅ | ✅ |
| **老板视图** | — | — | — | — | — | — | ✅ |
| **员工视图** | — | — | — | — | — | — | — |
| **执行智能体** | ✅ | ✅ | ✅ | — | ✅ | ✅ | ✅ |
| **决策智能体** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅\* |

\* 矩阵允许决策智能体类型调用决策智能体类型；但在 `AgentRuntime.allowed_classes()` 中会排除**与当前智能体相同的类 ID**，防止直接自递归。智能体嵌套调用深度上限为 4 层，超过会抛出中文错误。

规则要点的实现方式：

- **单一声明源**：所有允许/拒绝关系、中文解释（`explain_call`）、展示标签（`CALLER_LABELS` / `KINDS`）与操作元数据都在 `core/permissions.py`。
- **唯一执行检查点**：
  - `ToolRuntime.execute(..., caller_key=...)` 在执行任何工具前校验 BFO 拒绝、操作合法性与 `can_call(caller_key, callee_key)`；失败返回 `ToolResult(ok=False, error_code=...)`，不抛到调用方；
  - 智能体通过 `AgentRuntime` 生成工具时只暴露权限内的类（`build_descriptors`），每个 Pydantic AI 工具函数内部再次调用 `ToolRuntime.execute(..., caller_key=该智能体权限键)`，即使模型伪造/硬编码调用不存在的工具也不可达；
  - `AgentRuntime.run(..., caller_key=...)` 还会校验「调用方是否有权调用该智能体」，拒绝时抛 `AgentRuntimeError`；
  - 流程引擎作为顶层编排者（`caller_key=None`）直接调度用户绘制的节点，不把流程本身视为某一种架构类型；矩阵约束的是工具/智能体之间的调用边界，尤其是智能体动态发起的工具调用。
- **GUI 治理页**直接读取同一份矩阵与解释函数，不存在界面规则与运行时规则各写一份的漂移问题。
- **错误码**包括 `missing_class`、`bfo_not_tool`、`invalid_operation`、`permission_denied`、`operation_error`、`exception` 等，便于调试与测试断言。

### PyEcore 动态元模型

`core/metacore.py` 的 `MetamodelRuntime` 把整个类层级实时编译为真实的 Ecore 元模型：

1. 创建 `EPackage(name="ontologyflow", nsURI=..., nsPrefix="of")`；
2. 为每个 `ClassSpec`（含 36 个 BFO 类和全部自定义类）创建真实 `EClass` 并追加到 `package.eClassifiers`；
3. 把 `parent_id` 映射为 `eSuperTypes`（基类不受创建顺序影响）；
4. 把每个类自身属性映射为类型化 `EAttribute`：`str→EString`、`int→EInt`、`float→EDouble`、`bool→EBoolean`，并设置 `defaultValueLiteral`；
5. 把动态包注册到 PyEcore 的 `global_registry[ns_uri]`（失败时仍可依赖直接引用工作）；
6. `instantiate(class_id, values)` 先按全部继承属性做类型转换与默认值补全，再调用动态 `EClass()` 生成真正的 `EObject`，通过 `setattr` 写入字段并由 PyEcore 校验类型。

`StudioWorkspace` 在每次类/属性增删改后调用 `_rebuild_runtime()` 重建元模型，因此 GUI 检查器、实例表单、`workspace.eobjects()` 与测试看到的始终是最新元模型。`MetamodelRuntime.describe()` 提供 `eclasses`、`eattributes` 与 Python 类名映射诊断信息；示例工作区对应 45 个 `EClass`、27 个 `EAttribute`（自定义类属性数）。

> 说明：BFO 内置类没有自定义数据属性，因此不会生成业务 `EAttribute`；PyEcore 中仍保留完整继承关系。实例校验的权威来源是 PyEcore 元模型与 `coerce_instance_values`。

### 可替换仓储与 SQLite 持久化

存储通过端口 `repository/base.py: StudioRepository` 隔离：

```python
class StudioRepository(ABC):
    backend_name: str
    def load_snapshot(self) -> StudioSnapshot | None: ...
    def save_snapshot(self, snapshot: StudioSnapshot) -> None: ...
    def describe(self) -> dict[str, Any]: ...
    def load_settings(self) -> dict[str, Any]: ...
    def save_settings(self, settings: dict[str, Any]) -> None: ...
    def close(self) -> None: ...
```

实现：

- `SqliteRepository`：使用 Python 标准库 `sqlite3`，默认 `workspace/ontologyflow.db`。启用 `WAL` 与 `synchronous=NORMAL`，内部 `RLock` + 显式事务保证单写者安全。**每个概念、属性和实例都以其自己的数据库行保存**（schema_version = 2）：
  - `classes`：每个类一行（含 36 个 BFO 内置类与所有自定义类），字段包括 `id`、`position`、`name`、`namespace`、`parent_id`、`kind`、`agent_role`、`definition`、`examples`、`bfo_id`、`iri`、`is_builtin`、`x`、`y`、`updated_at`；
  - `class_attributes`：每个类的每个属性一行（`class_id, position, name, type, default_json`，主键 `(class_id, name)`，外键级联删除）；
  - `instances`：每个实例一行（`id, position, class_id, updated_at`，外键指向 `classes`）；
  - `instance_values`：每个实例的每个字段值一行（`instance_id, position, name, value_json`，主键 `(instance_id, name)`，外键级联删除）；
  - `flows` / `flow_nodes` / `flow_edges`：每条流程、每个节点、每条连线各自一行，保留顺序、坐标、操作与参数 JSON；
  - `studio_snapshot`：仍会在同一事务中写入完整 JSON 备份（`schema_version` = 1 的聚合格式），用于兼容旧版本与故障恢复；
  - `repository_meta(key PRIMARY KEY, value)`：记录 `schema_version`、`normalized_schema_version`、`normalized_migrated_at`、`last_saved_at` 与 `app_settings`（仅非敏感 AI 模型配置）。
  - 自动迁移：打开旧版只有 `studio_snapshot` 单行 JSON 的数据库时，会把其中所有类/属性/实例/值/流程拆分为规范化表行并写入迁移标记；后续读取直接来自规范化表，快照行继续作为备份同步更新。
  - 提供诊断辅助方法 `table_counts()`、`load_raw_payload()`、`last_saved_at()`；`describe()` 返回 `normalized: true`、表清单与各表行数。GUI 头部存储徽标提示与「治理与权限」页、CLI `--db-stats` 都会展示这些行数。
- `MemoryRepository`：进程内保存一份深拷贝，用于测试、`--backend memory` 临时演示与无残留导出。
- `repository/factory.py: create_repository(backend="sqlite" | "memory", db_path=None)`：唯一知道具体适配器的位置；`StudioWorkspace` 只依赖抽象端口。

为什么同时保留快照备份：规范化表让每个概念与实例都可见、可查询、可审计；而一次保存同时重写所有实体表与 JSON 备份，仍在单个 SQLite 事务中完成，继承/属性/流程引用不会出现半写状态。未来要换成 PostgreSQL、文件或文档数据库，只需实现 `StudioRepository` 并在工厂注册，不影响上层。

除类移动（拖动节点）外，`StudioWorkspace` 的每个变更方法都先完成参数校验再修改快照并立即 `_persist()`；`update_flow_meta`、`update_flow_node` 等还做了「全部校验通过后再应用」的原子更新，失败不会留下部分修改。

### pydantic-graph 流程引擎

`flow/chain.py: ordered_flow_nodes` 负责校验并排序流程：

- 至少一个节点；节点引用的类存在且为非 BFO 工具类；操作对该类型合法；
- 无重复节点 ID、无重复边、无自环、无悬空边；
- 每个节点入度/出度最多为 1，只能有 1 个入度为 0 的起点，边数必须等于节点数 − 1，且必须是单一连通链（拒绝分叉、汇合、断链与环）。

`flow/runner.py: FlowRunner.run(flow_id, initial_data=None, progress=...)` 的执行过程：

1. 初始数据取流程 `sample_input`（若调用方传入 `initial_data` 则覆盖），放入 `FlowState.data`；
2. 构造 `GraphBuilder(name=flow.id, state_type=FlowState, deps_type=FlowDeps, input_type=dict, output_type=dict, auto_instrument=False)`；
3. 为每个有序节点动态注册一个异步步骤，连成 `START → step1 → … → stepN → END`；
4. 每步从 `state.data` 复制一份负载，若节点配置了 `params` 则用 `params` 覆盖同名键（可覆盖 `instance_id`、`class_id`、`values` 等）；
5. 调用共享的 `ToolRuntime.execute(class_id, operation, payload, caller_key=None, depth=0)`；
6. 步骤输出字典合并回 `state.data`（`{**state.data, **output}`），供后续步骤使用；
7. 把步骤结果写入 `state.trace`，包含序号、节点/类/操作、状态、错误与错误码、输出、耗时与参数；
8. 失败时记录 `state.error` / `failed_node_id`，抛出内部 `FlowStepError` 中止图执行，最终返回 `FlowRunResult(ok=False, error=...)` 且保留已合并的上下文与追踪；
9. 成功时返回 `FlowRunResult(ok=True, output=state.data, trace=..., steps=...)`。

`progress` 回调会在每步开始/结束时收到 `{"event": "step_start"|"step_end", ...}` 事件，GUI 的流程页借此更新实时进度与步骤状态。`run_sync()` 是 `asyncio.run(self.run(...))` 的同步封装，供 CLI 与测试使用。

`flow/templates.py` 提供「追加默认链路」等模板：若示例类存在则按 `DEFAULT_TOOL_CHAIN` 追加 5 个示例节点；否则按架构类型的标准排序（仓储 → 领域 → 服务 → 员工视图 → 智能体 → 老板视图）把当前可用工具类串成单链。`core/layout.py` 提供本体分层布局与流程链横向布局。

### Pydantic AI 智能体运行时

`agents/runtime.py` 从当前工作区动态构建真实的 Pydantic AI Agent：

- **权限与工具发现**：
  - `allowed_classes(agent_class)` 从权限矩阵取允许的目标类型集合，跳过 BFO 类与当前智能体自身；
  - `build_descriptors()` 为每个允许类按 `operations_for_kind()` 生成 `ToolDescriptor`（工具名 `<python_name_snake>_<operation>`，重名追加 `_2` 等），包含描述与是否只读；
  - `preview()` 返回权限键、中文标签、允许类型、工具数量、工具列表与当前模型描述，GUI 智能体页直接展示。
- **真实 Agent 与工具循环**：
  - 每次 `run()` 都用 `Agent(model, output_type=AgentDecision, deps_type=AgentDeps, instructions=..., retries=2)` 创建实例，并通过 `agent.tool(...)` 注册所有权限内工具；
  - 每个工具函数是异步的，内部调用 `ToolRuntime.execute(..., caller_key=当前智能体权限键, depth=depth+1)`；
  - `AgentDecision` 是 Pydantic 模型：`decision: str`、`reason: str`、`confidence: float`（0–1）；
  - 运行完成后汇总 `decision`、`reason`、`confidence`、`agent_mode`、`model`、`called_tools`、`tool_trace`、`allowed_tools`、`allowed_kinds`，并保留确定性规则补充的业务字段。
- **模型配置解析（`agents/model_config.py`）**：
  - 优先级：当前运行时的显式 `configure_ai()` 覆盖（GUI 对话框或 CLI 参数）> `ONTOLOGYFLOW_MODEL` 环境变量 > 数据库保存的模型配置 > `offline`；
  - 提供商预设：OpenAI、DeepSeek、通义千问、Moonshot、智谱、SiliconFlow、OpenRouter、Anthropic、Google、Ollama、LM Studio、OpenAI 兼容接口；也允许未知前缀交给 Pydantic AI 原生 `infer_model`；
  - 按 `openai` / `anthropic` / `google` 构造真实的 `OpenAIChatModel` + `OpenAIProvider`、`AnthropicModel` + `AnthropicProvider`、`GoogleModel` + `GoogleProvider`，支持显式 API Key 与 Base URL；
  - 缺少 API Key、模型标识格式错误或缺少 Base URL 时抛出中文 `AIConfigError`，提示应设置的环境变量，而不是在 HTTP 客户端中延迟失败；
  - 错误信息与状态字典中会对 API Key 做脱敏；Key 永不写入数据库、日志或导出代码。
- **默认离线模式（无需 API Key）**：
  - 当最终模型标识为 `offline`（未配置任何真实模型）时，使用 `pydantic_ai.models.function.FunctionModel`；
  - FunctionModel 是一个本地确定性「模型」，但它通过 Pydantic AI 的标准工具调用协议发出真实的 `ToolCallPart`，由框架回调上面注册的工具函数，因此**工具调用循环、参数校验、权限检查、追踪都是真实执行的**；
  - 执行型智能体（worker）：从可用工具中选择一个只读辅助调用——有 `instance_id` 时优先 `repository.get`，否则依次尝试 `service.run`、`domain_model.describe`、`repository.list`；
  - 决策型智能体（decision_maker）：先用离线规则形成决策简报上下文（包含 `decision`、`reason`、`decision_label`），再按「仓储读取（或仓储列表）→ 服务 → 员工视图 → 领域模型 → 执行型智能体 → 老板视图」的顺序最多调用 6 个工具，跳过同为决策型的自身类；这体现了「通过老板视图对话、可调用全部工具」；
  - 运行结束后以 JSON 文本形式返回结构化 `AgentDecision`。
- **真实 LLM 模式**：
  - 在 GUI 右上角「AI 设置」选择提供商并填写模型/Key，或设置 `ONTOLOGYFLOW_MODEL`（如 `deepseek:deepseek-chat`、`openai:gpt-4o-mini`、`qwen:qwen-plus`、`ollama:qwen2.5:7b`），或使用 CLI `--model/--api-key/--base-url`；
  - 运行时构造真实的 Pydantic AI 模型对象并驱动同一组权限内工具与系统指令；`AgentDecision` 仍由 Pydantic AI 的工具/结构化输出协议校验；
  - 无论离线还是真实模型，权限过滤、工具实现与结果结构完全一致；
  - 项目不内置任何 API Key，也不会在未配置时访问网络；`--check-ai` 与对话框「测试连接」会发起一次最小真实请求以验证连通性。
- **嵌套与安全**：
  - 工具可以调用其他智能体（例如决策智能体调用执行型智能体），每次调用都再次校验调用方权限；
  - 同一智能体类不会出现在自己的工具列表中；总嵌套深度上限 4 层；
  - `AgentRuntimeError` 用中文包装模型/调用异常。

实际工具数量随工作区类变化：示例工作区中 `RiskAgent` 预览有 9 个工具（3 个领域模型描述 + 3 个仓储操作 + 1 个服务 + 1 个员工视图 + 1 个 `DecisionAgent`），`DecisionAgent` 预览有 10 个工具（再含 `RiskAgent` 与 `BossDashboard`，不含自身）。离线运行 `RiskAgent` 调用 1 个工具（`order_repository_get`），`DecisionAgent` 调用 6 个工具。

### Python 代码生成与导出

`core/codegen.py: generate_python_files(snapshot)` 先调用 `assert_valid(snapshot)` 做全快照校验，再生成以下 6 个文件，并对所有 `.py` 文件执行 `ast.parse` 语法自检；`export_snapshot()` 将其写入目标目录（UTF-8、LF）。任何一步失败都不会留下半成品（先内存生成再写文件）：

| 文件 | 内容 |
| --- | --- |
| `models.py` | 按拓扑顺序生成 `@dataclass` 类层级：BFO 2020 类 + 自定义类；带类型注解和默认值的字段、`BFO_ID` / `IRI` / `KIND` / `AGENT_ROLE` / `NAMESPACE` / `DEFINITION` / `EXAMPLES` `ClassVar`；模块级实例变量；`CLASS_REGISTRY`（class_id → Python 类）、`CLASS_NAME_BY_ID`（class_id → Python 类名）、`INSTANCE_REGISTRY`（instance_id → 实例对象）、`INSTANCE_META`（instance_id → class_id/class_name）、`INSTANCES`、`CUSTOM_CLASS_IDS` |
| `business_logic.py` | 当前 `ontologyflow/core/business_logic.py` 的**逐字复制**；只依赖 Python 标准库，因此导出包可独立运行 |
| `flows.py` | 为每条流程生成异步 runner（`run_<flow_snake>`）和 `FLOWS` 元数据；通过 `pydantic_graph.GraphBuilder` 动态构建执行链；提供 `await run_flow(id_or_name, initial_data)`、`run_flow_sync(...)` 与 `FLOW_RUNNERS` / `FLOW_NAMES` |
| `main.py` | 可直接 `python main.py` 运行的演示：打印类/实例、实例化自定义类、逐个运行生成流程并输出追踪与关键结果、最终上下文 JSON；对空快照/仅 BFO 快照使用 `getattr` 守卫 |
| `README.md` | 导出包自身的简要使用说明与文件表 |
| `__init__.py` | 包门面：导出 `models`、`business_logic`、`flows` |

生成代码的关键设计：

- **命名安全**：类名经 PascalCase 转换并回避 Python 关键字/重复；实例变量名与类名冲突时自动消歧；属性/类 ID 保持原始映射供注册表使用。
- **BFO 继承真实存在**：生成类直接继承父类（例如 `class Order(Object):`），`Order` 的默认属性沿继承链汇总；因为 BFO `object`、`process` 等也是 dataclass，所以多级继承字段齐全。
- **实例即代码**：工作区每个实例生成一个模块级变量与 `INSTANCE_REGISTRY` 条目，字段经过校验/默认值补全，可直接 `from models import order_001` 或在其他代码中构造新实例。
- **流程可执行**：`flows.py` 中每个步骤是一个异步 `pydantic_graph` step，依赖 `business_logic.execute_pure_operation` 与 `offline_decision`。导出包中的智能体步骤使用与桌面离线模式一致的确定性规则（不连接 LLM），其余步骤执行与桌面端相同的纯逻辑。
- **导入兼容**：`flows.py` 先尝试相对导入（作为包使用），失败时回退为同目录绝对导入（直接运行 `python main.py` 或 `pip` 外的脚本）；导出包已验证既可独立运行，也可通过 `import generated.models` / `import generated.flows` 作为包导入。
- **桌面端与导出端的分工**：桌面端额外拥有 PyEcore 实时校验、SQLite 持久化、真实 Pydantic AI 工具调用循环与权限强制；导出端聚焦「无外部依赖即可运行生成的类与流程」，保留 pydantic-graph 与 Pydantic 依赖。

导出后运行示例：

```powershell
cd .\out
python main.py
```

```python
# 在其他代码中使用导出包
from generated import models, flows

order = models.INSTANCE_REGISTRY["order_001"]
print(order.customer_name, order.quantity)      # 华星科技 12
print(isinstance(order, models.Object))         # True（继承 BFO 2020 的 object）
new_order = models.Order(order_id="ORD-002", price=100.0, quantity=2)

result = flows.run_flow_sync("flow_order_approval")
print(result["output"]["total"], result["output"]["decision"])   # 6936.0 approved
```

> 空快照或仅 BFO 快照也能导出：`models.py` 包含 36 个 BFO dataclass 与空注册表，`main.py` 跳过不存在的自定义类与空流程列表；若没有任何流程，`FLOWS` 为空列表。

---

## 项目结构

```text
OntologyFlow/
├── README.md                      # 本文档（含 8 张真实运行截图）
├── docs/screenshots/              # 六标签页、治理矩阵、AI 设置等界面实拍
├── pyproject.toml                 # 包信息、依赖、pytest 配置、ontologyflow 脚本入口
├── requirements.txt               # 运行依赖（固定版本）
├── requirements-dev.txt           # 运行依赖 + pytest
├── .gitignore
├── ontologyflow/
│   ├── __init__.py                # 版本、应用名、禁用 Pydantic AI 终端横幅
│   ├── __main__.py                # CLI 入口：GUI、--export-only、--run-flow、--check-ai、--db-stats、--model
│   ├── project.py                 # 默认路径（workspace/ontologyflow.db、exports/generated）
│   ├── core/
│   │   ├── bfo2020.py             # BFO 2020 官方 36 类静态数据（CC BY 4.0）
│   │   ├── model.py               # AttributeSpec / ClassSpec / InstanceSpec / Flow* / StudioSnapshot
│   │   ├── naming.py              # 标识符规范化、Python 命名、类型转换、默认值
│   │   ├── ontology.py            # 继承链、祖先/后代、属性汇总、标签、工具判断
│   │   ├── permissions.py         # 架构类型元数据、操作元数据、7×7 调用矩阵与解释
│   │   ├── business_logic.py      # 纯标准库工具操作（会被逐字复制进导出包）
│   │   ├── metacore.py            # PyEcore 动态元模型运行时
│   │   ├── validation.py          # 快照级校验（类/属性/流程/实例）
│   │   ├── layout.py              # 本体分层布局与流程链布局
│   │   ├── sample.py              # 示例工作区与 BFO-only 快照
│   │   └── codegen.py             # Python 包代码生成与写盘
│   ├── repository/
│   │   ├── base.py                # StudioRepository 抽象端口（含设置存取）
│   │   ├── sqlite_repository.py   # SQLite 适配器：规范化实体表 + 快照备份 + 自动迁移
│   │   ├── memory_repository.py   # 内存适配器
│   │   └── factory.py             # create_repository(backend, db_path)
│   ├── services/
│   │   └── workspace.py           # StudioWorkspace：唯一变更入口、校验、持久化、运行时重建、导出
│   ├── flow/
│   │   ├── chain.py               # 单链校验与排序
│   │   ├── definitions.py         # FlowState / FlowDeps / FlowRunResult
│   │   ├── runner.py              # GraphBuilder 动态建图执行与追踪
│   │   ├── tools.py               # ToolRuntime：权限校验 + 工具执行
│   │   └── templates.py           # 默认链路/模板追加
│   ├── agents/
│   │   ├── runtime.py             # Pydantic AI Agent、工具描述符、模型配置与离线/真实 LLM 调度
│   │   └── model_config.py        # 提供商预设、AIConfig 解析、真实模型构造、连接测试
│   └── gui/
│       ├── app.py                 # 主窗口外壳、六标签页、状态栏、事件广播、快捷键
│       ├── ai_settings.py         # 「AI 设置」对话框：提供商/模型/Base URL/Key/测试连接
│       ├── theme.py               # 深色 ttk 主题、颜色/字体令牌、Tooltip
│       ├── widgets.py             # 可复用 Tk 控件
│       ├── flowchart.py           # 自绘本体图/流程图画布（缩放、平移、节点、边）
│       └── tabs/
│           ├── ontology_tab.py    # 本体类页
│           ├── instances_tab.py   # 实例页
│           ├── flows_tab.py       # 业务流程页
│           ├── governance_tab.py  # 治理与权限页
│           ├── agents_tab.py      # 智能体页
│           └── code_tab.py        # Python 代码页
└── tests/
    ├── conftest.py
    ├── test_bfo_naming.py         # BFO 数据、命名、布局、示例
    ├── test_permissions.py        # 权限矩阵与解释
    ├── test_metacore.py           # PyEcore 动态元模型与实例化
    ├── test_validation.py         # 快照校验
    ├── test_repository.py         # SQLite/内存仓储
    ├── test_business_logic.py     # 纯业务操作与离线决策规则
    ├── test_workspace.py          # StudioWorkspace CRUD、校验与回滚
    ├── test_flow.py               # 单链校验、pydantic-graph 执行、失败传播
    ├── test_agents.py             # Pydantic AI 工具循环、权限、嵌套、离线计划、AI 配置解析
    ├── test_real_ai.py            # 本地 OpenAI 兼容 HTTP 桩：真实 Provider 模型、工具循环、脱敏、CLI
    ├── test_codegen.py            # 生成代码、独立运行、包导入、空/BFO 快照
    ├── test_cli.py                # CLI 导出、运行流程、--check-ai、--db-stats、重置、错误码
    └── test_gui_smoke.py          # Tkinter 六页冒烟、编辑、流程/智能体/导出/运行 main.py
```

---

## 测试

在 `OntologyFlow/` 目录下执行：

```powershell
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
python -m pytest -q
```

当前测试套件共 **188 项**（默认全部通过；若宿主机没有可用的 Tk/显示环境，`test_gui_smoke.py` 中相关用例会明确 skip 并说明原因，核心逻辑测试不受影响）：

- **BFO 与命名**：36 类数量、来源常量、IRI/父类完整性、BFO 只读、示例类父类、命名转换、类型转换边界；
- **权限治理**：7×7 矩阵逐格断言、允许/拒绝解释、所有调用方覆盖；
- **PyEcore 元模型**：45 个 `EClass`、继承 `eSuperTypes`、`EAttribute` 类型、`EObject` 实例化、继承属性/默认值、重建后一致性、BFO 不可实例化；
- **仓储**：SQLite 规范化实体表（每个类/属性/实例/实例值/流程节点/连线独立行）、级联删除、旧版单 JSON 数据库自动迁移、备份被外部更新后自动重新同步、非敏感设置存取、持久化往返、元数据、`describe`、WAL、内存仓储、工厂、关闭后重开、损坏/空库；
- **业务逻辑**：定价、VIP/批量折扣、员工视图、老板简报、全部离线决策分支；
- **工作区服务**：类/属性/实例/流程 CRUD、重命名同步、删除级联、原子更新失败不污染状态、重置、导出；
- **流程引擎**：单链校验（分叉/汇合/环/断链/空流程/非法操作）、两条示例流程、节点参数覆盖、失败追踪、进度事件、追踪 JSON 可序列化；
- **智能体与真实 AI**：工具描述符与预览、worker/decision_maker 工具数量、权限拒绝、嵌套调用深度限制、离线 1 工具与 6 工具计划、结果结构与预览；提供商解析与缺 Key 报错、脱敏、真实 Pydantic AI `OpenAIChatModel` 经本地 OpenAI 兼容 HTTP 桩完成连接测试与「HTTP → 权限工具 → HTTP → `AgentDecision`」完整两轮工具循环、失败时 Key 脱敏、`--check-ai`/`--run-flow --model` CLI 路径；
- **代码生成**：导出 6 文件、生成类可导入与实例化、独立执行 `main.py`、包导入、自定义类/流程导出、仅 BFO 与空流程导出、生成文件语法检查；
- **CLI**：`--export-only`、`--run-flow`（按 ID/名称）、`--db-stats`、`--check-ai`（离线/真实桩/缺 Key）、`--backend memory`、`--reset bfo/sample`、未知流程与失败退出码；
- **GUI 冒烟**：六页构建与切换、新建类/实例及非法输入不落库、流程运行与新建/默认链路/删除、智能体运行（执行型与决策型）、「AI 设置」对话框保存真实模型配置且不落盘 Key、重启后缺 Key 状态提示、代码导出与子进程运行 `main.py`、治理矩阵交互。

Windows 上连续创建/销毁多个 Tk 根窗口时，Tcl 通知器回收偶尔出现瞬时竞争；`test_gui_smoke.py` 的 fixture 对 `tk.TclError` 做了短暂重试，并在 Tk 确实不可用时跳过而不产生误报。

---

## 扩展指南

### 1. 新增或调整架构类型 / 操作

治理规则集中在少数位置，建议按以下顺序修改：

1. `core/business_logic.py`：在 `SUPPORTED_OPERATIONS` 注册操作，并在 `execute_pure_operation` 实现纯逻辑（若导出包也需要支持）；
2. `core/permissions.py`：增加 `KindMeta`、操作标签/描述、`_CALL_MATRIX` 行与列（若新增可被调用类型，同时加入 `CALLER_KEYS`）、`CALLER_LABELS` 与 `explain_call` 文案；
3. `flow/tools.py`：如需要持久化副作用（类似 `repository.save`）在 `ToolRuntime.execute` 中特殊处理；
4. `agents/runtime.py`：检查 `_build_offline_plan` 的工具选择是否需要覆盖新类型；
5. `core/codegen.py`：更新生成模板（尤其是 `_render_flows` 与生成 README）；
6. `gui/tabs/governance_tab.py` 与 `ontology_tab.py`：矩阵/卡片通常自动读取 `permissions.py`，但新增类型时需检查布局列数与颜色；
7. 更新 `tests/test_permissions.py` 等测试。

### 2. 接入新的存储适配器

```python
from ontologyflow.repository.base import StudioRepository

class MyRepository(StudioRepository):
    backend_name = "postgres"  # 或 file / memory / ...
    def load_snapshot(self): ...
    def save_snapshot(self, snapshot): ...
    def describe(self): return {"backend": self.backend_name, "location": "...", "engine": "..."}
    def close(self): ...
```

在 `repository/factory.py` 注册后，CLI `--backend` 与 GUI 头部/状态栏会自动显示对应信息；同时可在 `tests/test_repository.py` 增加适配器契约测试（复用同一组 `StudioRepository` 行为断言）。

### 3. 使用真实 LLM 运行智能体

方式一：在 GUI「智能体」页右上角点击「AI 设置」，选择提供商（如 DeepSeek / OpenAI / 通义千问 / Ollama / OpenAI 兼容接口），填写模型名称与 API Key，先点「测试连接」，再点「保存并启用」。模型标识与 Base URL 会保存到数据库，API Key 仅保留在内存。

方式二：环境变量或 CLI：

```powershell
# 任选其一：通用变量，或提供商专用变量（DEEPSEEK_API_KEY / OPENAI_API_KEY / DASHSCOPE_API_KEY ...）
$env:ONTOLOGYFLOW_API_KEY = "sk-..."
$env:ONTOLOGYFLOW_MODEL = "deepseek:deepseek-chat"

# 先验证连通性（发起一次最小真实请求）
python -m ontologyflow --model deepseek:deepseek-chat --check-ai

# 启动 GUI（自动使用已保存模型 + 环境变量中的 Key）
python -m ontologyflow

# 不启动界面，直接用真实 LLM 运行含智能体的流程
python -m ontologyflow --model deepseek:deepseek-chat --run-flow flow_order_approval

# 本地 Ollama（无需 Key，需先启动 Ollama 并拉取模型）
python -m ontologyflow --model ollama:qwen2.5:7b --check-ai

# 任意 OpenAI 兼容网关 / vLLM / OneAPI
python -m ontologyflow --model openai-compatible:my-model --base-url http://127.0.0.1:8000/v1 --api-key dummy --check-ai
```

- 未设置模型或值为 `offline` 时完全离线、无需网络/密钥；
- 设置后 `AgentRuntime` 构造对应提供商的真实 Pydantic AI 模型（`OpenAIChatModel` / `AnthropicModel` / `GoogleModel` 或原生 `infer_model`），但工具列表、权限过滤、`AgentDecision` 输出与离线模式完全一致；
- 模型标识格式错误或缺少 API Key 时会立即给出中文错误并提示对应环境变量；错误文本中的 Key 会被替换为 `***`；
- 可将 `ONTOLOGYFLOW_MODEL` 设为 `deepseek:deepseek-chat`、`openai:gpt-4o-mini`、`qwen:qwen-plus`、`moonshot:moonshot-v1-8k`、`zhipu:glm-4-flash`、`siliconflow:deepseek-ai/DeepSeek-V3`、`openrouter:openai/gpt-4o-mini`、`anthropic:claude-3-5-haiku-latest`、`google:gemini-2.0-flash`、`ollama:qwen2.5:7b`、`lmstudio:local-model` 或 `openai-compatible:<模型名>`（需配 `ONTOLOGYFLOW_BASE_URL`）；未列出的前缀会交给 Pydantic AI 原生 `infer_model`，前提是对应 extra 与凭据已安装配置；
- `requirements.txt` 已包含 `openai`、`anthropic`、`google-genai` 客户端；项目自身不内置任何密钥，也不负责替用户保存密钥；
- 离线测试通过本地 OpenAI 兼容 HTTP 桩验证真实 Provider/模型层与工具调用循环，不需要外网或真实 Key。

### 4. 更新 BFO 2020 数据

如需跟随新版 BFO 发布更新：

1. 从 `BFO-ontology/BFO-2020` 对应 tag 的 `src/owl/bfo-core.owl` 获取类、`rdfs:label`、`BFO:0000050`/`rdfs:subClassOf` 层级、`IAO_0000115`/elucidation、`IAO_0000112` 等字段；
2. 重新生成 `ontologyflow/core/bfo2020.py` 中的 `SOURCE_URL`、`LICENSE`、`BFO_ROWS`（保持 `BfoRow` 字段约定与 `BFO:` 编号格式）；
3. 更新 `tests/test_bfo_naming.py` 中关于类数量、父类或来源常量的断言；
4. 保留文件顶部的 CC BY 4.0 归属说明。

### 5. 为未来 Web / FastAPI 预留

当前仅实现了原生 Tkinter 界面与 CLI，没有 Web 页面或 HTTP API。分层已经为后续接入留出边界：

- `StudioWorkspace`、`FlowRunner`、`ToolRuntime`、`AgentRuntime`、`codegen` 均不依赖 Tkinter，可在无界面环境导入和运行（`test_cli.py` 与无 GUI 测试即证明这一点）；
- 未来可以新增 `api/` 层（如 FastAPI 路由）直接调用这些应用服务，把六标签页的操作映射为 REST/WebSocket 接口（流程/智能体进度可复用 `progress` 回调与 `tool_trace` 结构），或使用 webview 承载现有 HTML 前端；
- 持久化只需替换 `StudioRepository` 适配器，不需要改动领域规则与生成器。

---

## 已知限制与设计取舍

- **流程仅支持单链**：当前 `pydantic-graph` 执行器把每个流程编译为单一线性链，不支持条件分支、并行、汇合、循环或子流程。画布与快照校验都会明确拒绝这些结构；这是为了让可视化模型、权限语义与导出代码保持简单一致。
- **工具逻辑为固定内置操作**：不提供在 GUI 中编写任意 Python 代码的能力；领域模型、仓储、服务、视图、智能体的操作集合由 `SUPPORTED_OPERATIONS` 固定，降低权限绕过和导出包不可控的风险。若需自定义业务算法，应扩展 `business_logic.py` 并重新生成。
- **BFO 为内置静态导入**：不包含通用 OWL/RDF 解析、本体推理机或 OWL 序列化导出；BFO 数据版本随代码固定，升级需按扩展指南重新生成。BFO 类只读且不能实例化。
- **导出包的智能体为离线规则**：导出包可在没有 API Key 与 LLM 的情况下运行全部流程，但其中 `agent` 步骤使用确定性的 `offline_decision`，不会调用真实 LLM；真实 Pydantic AI 工具循环在桌面运行时/CLI `--run-flow` 中可用（也默认离线 `FunctionModel`，设置 `ONTOLOGYFLOW_MODEL` 后才调用真实模型）。
- **离线 `FunctionModel` 是确定性策略**：离线模式通过真实的 Pydantic AI 工具协议调用真实工具，但「选哪些工具」由本地计划函数决定，不是语言模型推理结果；这是为了让测试、演示和 CI 可重复。真实模型输出质量取决于所配置的模型。
- **治理是架构规则，不是安全沙箱**：权限矩阵防止智能体/工具越过整洁架构边界，但 Python 进程内运行、SQLite 本地文件、无用户认证/多租户/审计日志；请勿把它当作不受信任代码的隔离环境。
- **SQLite 全量重写保存**：每次变更会在单个事务中重写全部规范化实体表与快照备份 JSON（适合单用户桌面工作台的数据规模）；尚未实现增量 UPDATE 或并发合并，多人协同或超大本体需要换用服务端适配器或引入增量持久化。SQLite 连接使用 `RLock` 串行化，不支持多进程同时写同一数据库文件。
- **AI Key 不落库**：保存到数据库的只有模型标识与 Base URL；重启后需重新在「AI 设置」输入 Key 或通过环境变量提供，这是为了避免明文密钥进入 SQLite、日志或导出包。
- **仅中文界面**：界面文案、错误提示与生成 README 为中文；生成的 Python 标识符/API 为英文。
- **BFO 内置类无业务属性**：它们承载形式化分类与继承关系，不生成可编辑的 `EAttribute`；所有业务字段应定义在自定义类上。
- **导出是快照式**：修改工作区后需重新导出；导出目录中同名文件会被覆盖，不保留手改内容。若需要版本管理，请把导出目录纳入独立仓库或使用不同输出目录。
- **真实 LLM 需自备凭据**：真实 Provider 模型构造、HTTP 协议、两轮工具循环与脱敏已通过本地 OpenAI 兼容 HTTP 桩自动测试；连接真实云端/本地模型服务仍需要用户提供对应的 API Key 或可访问的本地模型端点。`--check-ai` 与GUI「测试连接」可在使用前验证。

---

## BFO 2020 来源与许可

本项目内置的 BFO 2020 类数据来自 **Basic Formal Ontology 2020（ISO/IEC 21838-2）** 官方仓库：

- 仓库：`BFO-ontology/BFO-2020`
- 版本标签：`release-2024-01-29`
- 源文件：`src/owl/bfo-core.owl`
- 源地址：<https://raw.githubusercontent.com/BFO-ontology/BFO-2020/release-2024-01-29/src/owl/bfo-core.owl>
- 许可：**Creative Commons Attribution 4.0 International（CC BY 4.0）**，<https://creativecommons.org/licenses/by/4.0/>

`ontologyflow/core/bfo2020.py` 中 36 个类的英文标签（`rdfs:label`）、定义（`IAO_0000115` / elucidation）、示例（`IAO_0000112`）与 curation 信息均取自上述 `bfo-core.owl`，并保留来源与许可声明。Python 数据结构（`BfoRow`、`BFO_ROWS`、`ClassSpec` 映射）、层级布局、中文说明与全部软件代码为 OntologyFlow Studio 原创实现。

更多 BFO 资料请参考官方仓库：<https://github.com/BFO-ontology/BFO-2020>。

---

## 许可与归属

- OntologyFlow Studio 的原创代码与中文文档位于本仓库 `OntologyFlow/` 目录。
- BFO 2020 数据遵循 CC BY 4.0，详见上文。
- 第三方依赖（PyEcore、Pydantic、pydantic-graph、pydantic-ai、pytest）遵循各自的开源许可。
