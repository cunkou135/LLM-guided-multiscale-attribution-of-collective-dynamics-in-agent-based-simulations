# Nature Communications 仿真实验套件

## 快速开始

在 `abms_lab` 仓库根目录执行命令。主程序使用 Python 3.12 和项目的 `discovery` 依赖。Covasim 2.0.0 使用独立的 Python 3.10 兼容环境。`tigramite` 可选，推荐用于正式对比的 PCMCI+。

```powershell
python -m pip install -e ".[discovery]"
python -m pip install tigramite
# 使用实际的 Python 3.10 解释器创建 Covasim 环境
py -3.10 -m venv .covasim-venv
.\.covasim-venv\Scripts\python.exe -m pip install -r requirements-covasim-compat-lock.txt
python -m nc_suite.run_all --mode smoke
```

Smoke 模式运行真实的短程 Fish 和 Covasim 仿真，并使用离线的确定性语义候选图。它生成三套实验表格，供核对接口和产物。Smoke 的轨迹长度、训练轮次和重采样预算经过缩减。现有校准模块要求至少 99 次重采样，因此 smoke 使用 99 次。统计结果仅用于工程验证。

正式实验先复制 API 模板，在 `profiles` 下设置 `base_url`、`model` 和 `api_key_env`，也可填写本地 `api_key`。环境变量优先。设置 `active_profile` 选择一个模型，或设置 `eval_profiles` 和 `n_llm_repeats` 运行多个配置与重复。API 配置和运行产物已设置 Git 忽略规则。

```powershell
Copy-Item nc_suite/configs/llm_api.example.yaml nc_suite/configs/llm_api.yaml
python -m nc_suite.run_all --mode full --llm-config nc_suite/configs/llm_api.yaml
```

调整 `nc_suite/configs/experiment_config.yaml` 可以更改发现种子、留出种子、仿真步数、目标、基线和统计预算。Covasim 正式配置默认每次运行 240 天，M1 按独立运行累计 256 个有效观测，并检查训练、验证、确认和测试窗数。正式结果仍取决于各指标在每个种子下的数据质量。

已有 Fish 候选图可填写到 `fish.reuse_stage1_graph`，例如 `stage1_graph_generation/outputs/run_20261108T044426_654182Z/causal_graph.json`。导入时保留原节点、代码和边，从原输出列推断缺失的观测契约。需要两个时间点的旧指标在计算完成的步上进入分析。若固定目标已有对应节点，可通过 `macro_node_map` 绑定。系统会补齐缺少的固定目标节点，导入图中没有对应候选边的新增目标采用 AR 参考预测。启用了 Camp B 的正式导入仍需 API，因为这两种基线独立生成关系。

```powershell
python -m nc_suite.run_all --mode smoke --models fish --stages 0,1,2,3
python -m nc_suite.run_all --mode smoke --models fish --stages 4,5,6,7 --skip-existing
```

单个阶段也可以作为模块运行，接受相同的模式、模型和配置参数。前序产物应已在同一模式目录中生成。

| 阶段 | 模块 | 主要产物 |
| --- | --- | --- |
| 0 | `nc_suite.stage0_simulate` | 原生 Parquet 轨迹和 `stage0_manifest.json` |
| 1 | `nc_suite.stage1_semantic_graph` | 候选图、每节点代码、Camp B 图和重复索引 |
| 2 | `nc_suite.stage2_execute_indicators` | 执行漏斗、指标 Parquet、可执行图和固定对照序列 |
| 3 | `nc_suite.stage3_causal_mining` | M1–M5 图与审计、鱼群情境对照和四项消融 |
| 4 | `nc_suite.stage4_baselines` | Camp A 和 Camp C 的时序因果发现图 |
| 5 | `nc_suite.stage5_exp1_calibration` | 合成真值、各方法图和校准表 |
| 6 | `nc_suite.stage6_exp2_forecast_eval` | 留出种子预测表和拟合前确定的指标清单 |
| 7 | `nc_suite.stage7_exp3_mechanisms` | 证据漏斗、候选关系处置、情境及防控边界对照 |

三个总表位于 `nc_suite/results/<mode>/`。每个模型的图、审计和中间数据保存在该目录的模型子目录。总控的 `--skip-existing` 适用于配置相同并已通过总控完成的阶段。

## Experimental protocol

The offline graph is a deterministic fixture computed from native simulation outputs. A fixed macro outcome is constructed directly from each trajectory. Camp A uses raw summaries with no intermediate topology. Camp C limits discovery to the executable semantic edges. Stage 2 uses explicit column projections, a restricted numerical AST, a per-indicator subprocess timeout, and a failure audit. Generated sources can use the listed pandas and NumPy operations. Unsupported functions contribute an execution failure record.

The forecasting stage learns graph structure and fits a single standardized Ridge specification on discovery seeds. All methods use the same observed target history and held-out target clock. It uses positive-lag external parents and bilinear features for joint evidence. Missing covariates use discovery-only fit statistics. NRMSE uses the discovery target standard deviation. Predictive gain is the fractional reduction in MSE relative to AR. Jaccard compares normalized parent identifiers. Cross-seed estimates use leave-one-discovery-seed-out graphs. Cross-profile estimates require at least two profiles. Missing statistics appear as empty CSV cells and JSON nulls.

The Covasim contrast compares held-out forecasts across the configured intervention day using layer-level degree in the network after excluding quarantined endpoints. The drop-column MSE differences summarize predictive contributions at that boundary. The method reports observational evidence from an uncalibrated public-health demonstration. Fish contrast compares the same semantic candidate set across predation and free schooling.

### Method implementations

- VAR uses a conditional lagged regression F-test with BY correction.
- PCMCI+ uses Tigramite and ParCorr when installed. The dependency-light fallback runs lagged PC1-style screening, momentary tests, and contemporaneous PC orientation. It supports ParCorr and an optional approximate binned CMI test, with its backend identified separately. [PCMCI+ paper](https://proceedings.mlr.press/v124/runge20a.html)
- DYNOTEARS fits simultaneous and lagged weights with an acyclicity penalty and a fixed reporting threshold. cLSTM uses proximal input-group sparsity and a discovery-only validation ablation. [DYNOTEARS paper](https://proceedings.mlr.press/v108/pamfil20a.html) · [Neural Granger Causality](https://doi.org/10.1109/TPAMI.2021.3065601)
- SURD calculates the two-source specific-information decomposition across allowable source and lag pairs. It uses a fixed bit threshold and records the atoms separately from M4 conditional MMI. [SURD paper](https://doi.org/10.1038/s41467-024-53373-4)

A pre-existing alternate Covasim interpreter can be set in YAML or through `NC_SUITE_COVASIM_PYTHON` when YAML uses `auto`. For a relocated Python 3.10 compatibility installation, `NC_SUITE_COVASIM_SITE_PACKAGES` can point to its existing site-packages directory. Only the native engine subprocess receives that path.
