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


