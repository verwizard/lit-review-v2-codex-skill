# Lit Review v2

`lit-review-v2` 是一个遵循开放 Agent Skills 规范（原生适配 Codex，同时兼容 Antigravity、Claude Code、Cursor 等宿主环境）的可追溯证据文献综述 Skill。你提供研究主题和范围要求，Agent 负责检索、两阶段筛选、提取逐篇证据、综合技术路线与冲突、自动同步派生表并校验引用与证据边界。

这个仓库是通用 Skill 本身。主题、年份和筛选条件由你每次调用时决定。文献检索、出版社页面访问和 PDF 阅读依赖当前智能体宿主可用的联网与文件读取工具；本包自带的校验与同步脚本仅使用 Python 标准库（无第三方依赖）。

## 第一次使用，只需要做两件事

### 1. 安装 Skill

把整个 `lit-review-v2` 文件夹放入对应智能体的 Skill 目录（若使用 ZIP 压缩包，请先解压到名为 `lit-review-v2` 的文件夹中再放入目标 `skills` 目录）。安装后重新打开会话或刷新 Skill 列表即可。

#### 多 Agent 平台安装路径速查表

| Agent 宿主 | 用户级安装路径（Windows / macOS & Linux） | 项目级安装路径（工作区共享） | 调用方式 |
| :--- | :--- | :--- | :--- |
| **Codex** | `%USERPROFILE%\.codex\skills\lit-review-v2\` / `~/.codex/skills/lit-review-v2/` | `<workspace>/.agents/skills/lit-review-v2/` | `$lit-review-v2` |
| **Antigravity** | `~/.gemini/config/skills/lit-review-v2/`（或经 `skills.json` 注册） | `<workspace>/.agents/skills/lit-review-v2/`（推荐） | 自动路由或直接点名 `lit-review-v2` |
| **Claude Code** | `%USERPROFILE%\.claude\skills\lit-review-v2\` / `~/.claude/skills/lit-review-v2/` | `<workspace>/.claude/skills/lit-review-v2/` | `/lit-review-v2` 或自动路由 |
| **Cursor** | `%USERPROFILE%\.cursor\skills\lit-review-v2\` / `~/.cursor/skills/lit-review-v2/` | `<workspace>/.cursor/skills/lit-review-v2/` 或 `.agents/skills/lit-review-v2/` | 自动路由或直接点名 `lit-review-v2` |

#### 通过 Git 安装与更新（以 Codex 为例，其他宿主替换目标路径即可）

**Windows（PowerShell）**：

```powershell
# 安装
git clone git@github.com:verwizard/lit-review-v2-codex-skill.git "$env:USERPROFILE\.codex\skills\lit-review-v2"

# 后续更新
git -C "$env:USERPROFILE\.codex\skills\lit-review-v2" pull
```

**macOS / Linux（bash / zsh）**：

```bash
# 安装
git clone git@github.com:verwizard/lit-review-v2-codex-skill.git "$HOME/.codex/skills/lit-review-v2"

# 后续更新
git -C "$HOME/.codex/skills/lit-review-v2" pull
```

Skill 安装目录只存放通用指令与脚本；每次综述产生的 `review_draft.md`、CSV 和 lint 报告保存在独立的综述项目目录中。

### 2. 描述你的综述需求

在 Codex 中可直接通过 `$lit-review-v2` 调用（在其他智能体中可按技能名或直接描述任务触发）：

```text
使用 $lit-review-v2 做一次文献综述。

