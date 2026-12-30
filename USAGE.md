# 六爻插件使用说明

支持 DSH 原生插件和标准 MCP stdio 两种入口。两者共用本地六爻引擎，请为同一个客户端选择一个入口。插件在本机排盘、分析和保存历史，解读模型由客户端提供。

## 安装

在本仓库根目录执行。建议使用 Python 3.12 和 Node.js 22 或更高版本。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci
export LIUYAO_PYTHON="$PWD/.venv/bin/python"
```

若未设置 LIUYAO_PYTHON，插件优先查找插件目录下的 .venv，再尝试 python3。图形客户端可在环境变量配置中填入解释器的绝对路径。

## 接入

DSH 原生入口为 `index.mjs`，注册配置见 `package.json` 和 `cordis.patch.yml`。对应 DSH 0.2.1-rc.5 和 0.3.0-rc.2，注册六个工具和一个六爻技能。若在其他位置加载插件，请将 LIUYAO_PYTHON 指向安装好依赖的解释器。

标准 MCP 使用 `mcp.mjs`。在客户端配置里替换两个绝对路径。

```json
{
  "mcpServers": {
    "liuyao": {
      "command": "node",
      "args": ["/absolute/path/dsh-plugin-liuyao/mcp.mjs"],
      "env": {
        "LIUYAO_PYTHON": "/absolute/path/dsh-plugin-liuyao/.venv/bin/python",
        "LIUYAO_PROFILE": "personal"
      }
    }
  }
}
```

## 工具

| 名称 | 用途 |
| --- | --- |
| liuyao_calculate_v2 | 手工或随机起卦，保存原盘并返回 chart_id 和 record_id |
| liuyao_analyze_v2 | 以 chart_id 复用原盘，分析取用、旺衰、动变、作用关系和应期 |
| liuyao__result_read | 用 record_id 读取已过滤的快照，支持单个指针、多个指针和分页 |
| liuyao__history | 按当前分区检索卦盘，传入 chart_id 查看该卦分析记录 |
| liuyao__evidence | 用 chart_id 和 query 查阅本地六爻知识资料 |
| liuyao__check_reply | 用 record_id 和 text 校对拟回复，检查已支持的卦名、爻位、作用关系及应期表达 |

手工起卦示例，爻值从初爻到上爻依次填写。

```json
{
  "mode": "manual",
  "line_values": [7, 8, 9, 6, 8, 7],
  "context": {"matter_scope": "specific_matter", "matter": "我能否被录用"}
}
```

分析时将下方 chart_id 替换成起卦返回的实际编号。更多取用和应期参数见 [六爻方法](skills/method.md)。

```json
{
  "chart_id": "替换成返回的原盘编号",
  "analyses": ["hexagram", "line_relations"],
  "parameters": {}
}
```

- 同一事项追问直接复用 chart_id。切换到其他事件时重新核对取用和应期依据。
- 标准 MCP 没有宿主聊天记录，涉及原话引用时须在起卦参数中附 user_text。校对时也可提供 user_text。它来自调用方，无法独立验证。重试同轮起卦时传相同的 turn_id，未传时视为新轮次。DSH 原生入口从会话中获取原文和轮次。
- 先看 result_meta.input_basis 和 available_pointers。分页结果中的 members 是下一级字段名。按需把字段名附加到 pointer，文本片段或目录有 next_cursor 时用该值继续读同一路径。
- 候选窗口须符合原盘、事件及授权范围。只有允许输出结果的窗口才可作为可能结果说明。机构统一公布的日程以官方公布为准。
- 回复校对由客户端或模型调用，不会自动拦截宿主发出的所有消息。不要把内部 Python 桥接程序直接暴露给模型，两个公开入口会在读取快照前过滤候选日期。

## 数据与隔离

本机 SQLite 明文保存事项、原盘、分析快照。默认路径为 `~/.local/share/dsh-plugin-liuyao/<分区摘要>/history.sqlite3`。可设置 LIUYAO_DATA_DIR 指向仓库以外的绝对路径。DSH 默认按会话隔离，标准 MCP 默认为 local。可设置 LIUYAO_PROFILE 在同一入口内跨会话复用历史。不同入口互相隔离。分区仅用于本地整理，请勿在不同用户间共享进程、账号或数据目录。

## 本地自测

安装运行依赖后，从仓库根目录执行。测试在临时目录中写入样例。

```sh
.venv/bin/python -m pip install pytest
PYTHONPATH=runtime .venv/bin/python -m pytest -q tests
node --test tests/*.test.mjs
```

## 兼容与回读

原有调用无需开关。新盘的 `chart_build` 与历法快照、便携盘中的构建信息一致。校验值对应随插件引入的六爻引擎来源包，平台信息取自本机。旧插件保存的简版构建信息按原样回读，仍可继续分析同版本的盘。

应期总开关 `HECRS_HORARY_TIMING_CANDIDATES=0` 会省略起卦结果的应期表。单独设置 `HECRS_LIUYAO_TIMING=0` 时保留表格，不生成候选日期。仍识别 `HECRS_LIUYAO_TIMING_ENABLED` 及相应的 `LOCAL_` 开关。涉及官方日程时以官方公布为准，前端仍可读取历法依据。

DSH 的 `result_meta.source_record` 指向当前会话的 `rp_` 快照，按 `pointer`、`pointers` 或字符串 `selection` 读取。分页文件保存在插件数据目录的 `result-pages` 下。旧插件的 SQLite 记录仍可用原编号读取，标准 MCP 保留本地分页格式。不同安装和会话之间不能直接混用记录编号。

用 `liuyao__result_read` 读取起卦时的完整历法快照，可用 `/result/actual_input/calendar_snapshot` 和 `/result/data/portable_chart/actual_input/calendar_snapshot`。读取当地时间时在任一路径后加 `/resolved/civil`。历法数据仅供核对起卦依据，不能据此推断事项发生日期。

旧 DSH 分页缺少这两处历法时，插件会核对同一分区的原始 SQLite 记录。核对通过后返回包含原始历法的新快照编号，保留原快照。缺少对应原盘或内容不一致时保持原读取结果，不重新起卦。

附加结果在 `additional_analysis.analysis` 中。超长内容按 `additional_analysis_ref` 的编号和路径续读。旧记录可以没有附加字段。



## DSH 原有会话的历史回读

DSH 原生入口沿用原有工具名和参数。分页优先读插件自己的记录。只有本地文件不存在时，才按 DSH 当前会话授权信息，从原工作目录的 `.hecrs-results` 只读加载对应的 `rp_` 快照。插件校验会话、工具和内容摘要，保留原分页路径。跨机器使用需要宿主能访问原会话目录。单独复制编号或修改插件数据目录无法共享历史。

六爻按原 chart_id 在本地查找原卦。明确找不到时，将分析请求交给原服务校验和计算。

业务请求只在主项目托管的 DSH 会话中使用已有的 Hub 配置。会话的 `index.json` 必须有效，地址与宿主 `HECRS_HUB_URL` 一致。通过既有 `/plugins/invoke` 发送请求参数和本轮授权，由原服务执行业务校验。Hub 拒绝或不可用时不自动改为新起盘。独立安装无需配置公司服务，标准 MCP 直连仍使用本地存储。没有原会话文件和授权时无法访问主项目历史。

## 私有资料与只读挂载

计算需要单独安装的资料包，默认从仓库同级的 `mcp-data/liuyao/v1.0.0/` 读取。请保留清单和各子目录的相对位置。
启动 DSH 或 MCP 客户端时可给插件进程设置 `MCP_DATA_ROOT`，指向三个资料目录的共同上级绝对路径。
指定路径后不会回退。资料缺失、版本或校验不符将停止相关读取。运行记录和数据库应使用单独的可写目录。
容器示例中，宿主机通过 `PRIVATE_DATA_DIR` 指定资料根目录。容器用户需要目录遍历和文件读取权限。

```yaml
environment:
  MCP_DATA_ROOT: /app/mcp-data
volumes:
  - type: bind
    source: ${PRIVATE_DATA_DIR:?set PRIVATE_DATA_DIR}/liuyao
    target: /app/mcp-data/liuyao
    read_only: true
    bind:
      create_host_path: false
```

解读文案及方法示例由同版本的 `annotations/reading-copy.json` 提供。请将此文件与 `manifest.json` 随资料包一并部署。更新资料时同步更新清单并重启插件。仅在受信任的环境运行，查证结果、解读输入和历史记录可能包含受限内容。
