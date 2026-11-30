# 第一阶段：LLM 跨尺度候选因果图生成

接收自然语言仿真想定和日志字段 Schema，每次运行先在 `outputs/` 下新建独立实验文件夹，再创建空图，通过六个 LLM 子步骤逐步填充该文件夹内的同一个 `causal_graph.json`。只生成待后续数学检验的语义候选关系，不实现 GRU、Granger、PID、统计显著性判别、仿真或指标执行。

## 文件

```text
stage1_graph_generation/
├── main.py                         # 六阶段提示词、流程与命令行
├── llm.py                          # OpenAI 兼容请求、JSON 解析与局部重试
├── graph.py                        # JSON 读写、合并、结构及代码静态检查
├── config.yaml                     # 本地 API 配置，已排除 Git 跟踪
├── config.example.yaml             # 不含密钥的配置模板
├── .gitignore                      # 忽略本地 config.yaml
├── README.md
├── inputs/
│   ├── fish_scenario.md
│   └── fish_log_headers.json
└── outputs/
    └── run_<UTC时间戳>/            # 每次运行新建，精确到微秒
        ├── causal_graph.json       # 本次运行唯一正式图
        ├── indicator_code/         # 本次运行逐节点导出的 Python 文件
        └── llm_logs/               # 本次运行的原始响应文本
```

三个 Python 文件完全独立于原有 pipeline，使用 Python 标准库和 PyYAML。无需安装仿真、PyTorch 或原有 `causal_graph` 的运行环境。建议 Python 3.12，与仓库保持一致。六个阶段的提示词是 `main.py` 中的 `PHENOMENA`、`NODES`、`CODE` 和 `EDGES`；阶段 4—6 共用 `EDGES` 模板。公共系统提示词是 `llm.py` 中的 `SYSTEM`，重试提示词在同文件的 `ask()` 中。

## 运行

本地 `config.yaml` 的接口及密钥沿用用户提供的配置，当前固定使用 `base_url: https://api.deepseek.com`、`model: deepseek-flash`，并启用 `extra_body: {thinking: {type: enabled}}` 和 `reasoning_effort: max`。响应预算为 `max_tokens: 131072`，流式接收为 `stream: true`，单次等待上限为 `timeout: 1800` 秒，以容纳最大档思考。`temperature: 0.3` 保留在配置中，DeepSeek 思考模式会忽略该参数。程序使用本目录中的独立配置，后续不依赖源配置文件。

`base_url` 是提供商的 API 根地址，程序追加 `/chat/completions`。密钥优先从 `api_key_env` 指定的环境变量读取，未设置时使用本地 `api_key`。当前环境变量名为 `DEEPSEEK_API_KEY`。本地 `config.yaml` 已通过 `.gitignore` 排除 Git 跟踪，`config.example.yaml` 提供相同参数的无密钥模板；从仓库重新获取程序时，将模板复制为 `config.yaml` 后填写密钥或设置环境变量。

使用现有 Python 环境，在本目录中执行，PowerShell 示例（依赖已安装时无需重装）：

```powershell
python main.py --scenario inputs/fish_scenario.md --log-schema inputs/fish_log_headers.json
```

本地配置已含密钥，无需另外设置环境变量即可使用。若需临时覆盖密钥，可先执行 `$env:DEEPSEEK_API_KEY = "你的密钥"`。也可直接使用仓库已有的 OpenAI 兼容配置，并按该配置要求设置对应密钥环境变量：

```powershell
python main.py --scenario inputs/fish_scenario.md --log-schema inputs/fish_log_headers.json --config ../causal_graph/configs/llm.yaml --profile model_a
```

支持平铺配置与已有的 `default_profile` / `profiles` 配置。`stream: true` 使用流式请求，逐步接收响应并忽略保活注释；取得完整结束标记后才解析和合并 JSON。`stream: false` 使用完整 JSON 响应。`extra_body` 可用于提供商选项，例如 `max_completion_tokens`，但不能覆盖模型、消息或流式模式；`stream_options` 仅在流式模式下可用。`max_tokens` 是响应长度限制，不是变量数量要求；响应被截断会触发当前步骤重试，可自行提高响应长度。流式响应的 `timeout` 同时约束单次阻塞读取和收到响应头后读取整个流的时间上限，具体断连也可能来自提供商或中间网络。

两个输入参数均为必需项。默认配置与默认输出根目录相对于 `main.py` 定位，显式提供的输入、配置和 `--output-dir` 路径相对于当前工作目录解析。`--output-dir` 指定输出根目录，每次调用都会在其中创建 `run_YYYYMMDDTHHMMSS_ffffffZ/`，名称中的时间使用 UTC。启动时先打印 `Run output: <本次实验目录>`；本次图保存在该目录的 `causal_graph.json`，节点代码与响应日志也只写入该目录。

切换 Covasim 或其他已有模型时，将对应的想定和真实日志字段定义放进 `inputs/`，替换上述两个参数即可。主程序不识别模型名称，不包含 Fish 专用变量、宏观现象或候选边，也不导入任何仿真模型。也可用 `--output-dir outputs/covasim` 指定案例输出根目录，其下仍会为每次运行新建独立子文件夹，每个实验文件夹只有一个正式图。

## 日志 Schema