研究主题：[填写主题]
时间范围：[起始年份]—[结束年份]
重点方向：[可选]
已有 PDF、DOI 或参考文献：[有就提供，没有写“暂无”]
纳入和排除标准：[可选]
输出格式：Markdown
保存位置：[可选；不填写时使用当前工作区]
```

如果信息不完整，Skill 会先追问主题、时间范围、文献类型、重点方向、筛选标准和输出格式。保存位置不指定时，会在当前工作区下创建一个按主题命名的综述项目并告知实际路径。示例中的方括号是待填写占位说明，不是固定参数。

## 最后会得到什么

Agent 会新建一个独立的综述项目文件夹。普通用户建议先看以下 4 个文件：

1. `review_draft.md`：最终综述正文及自动渲染的完整编号参考文献表，优先阅读。
2. `evidence_table.csv`：每篇纳入文献的数据集、方法、对比基线、关键结果、局限及具体证据定位（`evidence_locator`）。
3. `screening.csv`：候选文献在 Pass A / Pass B 两阶段的去留决定及排除理由。
4. `review_lint_report.json`：结构、跨表关系、引用覆盖、反样板化与证据边界检查报告。

需要深入审计或后续增量更新时，再查看：

- `search_log.csv`：检索来源、检索式、导出记录编号和停止规则。
- `claim_registry.csv`（及自动派生的 `claim_confidence.csv`）：核心综述结论由哪些论文支持或限制、具体定位与部分证据敏感性。
- `comparison_matrix.csv`：哪些跨论文结果协议可比，哪些不可直接比较。
- `evidence_matrix_by_route.csv`：按归一化技术路线汇总的证据、优劣势与异质性。
- `conflict_matrix.csv`：论文间冲突及可能的异质性来源。
- `reference_map.csv` 与 `coverage_audit.csv`：由脚本确定性生成的编号映射表以及年份、期刊/会议和证据强度覆盖统计。
- `bibliometrics.csv`：影响因子、分区、会议层次和引用量；无法核实的内容标记为 `not_verified`。
- `metadata.json`：研究范围、截止日期、纳排标准和统计数量。

简单来说：`review_draft.md` 是给人阅读的完整综述，其余文件完整记录这篇综述是怎样检索、筛选、综合并核验结论的。

## 这个仓库里的文件是什么

- `SKILL.md`：Agent 执行文献综述时遵循的核心说明与开放标准元数据。
- `agents/openai.yaml`：Skill 在 Codex 界面中的显示名称和默认提示语。
- `scripts/init_review_project.py`：创建空白综述项目（支持 `targeted`/`systematic` 模式、中英双语模板自动识别与 UTF-8 BOM 编码）。
- `scripts/sync_derived.py`：从源表确定性生成 `reference_map.csv`、`claim_confidence.csv`、`coverage_audit.csv`、更新 `metadata.json` 计数并渲染正文参考文献列表。
- `scripts/review_lint.py`：检查全部项目表的结构、受控词表、跨表引用、反敷衍规则与证据边界。
- `scripts/schema.py`：统一定义各 CSV 表字段与受控枚举词表。
- `references/`：详细工作流与降级策略（`workflow.md`）、字段与词表契约（`schemas.md`）、合成校准微示例（`mini-example.md`）及脚本 CLI 参数参考（`scripts-cli.md`）。
- `tests/`：通用脚本自动化测试（`test_scripts.py`）与 Skill 包规范自检守卫测试（`test_skill_spec.py`）。
- `CHANGELOG.md`：语义化版本变更记录。
- `requirements.txt`：运行环境说明；脚本仅使用 Python 标准库（建议 Python 3.10+）。

正常调用时，Agent 会自动初始化项目、同步派生表并执行 lint，无需手动操作 CSV 或脚本。

## 可选：手动运行脚本

仅当你希望自己在终端中手动管理综述项目时使用（通过安装目录变量调用脚本，不受当前所在工作目录限制）：

**Windows（PowerShell）**：

```powershell
$SkillDir = "$env:USERPROFILE\.codex\skills\lit-review-v2"

python "$SkillDir\scripts\init_review_project.py" `
  --output "D:\review-project" `
  --topic "your topic" `
  --start-year <start-year> `
  --end-year <end-year> `
  --cutoff-date <YYYY-MM-DD> `
  --lang auto

# 填写完源表与正文后执行派生同步与校验
python "$SkillDir\scripts\sync_derived.py" "D:\review-project" --assign-missing-refs
python "$SkillDir\scripts\review_lint.py" "D:\review-project"
```

**macOS / Linux（bash / zsh）**：

```bash
SKILL_DIR="$HOME/.codex/skills/lit-review-v2"

python3 "$SKILL_DIR/scripts/init_review_project.py" \
  --output "./review-project" \
  --topic "your topic" \
  --start-year <start-year> \
  --end-year <end-year> \
  --cutoff-date <YYYY-MM-DD> \
  --lang auto

# 填写完源表与正文后执行派生同步与校验
python3 "$SKILL_DIR/scripts/sync_derived.py" "./review-project" --assign-missing-refs
python3 "$SKILL_DIR/scripts/review_lint.py" "./review-project"
```

`review_lint.py` 能确定性检查表结构、词表枚举、编号映射、正文引用覆盖与证据边界标注，但论文原始实验结论在现实中是否属实仍需结合原文核查。

在仓库根目录运行全量自动化测试（脚本功能测试 + Skill 规范自检）：

```bash
python -m unittest discover -s tests -v
```

测试使用临时目录并自动清理，不会修改你的实际综述项目。

## 证据边界

- 定向检索结果称为 targeted evidence review（定向证据综述），除非提供完整可复现的系统检索协议与导出记录，否则不能声称系统综述或数据库穷尽覆盖。
- 论文、真实作者、DOI、结果和 evidence locator（证据定位）必须经过核验；全文核验才可标 `strong`。
- 只有摘要或部分内容可用时，必须标为 `partial` 并区分 `verified` 和 `not_verified`。
- 数据集、划分、额外训练数据、模型规模或硬件不一致时，不能直接按单一指标排名。
- 影响因子、分区和引用量仅作带来源和日期的背景标注，不作硬门槛；无法核实就保留为 `not_verified`。