推荐结构为 `{"tables": {"表名": {"description": "表含义", "fields": {"字段名": {"type": "类型", "description": "字段含义"}}}}}`。也接受仓库原生 `field_catalog.json` 的顶层表映射，以及 `tables` 内直接使用字段映射的形式。每个字段必须含非空 `type` 和 `description`，仅有字段名和类型的旧 headers 文件需要补充含义。

Schema 应仅列出实际记录、可提供给指标函数的数据表和字段，说明观察单位、时间含义、空值、主体角色和记录范围。程序只读取定义，不加载或确认真实日志内容。Fish 示例依据 `simulations/common/trajectory_api.py` 的 `COMMON`、`F_STATE`、`F_EVENT`、`F_CONTACT`、`F_MODEL` 和 `simulations/fish/adapter.py` 整理，包含五张原生表。它是源代码声明的字段定义，不是本轮执行仿真取得的数据。

示例中的 JSON 字符串字段按不透明原文处理，没有声明其内部字段；提示词禁止推测内部键。若其他输入需要使用嵌套内容，应在 Schema 的字段定义中明确提供嵌套结构、类型和含义，并在 `required_data` 中声明其所在的真实顶层字段。

## 六阶段输入输出

| 阶段 | 交给 LLM 的输入 | 合并到当前图的内容 |
| --- | --- | --- |
| 1 宏观现象 | 想定、当前空图 | `phenomena`：唯一 ID、名称、描述 |
| 2 跨尺度变量 | 想定、日志 Schema、包含现象的当前图 | `nodes`：ID、名称、尺度、现象 ID、含义、数学定义、真实数据依赖、观察单位、时间坐标 |
| 3 计算代码 | 当前图、当前节点的数学定义与全部属性、日志 Schema | 逐节点补充 `python_code`，保留 `required_data`；同步导出 Python 文件 |
| 4 向上关系 | 想定、包含完整节点及公式的当前图 | 向 `edges` 追加微→中、微→宏、中→宏候选边 |
| 5 向下关系 | 想定、包含完整节点及公式的当前图 | 向同一 `edges` 追加宏→中、宏→微、中→微候选边 |
| 6 同尺度关系 | 想定、包含完整节点及公式的当前图 | 向同一 `edges` 追加各尺度内部不同变量的候选边 |

每步只返回本阶段字段，不要求 LLM 重新生成完整图。变量数量完全由 LLM 决定，允许尺度间数量不同或某尺度为空，没有最低数、目标数或固定总数。提示词禁止复制、改系数或重复统计定义凑数；本地可检查完全重复的公式，语义等价性仍需用户阅读确认。

边由 LLM 提出端点和动态机制依据，本地补充连续唯一 `edge_id`、对应 `scale_direction` 与固定 `relation_type: semantic_candidate`。按有序端点去重，保留首次出现的关系依据；反向边是不同关系。允许反馈回路、双向有向边、孤立节点与空边集，不补造连边，不检查 DAG。边中不写统计显著性、时滞或权重。

## 保存、检查与重试

每次启动均新建实验文件夹，并在其中创建 `{"schema_version":"1.0","phenomena":[],"nodes":[],"edges":[]}`。每阶段成功、每个节点代码成功后立即保存本次实验的同一个图文件。失败响应不合并；当前阶段或节点至多追加 `max_retries` 次尝试，格式与静态检查错误会连同失败响应反馈给 LLM。网络临时错误使用相同请求重试，鉴权等不可重试 HTTP 错误直接停止。本次实验先前成功的内容保留在图中，终端错误信息给出具体图路径。重试耗尽后返回非零退出码，不进行下游步骤。没有跨进程断点续跑；重新启动会新建另一个文件夹，从空图开始，已有实验不覆盖、不清空、不混用。

本次实验目录内的 `llm_logs/*.txt` 保存每次尝试的原始 API 响应，流式请求逐行写入 SSE 事件和保活信息，连接中断时保留已收到的内容；不保存密钥头部。流式结束不完整时只重试，不将半截节点或边写入图。节点代码文件以节点顺序和 ID 命名，例如 `0001_X1.py`，数字前缀避免不同大小写 ID 在 Windows 上覆盖。节点代码、响应日志与图始终位于同一个实验文件夹。

本地检查包括 JSON 形状、非空必需字段、现象及节点 ID 唯一性、节点引用、尺度方向、真实表列依赖，以及 `ast.parse` 的 Python 语法解析。指标代码需使用 `data["实际表名"][["实际列名", ...]]` 的直接输入投影，以便静态核对字段；不能用动态表名、动态输入列或 `data.get()`。`required_data` 不允许在代码阶段被改写。`data` 的约定为表名到 pandas DataFrame 的映射，函数签名为 `compute_indicator(data, config)`，返回带时间、观察单位和数值 `value` 列的 DataFrame。

程序不导入、调用、`eval` 或 `exec` 生成的函数，也不读取仿真日志。静态检查不证明公式与实现语义一致，不验证数值结果或计算性能，不构成代码安全审核。实际公式实现、输出列和数值表现由用户之后检查和运行。未来单独执行指标时，才需要 pandas、numpy 等相应依赖。

本轮仅完成代码和示例输入，未运行测试、真实 API、ABMS 仿真或生成的指标代码。
