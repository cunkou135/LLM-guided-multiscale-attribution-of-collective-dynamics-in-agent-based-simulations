# 定稿实验数据总览

Protocol v3 正式批次。Fish 0 和 Covasim 0 各有 8 条发现轨迹和 8 条独立留出轨迹。正式图使用发现轨迹的留轨迹交叉拟合损失和配对区块 bootstrap，留出轨迹用于 Exp 2。所有数值均来自下方归档文件，表中破折号表示原数据缺失或该指标不适用。格兰杰边、联合组和条件通路为独立记录，不能把组自动拆成单边或把条件预测证据当成干预效应。

## Exp 1 合成实验

主表为七场景、每场景五次试验、每次 8 条轨迹 × 640 步。v2 原表曾把仅组支持的成员计入 Edge_F1，比较两版独立边时应使用 Individual_Edge_F1。原始主表中的合成场景及全部基线行保留原样。

[主表](exp1_synthetic/exp1_v3_validation.csv) · [逐试验数据](exp1_synthetic/exp1_v3_trials.csv) · [计时](exp1_synthetic/exp1_v3_timing.json)

| Regime | Method | Edge_F1 | Individual_Edge_F1 | Individual_Recall | SHD | Cycle_Recall | Lag_MAE | Synergy_F1 | False_Synergy_Rate | Empirical_FDR |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| feedback_cycle_constant | protocol_v3 | 1 | 1 | 1 | 0 | 1 | 0 | — | 0 | 0 |
| high_collinear_parents | protocol_v3 | 1 | 1 | 1 | 0 | — | 0 | — | 0 | 0 |
| nonlinear_lag | protocol_v3 | 1 | 1 | 1 | 0 | — | 0 | — | 0 | 0 |
| pure_null | protocol_v3 | — | — | 0 | 0 | — | — | — | 0 | 0 |
| redundancy_confound | protocol_v3 | 0.88889 | 0.88889 | 1 | 1 | — | 0 | 0 | 0.2 | 0.2 |
| strong_ar_smooth | protocol_v3 | 1 | 1 | 1 | 0 | — | 0 | — | 0 | 0 |
| xor_synergy | protocol_v3 | 0 | 0 | 0 | 2 | — | — | 1 | 0 | 0 |
| feedback_cycle_constant | clstm | 0.77333 | — | — | 1.2 | 1 | 0 | — | — | 0.36667 |
| feedback_cycle_constant | dynotears | 1 | — | — | 0 | 1 | 0 | — | — | 0 |
| feedback_cycle_constant | pcmci_plus | 1 | — | — | 0 | 1 | 0 | — | — | 0 |
| feedback_cycle_constant | protocol_v2 | 1 | 1 | 1 | 0 | 1 | 0 | — | 0 | 0 |
| feedback_cycle_constant | surd | 1 | — | — | 0 | 1 | 0 | — | 0 | 0 |
| feedback_cycle_constant | var_granger | 1 | — | — | 0 | 1 | 0 | — | — | 0 |
| high_collinear_parents | clstm | 0.49033 | — | — | 6.4 | — | 0 | — | — | 0.67307 |
| high_collinear_parents | dynotears | 0.66667 | — | — | 3 | — | 0 | — | — | 0.5 |
| high_collinear_parents | pcmci_plus | 1 | — | — | 0 | — | 0 | — | — | 0 |
| high_collinear_parents | protocol_v2 | 1 | 1 | 1 | 0 | — | 0 | 0 | 1 | 0 |
| high_collinear_parents | surd | 1 | — | — | 0 | — | 0 | 0 | 1 | 0 |
| high_collinear_parents | var_granger | 1 | — | — | 0 | — | 0 | — | — | 0 |
| nonlinear_lag | clstm | 0.50924 | — | — | 4.2 | — | 0 | — | — | 0.65175 |
| nonlinear_lag | dynotears | 1 | — | — | 0 | — | 0 | — | — | 0 |
| nonlinear_lag | pcmci_plus | 1 | — | — | 0 | — | 0 | — | — | 0 |
| nonlinear_lag | protocol_v2 | 1 | 1 | 1 | 0 | — | 0 | — | 0 | 0 |
| nonlinear_lag | surd | 0.8 | — | — | 1 | — | 0 | 0 | 1 | 0.33333 |
| nonlinear_lag | var_granger | 1 | — | — | 0 | — | 0 | — | — | 0 |
| pure_null | clstm | 0 | — | — | 2.2 | — | — | — | — | 1 |
| pure_null | dynotears | — | — | — | 0 | — | — | — | — | 0 |
| pure_null | pcmci_plus | 0 | — | — | 1 | — | — | — | — | 0.6 |
| pure_null | protocol_v2 | — | — | 0 | 0 | — | — | — | 0 | 0 |
| pure_null | surd | — | — | — | 0 | — | — | — | 0 | 0 |
| pure_null | var_granger | 0 | — | — | 0.2 | — | — | — | — | 0.2 |
| redundancy_confound | clstm | 0.78869 | — | — | 2.2 | — | 0 | — | — | 0.34476 |
| redundancy_confound | dynotears | 1 | — | — | 0 | — | 0 | — | — | 0 |
| redundancy_confound | pcmci_plus | 0.95556 | — | — | 0.4 | — | 0 | — | — | 0.08 |
| redundancy_confound | protocol_v2 | 0.93333 | 0.93333 | 1 | 0.6 | — | 0 | 0 | 0.8 | 0.12 |
| redundancy_confound | surd | 0.88889 | — | — | 1 | — | 0 | 0 | 1 | 0.2 |
| redundancy_confound | var_granger | 1 | — | — | 0 | — | 0 | — | — | 0 |
| strong_ar_smooth | clstm | 0.81333 | — | — | 0.8 | — | 0 | — | — | 0.25 |
| strong_ar_smooth | dynotears | 0 | — | — | 1 | — | — | — | — | 0 |
| strong_ar_smooth | pcmci_plus | 0.73333 | — | — | 0.8 | — | 0 | — | — | 0.4 |
| strong_ar_smooth | protocol_v2 | 0.6 | 0.6 | 0.6 | 0.4 | — | 0 | — | 0 | 0 |
| strong_ar_smooth | surd | 0 | — | — | 1 | — | — | — | 0 | 0 |
| strong_ar_smooth | var_granger | 1 | — | — | 0 | — | 0 | — | — | 0 |
| xor_synergy | clstm | 0.49206 | — | — | 4.2 | — | 0 | — | — | 0.67238 |
| xor_synergy | dynotears | 0 | — | — | 2 | — | — | — | — | 0 |
| xor_synergy | pcmci_plus | 0.34667 | — | — | 2.6 | — | 1.25 | — | — | 0.68333 |
| xor_synergy | protocol_v2 | 1 | 0 | 0 | 0 | — | 0 | 1 | 0 | 0 |
| xor_synergy | surd | 1 | — | — | 0 | — | 0 | 1 | 0 | 0 |
| xor_synergy | var_granger | 0 | — | — | 2.2 | — | — | — | — | 0.2 |

### 扩展与压力副表

副表沿用原 Stage 5 的单次试验设置。长度、轨迹数和噪声副表覆盖四个原始场景，候选误边压力表覆盖 nonlinear_lag 和 feedback_cycle_constant。这些副表是有限种子的敏感性检查。下表列出 v3 结果，原 CSV/JSON 含全部基线。相同条件的拟合在副表之间复用。

#### exp1_length_scaling

12 个条件，72 行，新增计算和写出耗时 59.9 秒。 [原表](exp1_synthetic/exp1_length_scaling.csv)

| Regime | Length | Edge_F1 | Recall | SHD | Lag_MAE | Cycle_Recall | Synergy_F1 | Empirical_FDR | False_Synergy_Groups |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| nonlinear_lag | 320 | 1 | 1 | 0 | 0 | — | — | 0 | 0 |
| nonlinear_lag | 640 | 1 | 1 | 0 | 0 | — | — | 0 | 0 |
| nonlinear_lag | 1000 | 1 | 1 | 0 | 0 | — | — | 0 | 0 |
| xor_synergy | 320 | 0 | 0 | 2 | — | — | 1 | 0 | 0 |
| xor_synergy | 640 | 0 | 0 | 2 | — | — | 1 | 0 | 0 |
| xor_synergy | 1000 | 0 | 0 | 2 | — | — | 1 | 0 | 0 |
| redundancy_confound | 320 | 0.88889 | 1 | 1 | 0 | — | — | 0.2 | 0 |
| redundancy_confound | 640 | 0.88889 | 1 | 1 | 0 | — | — | 0.2 | 0 |
| redundancy_confound | 1000 | 0.88889 | 1 | 1 | 0 | — | — | 0.2 | 0 |
| feedback_cycle_constant | 320 | 1 | 1 | 0 | 0 | 1 | — | 0 | 0 |
| feedback_cycle_constant | 640 | 1 | 1 | 0 | 0 | 1 | — | 0 | 0 |
| feedback_cycle_constant | 1000 | 1 | 1 | 0 | 0 | 1 | — | 0 | 0 |

#### exp1_seed_scaling

12 个条件，72 行，新增计算和写出耗时 28.3 秒。 [原表](exp1_synthetic/exp1_seed_scaling.csv)

| Regime | Runs | Edge_F1 | Recall | SHD | Lag_MAE | Cycle_Recall | Synergy_F1 | Empirical_FDR | False_Synergy_Groups |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| nonlinear_lag | 4 | 1 | 1 | 0 | 0 | — | — | 0 | 0 |
| nonlinear_lag | 8 | 1 | 1 | 0 | 0 | — | — | 0 | 0 |
| nonlinear_lag | 12 | 1 | 1 | 0 | 0 | — | — | 0 | 0 |
| xor_synergy | 4 | 0 | 0 | 2 | — | — | 1 | 0 | 0 |
| xor_synergy | 8 | 0 | 0 | 2 | — | — | 1 | 0 | 0 |
| xor_synergy | 12 | 0 | 0 | 2 | — | — | 1 | 0 | 0 |
| redundancy_confound | 4 | 0.88889 | 1 | 1 | 0 | — | — | 0.2 | 0 |
| redundancy_confound | 8 | 0.88889 | 1 | 1 | 0 | — | — | 0.2 | 0 |
| redundancy_confound | 12 | 0.88889 | 1 | 1 | 0 | — | 0 | 0.2 | 1 |
| feedback_cycle_constant | 4 | 1 | 1 | 0 | 0 | 1 | — | 0 | 0 |
| feedback_cycle_constant | 8 | 1 | 1 | 0 | 0 | 1 | — | 0 | 0 |
| feedback_cycle_constant | 12 | 1 | 1 | 0 | 0 | 1 | — | 0 | 0 |

#### exp1_noise_sweep

12 个条件，72 行，新增计算和写出耗时 30.5 秒。 [原表](exp1_synthetic/exp1_noise_sweep.csv)

| Regime | Noise_Scale | Edge_F1 | Recall | SHD | Lag_MAE | Cycle_Recall | Synergy_F1 | Empirical_FDR | False_Synergy_Groups |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| nonlinear_lag | 0.5 | 1 | 1 | 0 | 0 | — | — | 0 | 0 |
| nonlinear_lag | 1 | 1 | 1 | 0 | 0 | — | — | 0 | 0 |
| nonlinear_lag | 2 | 1 | 1 | 0 | 0 | — | — | 0 | 0 |
| xor_synergy | 0.5 | 0 | 0 | 2 | — | — | 1 | 0 | 0 |
| xor_synergy | 1 | 0 | 0 | 2 | — | — | 1 | 0 | 0 |
| xor_synergy | 2 | 0 | 0 | 2 | — | — | 1 | 0 | 0 |
| redundancy_confound | 0.5 | 0.88889 | 1 | 1 | 0 | — | 0 | 0.2 | 2 |
| redundancy_confound | 1 | 0.88889 | 1 | 1 | 0 | — | — | 0.2 | 0 |
| redundancy_confound | 2 | 0.88889 | 1 | 1 | 0 | — | — | 0.2 | 0 |
| feedback_cycle_constant | 0.5 | 1 | 1 | 0 | 0 | 1 | — | 0 | 0 |
| feedback_cycle_constant | 1 | 1 | 1 | 0 | 0 | 1 | — | 0 | 0 |
| feedback_cycle_constant | 2 | 1 | 1 | 0 | 0 | 1 | — | 0 | 0 |

#### exp1_spurious_edge_stress

8 个条件，24 行，新增计算和写出耗时 4.6 秒。 [原表](exp1_synthetic/exp1_spurious_edge_stress.csv)

| Regime | Spurious_Ratio | Candidate_False_Edges | Edge_F1 | Recall | SHD | Lag_MAE | Cycle_Recall | Synergy_F1 | Empirical_FDR | False_Synergy_Groups |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| nonlinear_lag | 0 | 0 | 1 | 1 | 0 | 0 | — | — | 0 | 0 |
| nonlinear_lag | 0.25 | 3 | 1 | 1 | 0 | 0 | — | — | 0 | 0 |
| nonlinear_lag | 0.5 | 5 | 1 | 1 | 0 | 0 | — | — | 0 | 0 |
| nonlinear_lag | 1 | 10 | 1 | 1 | 0 | 0 | — | — | 0 | 0 |
| feedback_cycle_constant | 0 | 0 | 1 | 1 | 0 | 0 | 1 | — | 0 | 0 |
| feedback_cycle_constant | 0.25 | 3 | 1 | 1 | 0 | 0 | 1 | — | 0 | 0 |
| feedback_cycle_constant | 0.5 | 5 | 1 | 1 | 0 | 0 | 1 | — | 0 | 0 |
| feedback_cycle_constant | 1 | 10 | 1 | 1 | 0 | 0 | 1 | — | 0 | 0 |

## Exp 2 独立留出预测

NRMSE 越低越好。下表按目标和窗口逐项比较；保留并列最优。Predictive_Gain_over_AR 是程序报告的相对 AR 改善。单图批次无法估计跨 LLM 稳定性。

[单步](exp2_forecasting/exp2_forecasting_comparison.csv) · [多步](exp2_forecasting/exp2_multi_horizon_forecast.csv) · [配对检验](exp2_forecasting/exp2_paired_seed_errors.csv) · [噪声敏感性](exp2_forecasting/exp2_noise_sweep.csv) · [留出曲线](exp2_forecasting/exp2_heldout_curves.parquet)

### 单步与多步

| Model | Target | Horizon | Window | v3 NRMSE | AR gain | 最佳对比 | 对比 NRMSE |
| --- | --- | --- | --- | --- | --- | --- | --- |
| covasim | active_infectious_load | 1 | all | 0.062797 | 0.29135 | dynotears | 0.052109 |
| covasim | active_infectious_load | 1 | burst_regime | 0.070961 | 0.26293 | dynotears | 0.059241 |
| covasim | active_infectious_load | 2 | all | 0.081545 | 0.39124 | dynotears | 0.061206 |
| covasim | active_infectious_load | 2 | burst_regime | 0.093187 | 0.36906 | dynotears | 0.069077 |
| covasim | active_infectious_load | 4 | all | 0.11889 | 0.45668 | dynotears | 0.081159 |
| covasim | active_infectious_load | 4 | burst_regime | 0.13678 | 0.43856 | dynotears | 0.089763 |
| covasim | active_infectious_load | 8 | all | 0.2024 | 0.51354 | clstm | 0.16176 |
| covasim | active_infectious_load | 8 | burst_regime | 0.23333 | 0.49372 | clstm | 0.17867 |
| covasim | daily_new_infections | 1 | all | 0.3918 | 0.12048 | stage1_unfiltered | 0.39542 |
| covasim | daily_new_infections | 1 | burst_regime | 0.46195 | 0.11965 | stage1_unfiltered | 0.46633 |
| covasim | daily_new_infections | 2 | all | 0.40018 | 0.13645 | llm_cot | 0.40084 |
| covasim | daily_new_infections | 2 | burst_regime | 0.47098 | 0.13281 | llm_cot | 0.47188 |
| covasim | daily_new_infections | 4 | all | 0.41193 | 0.20788 | clstm | 0.4121 |
| covasim | daily_new_infections | 4 | burst_regime | 0.48304 | 0.20386 | clstm | 0.48167 |
| covasim | daily_new_infections | 8 | all | 0.43415 | 0.37851 | clstm | 0.4304 |
| covasim | daily_new_infections | 8 | burst_regime | 0.50513 | 0.37273 | clstm | 0.49706 |
| fish | cluster_count | 1 | all | 0.043113 | 0 | stage1_unfiltered | 0.042902 |
| fish | cluster_count | 1 | burst_regime | 0.04061 | 0 | llm_pairwise | 0.040501 |
| fish | cluster_count | 2 | all | 0.050829 | 0 | llm_pairwise | 0.050464 |
| fish | cluster_count | 2 | burst_regime | 0.047807 | 0 | llm_pairwise | 0.047525 |
| fish | cluster_count | 4 | all | 0.063602 | 0 | llm_pairwise | 0.062753 |
| fish | cluster_count | 4 | burst_regime | 0.060157 | 0 | llm_pairwise | 0.059239 |
| fish | cluster_count | 8 | all | 0.083883 | 0 | llm_pairwise | 0.081801 |
| fish | cluster_count | 8 | burst_regime | 0.080885 | 0 | llm_pairwise | 0.078238 |
| fish | global_polarization | 1 | all | 0.049125 | 0 | llm_pairwise | 0.047026 |
| fish | global_polarization | 1 | burst_regime | 0.062627 | 0 | llm_pairwise | 0.059721 |
| fish | global_polarization | 2 | all | 0.064147 | 0 | llm_pairwise | 0.061138 |
| fish | global_polarization | 2 | burst_regime | 0.08456 | 0 | llm_pairwise | 0.080267 |
| fish | global_polarization | 4 | all | 0.096801 | 0 | llm_pairwise | 0.0919 |
| fish | global_polarization | 4 | burst_regime | 0.13233 | 0 | llm_pairwise | 0.12429 |
| fish | global_polarization | 8 | all | 0.16675 | 0 | llm_pairwise | 0.15666 |
| fish | global_polarization | 8 | burst_regime | 0.23984 | 0 | llm_pairwise | 0.21721 |
| fish | startled_fraction | 1 | all | 0.10939 | 0.028448 | pcmci_plus | 0.092341 |
| fish | startled_fraction | 1 | burst_regime | 0.11188 | 0.013199 | pcmci_plus | 0.092265 |
| fish | startled_fraction | 2 | all | 0.15924 | 0.042857 | pcmci_plus | 0.13014 |
| fish | startled_fraction | 2 | burst_regime | 0.16801 | 0.020016 | pcmci_plus | 0.13279 |
| fish | startled_fraction | 4 | all | 0.25586 | 0.057642 | pcmci_plus | 0.20395 |
| fish | startled_fraction | 4 | burst_regime | 0.29381 | 0.038467 | pcmci_plus | 0.2266 |
| fish | startled_fraction | 8 | all | 0.46978 | 0.090817 | pcmci_plus | 0.39327 |
| fish | startled_fraction | 8 | burst_regime | 0.60067 | 0.13295 | pcmci_plus | 0.51088 |

### 单步各方法与消融

#### all

| Model | Target | ablation_no_fdr | ablation_no_joint_synergy | ablation_no_meso | ablation_upward_only | clstm | dynotears | llm_cot | llm_pairwise | pcmci_plus | proposed | stage1_plus_pcmci | stage1_plus_var | stage1_unfiltered | var_granger |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| covasim | active_infectious_load | 0.062297 | 0.063699 | 0.062803 | 0.066644 | 0.054249 | 0.052109 | 0.067643 | 0.065037 | 0.054138 | 0.062797 | 0.061639 | 0.075358 | 0.067653 | 0.05416 |
| covasim | daily_new_infections | 0.38462 | 0.39175 | 0.39955 | 0.4047 | 0.39929 | 0.41777 | 0.39552 | 0.40234 | 0.41777 | 0.3918 | 0.41777 | 0.41777 | 0.39542 | 0.41412 |
| fish | cluster_count | 0.043113 | 0.043113 | 0.043113 | 0.043113 | 0.043134 | 0.043113 | 0.043084 | 0.04292 | 0.043113 | 0.043113 | 0.043113 | 0.043113 | 0.042902 | 0.043113 |
| fish | global_polarization | 0.049125 | 0.049125 | 0.049125 | 0.049125 | 0.048868 | 0.049125 | 0.049053 | 0.047026 | 0.048937 | 0.049125 | 0.048795 | 0.048846 | 0.048736 | 0.048567 |
| fish | startled_fraction | 0.10852 | 0.10938 | 0.10939 | 0.11039 | 0.094196 | 0.10431 | 0.10446 | 0.10337 | 0.092341 | 0.10939 | 0.10947 | 0.10874 | 0.10814 | 0.094196 |

#### burst_regime

| Model | Target | ablation_no_fdr | ablation_no_joint_synergy | ablation_no_meso | ablation_upward_only | clstm | dynotears | llm_cot | llm_pairwise | pcmci_plus | proposed | stage1_plus_pcmci | stage1_plus_var | stage1_unfiltered | var_granger |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| covasim | active_infectious_load | 0.070664 | 0.071677 | 0.070968 | 0.074686 | 0.061698 | 0.059241 | 0.075586 | 0.073492 | 0.061273 | 0.070961 | 0.070041 | 0.083683 | 0.07651 | 0.061618 |
| covasim | daily_new_infections | 0.45369 | 0.46187 | 0.47131 | 0.47581 | 0.46956 | 0.49234 | 0.46673 | 0.47168 | 0.49234 | 0.46195 | 0.49234 | 0.49234 | 0.46633 | 0.48837 |
| fish | cluster_count | 0.04061 | 0.04061 | 0.04061 | 0.04061 | 0.04068 | 0.04061 | 0.040539 | 0.040501 | 0.04061 | 0.04061 | 0.04061 | 0.04061 | 0.040541 | 0.04061 |
| fish | global_polarization | 0.062627 | 0.062627 | 0.062627 | 0.062627 | 0.061804 | 0.062627 | 0.062508 | 0.059721 | 0.062326 | 0.062627 | 0.062026 | 0.062085 | 0.061946 | 0.061617 |
| fish | startled_fraction | 0.11243 | 0.11186 | 0.11186 | 0.11197 | 0.094592 | 0.1053 | 0.10625 | 0.10716 | 0.092265 | 0.11188 | 0.11195 | 0.1125 | 0.11246 | 0.094592 |

### 多步消融

| Model | Target | Horizon | Window | ablation_no_fdr | ablation_no_joint_synergy | ablation_no_meso | ablation_upward_only | proposed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| covasim | active_infectious_load | 1 | all | 0.062297 | 0.063699 | 0.062803 | 0.066644 | 0.062797 |
| covasim | active_infectious_load | 1 | burst_regime | 0.070664 | 0.071677 | 0.070968 | 0.074686 | 0.070961 |
| covasim | active_infectious_load | 2 | all | 0.079303 | 0.082445 | 0.081534 | 0.088432 | 0.081545 |
| covasim | active_infectious_load | 2 | burst_regime | 0.090935 | 0.093843 | 0.09319 | 0.10019 | 0.093187 |
| covasim | active_infectious_load | 4 | all | 0.11277 | 0.11981 | 0.11867 | 0.13511 | 0.11889 |
| covasim | active_infectious_load | 4 | burst_regime | 0.13002 | 0.13767 | 0.13654 | 0.15439 | 0.13678 |
| covasim | active_infectious_load | 8 | all | 0.19392 | 0.20306 | 0.20212 | 0.25082 | 0.2024 |
| covasim | active_infectious_load | 8 | burst_regime | 0.22401 | 0.23427 | 0.23306 | 0.28607 | 0.23333 |
| covasim | daily_new_infections | 1 | all | 0.38462 | 0.39175 | 0.39955 | 0.4047 | 0.3918 |
| covasim | daily_new_infections | 1 | burst_regime | 0.45369 | 0.46187 | 0.47131 | 0.47581 | 0.46195 |
| covasim | daily_new_infections | 2 | all | 0.3946 | 0.40027 | 0.40578 | 0.41717 | 0.40018 |
| covasim | daily_new_infections | 2 | burst_regime | 0.46445 | 0.47108 | 0.4776 | 0.48903 | 0.47098 |
| covasim | daily_new_infections | 4 | all | 0.41157 | 0.41196 | 0.41441 | 0.4362 | 0.41193 |
| covasim | daily_new_infections | 4 | burst_regime | 0.48305 | 0.48316 | 0.48614 | 0.50842 | 0.48304 |
| covasim | daily_new_infections | 8 | all | 0.43298 | 0.43385 | 0.43552 | 0.4875 | 0.43415 |
| covasim | daily_new_infections | 8 | burst_regime | 0.50389 | 0.50483 | 0.50672 | 0.55922 | 0.50513 |
| fish | cluster_count | 1 | all | 0.043113 | 0.043113 | 0.043113 | 0.043113 | 0.043113 |
| fish | cluster_count | 1 | burst_regime | 0.04061 | 0.04061 | 0.04061 | 0.04061 | 0.04061 |
| fish | cluster_count | 2 | all | 0.050829 | 0.050829 | 0.050829 | 0.050829 | 0.050829 |
| fish | cluster_count | 2 | burst_regime | 0.047807 | 0.047807 | 0.047807 | 0.047807 | 0.047807 |
| fish | cluster_count | 4 | all | 0.063602 | 0.063602 | 0.063602 | 0.063602 | 0.063602 |
| fish | cluster_count | 4 | burst_regime | 0.060157 | 0.060157 | 0.060157 | 0.060157 | 0.060157 |
| fish | cluster_count | 8 | all | 0.083883 | 0.083883 | 0.083883 | 0.083883 | 0.083883 |
| fish | cluster_count | 8 | burst_regime | 0.080885 | 0.080885 | 0.080885 | 0.080885 | 0.080885 |
| fish | global_polarization | 1 | all | 0.049125 | 0.049125 | 0.049125 | 0.049125 | 0.049125 |
| fish | global_polarization | 1 | burst_regime | 0.062627 | 0.062627 | 0.062627 | 0.062627 | 0.062627 |
| fish | global_polarization | 2 | all | 0.064147 | 0.064147 | 0.064147 | 0.064147 | 0.064147 |
| fish | global_polarization | 2 | burst_regime | 0.08456 | 0.08456 | 0.08456 | 0.08456 | 0.08456 |
| fish | global_polarization | 4 | all | 0.096801 | 0.096801 | 0.096801 | 0.096801 | 0.096801 |
| fish | global_polarization | 4 | burst_regime | 0.13233 | 0.13233 | 0.13233 | 0.13233 | 0.13233 |
| fish | global_polarization | 8 | all | 0.16675 | 0.16675 | 0.16675 | 0.16675 | 0.16675 |
| fish | global_polarization | 8 | burst_regime | 0.23984 | 0.23984 | 0.23984 | 0.23984 | 0.23984 |
| fish | startled_fraction | 1 | all | 0.10852 | 0.10938 | 0.10939 | 0.11039 | 0.10939 |
| fish | startled_fraction | 1 | burst_regime | 0.11243 | 0.11186 | 0.11186 | 0.11197 | 0.11188 |
| fish | startled_fraction | 2 | all | 0.15757 | 0.15924 | 0.15925 | 0.16117 | 0.15924 |
| fish | startled_fraction | 2 | burst_regime | 0.16983 | 0.16796 | 0.16795 | 0.16798 | 0.16801 |
| fish | startled_fraction | 4 | all | 0.25292 | 0.25581 | 0.25587 | 0.25853 | 0.25586 |
| fish | startled_fraction | 4 | burst_regime | 0.29495 | 0.29351 | 0.29354 | 0.29273 | 0.29381 |
| fish | startled_fraction | 8 | all | 0.46212 | 0.46995 | 0.46977 | 0.47105 | 0.46978 |
| fish | startled_fraction | 8 | burst_regime | 0.58655 | 0.59903 | 0.59875 | 0.59797 | 0.60067 |

### 跨种子配对统计

按目标、预测步长、窗口及比较方法去重后，520 项比较中 520 项有 BY 校正值，44 项达到 q ≤ 0.05。每条独立留出轨迹作为配对单位，效应方向见原表 delta_nrmse。

| Model | Target | Horizon | Window | Method | Mean_delta_NRMSE | Paired_Seeds | p | BY_q |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| covasim | active_infectious_load | 2 | all | ablation_upward_only | 0.0068874 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 2 | all | clstm | -0.01534 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 2 | all | dynotears | -0.020247 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 2 | all | llm_cot | 0.0079693 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 2 | all | pcmci_plus | -0.016032 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 2 | all | stage1_plus_var | 0.024139 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 2 | all | var_granger | -0.015669 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 2 | burst_regime | ablation_upward_only | 0.0071114 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 2 | burst_regime | clstm | -0.018424 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 2 | burst_regime | dynotears | -0.024039 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 2 | burst_regime | llm_cot | 0.0080173 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 2 | burst_regime | pcmci_plus | -0.019289 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 2 | burst_regime | stage1_plus_var | 0.025829 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 2 | burst_regime | var_granger | -0.018656 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 4 | all | ablation_no_fdr | -0.005888 | 8 | 0.0078125 | 0.040373 |
| covasim | active_infectious_load | 4 | all | ablation_upward_only | 0.016396 | 8 | 0.0078125 | 0.040373 |
| covasim | active_infectious_load | 4 | all | clstm | -0.032554 | 8 | 0.0078125 | 0.040373 |
| covasim | active_infectious_load | 4 | all | dynotears | -0.03741 | 8 | 0.0078125 | 0.040373 |
| covasim | active_infectious_load | 4 | all | pcmci_plus | -0.032911 | 8 | 0.0078125 | 0.040373 |
| covasim | active_infectious_load | 4 | all | stage1_plus_pcmci | -0.022522 | 8 | 0.0078125 | 0.040373 |
| covasim | active_infectious_load | 4 | all | stage1_plus_var | 0.044584 | 8 | 0.0078125 | 0.040373 |
| covasim | active_infectious_load | 4 | all | var_granger | -0.032739 | 8 | 0.0078125 | 0.040373 |
| covasim | active_infectious_load | 4 | burst_regime | ablation_upward_only | 0.018194 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 4 | burst_regime | clstm | -0.041575 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 4 | burst_regime | dynotears | -0.046832 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 4 | burst_regime | pcmci_plus | -0.041551 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 4 | burst_regime | stage1_plus_pcmci | -0.025472 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 4 | burst_regime | stage1_plus_var | 0.0489 | 8 | 0.0078125 | 0.04614 |
| covasim | active_infectious_load | 4 | burst_regime | var_granger | -0.041307 | 8 | 0.0078125 | 0.04614 |
| fish | startled_fraction | 1 | all | ablation_upward_only | 0.00099901 | 8 | 0.0078125 | 0.04614 |
| fish | startled_fraction | 1 | all | clstm | -0.015189 | 8 | 0.0078125 | 0.04614 |
| fish | startled_fraction | 1 | all | dynotears | -0.0050857 | 8 | 0.0078125 | 0.04614 |
| fish | startled_fraction | 1 | all | llm_cot | -0.004936 | 8 | 0.0078125 | 0.04614 |
| fish | startled_fraction | 1 | all | llm_pairwise | -0.0060332 | 8 | 0.0078125 | 0.04614 |
| fish | startled_fraction | 1 | all | pcmci_plus | -0.017045 | 8 | 0.0078125 | 0.04614 |
| fish | startled_fraction | 1 | all | var_granger | -0.015189 | 8 | 0.0078125 | 0.04614 |
| fish | startled_fraction | 2 | all | ablation_upward_only | 0.0019073 | 8 | 0.0078125 | 0.040373 |
| fish | startled_fraction | 2 | all | clstm | -0.027759 | 8 | 0.0078125 | 0.040373 |
| fish | startled_fraction | 2 | all | dynotears | -0.0083968 | 8 | 0.0078125 | 0.040373 |
| fish | startled_fraction | 2 | all | llm_cot | -0.0046869 | 8 | 0.0078125 | 0.040373 |
| fish | startled_fraction | 2 | all | llm_pairwise | -0.006721 | 8 | 0.0078125 | 0.040373 |
| fish | startled_fraction | 2 | all | pcmci_plus | -0.029098 | 8 | 0.0078125 | 0.040373 |
| fish | startled_fraction | 2 | all | stage1_plus_pcmci | 0.00035354 | 8 | 0.0078125 | 0.040373 |
| fish | startled_fraction | 2 | all | var_granger | -0.027759 | 8 | 0.0078125 | 0.040373 |

噪声副表含 1680 行，倍率为 0.5, 1.0, 2.0。

## Exp 3 机制证据

[证据漏斗](exp3_mechanisms/exp3_evidence_funnel.csv) · [逐候选审计](exp3_mechanisms/exp3_all_candidate_evidence.json) · [跨尺度通路](exp3_mechanisms/exp3_cross_scale_paths.json) · [BH/BY 敏感性](exp3_mechanisms/exp3_sensitivity.csv) · [交互图](exp3_mechanisms/protocol_v3_graphs.html)

| model | candidate_edges | executed_ok | m1_admitted | tested_single_edges | accepted_external_edges | accepted_self_memory | joint_predictive_groups | synergistic_groups | frozen_triangles | direct_plus_mediated | mediated_compatible |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fish | 109 | 29 | 29 | 95 | 20 | 28 | 18 | 1 | 88 | 1 | 0 |
| covasim | 148 | 30 | 18 | 63 | 46 | 18 | 16 | 0 | 51 | 0 | 0 |

### Fish 0

20 条外部边，其中 15 条跨尺度，另有 28 条自记忆边。 [正式图](graphs_and_audits/fish/final_causal_graph.json) · [统计审计](graphs_and_audits/fish/final_causal_graph_audit/v3_evidence.json)

| Source | Target | 主滞后 | 相对增益 | p | BH q | BY q |
| --- | --- | --- | --- | --- | --- | --- |
| fish_nn_shark_dist | startled_fraction | 3 | 0.020932 | 0.0042 | 0.024937 | 0.12809 |
| mean_remaining_startled | startled_fraction | 1 | 0.12624 | 0.0001 | 0.00095 | 0.0048795 |
| fish_nn_fish_dist | fish_alarm_contact_degree | 1 | 0.035514 | 0.0001 | 0.00095 | 0.0048795 |
| fish_direct_startle | fish_social_startle | 1 | 0.15138 | 0.0001 | 0.00095 | 0.0048795 |
| mean_remaining_startled | fish_social_startle | 1 | 0.033003 | 0.0002 | 0.0017273 | 0.0088719 |
| startled_fraction | fish_social_startle | 3 | 0.1603 | 0.0001 | 0.00095 | 0.0048795 |
| fish_nn_fish_dist | spatial_comp_size | 1 | 0.057077 | 0.0001 | 0.00095 | 0.0048795 |
| spatial_comp_polarization | spatial_comp_size | 4 | 0.021372 | 0.0051 | 0.0285 | 0.14639 |
| fish_knn_alignment | spatial_comp_polarization | 1 | 0.12239 | 0.0001 | 0.00095 | 0.0048795 |
| fish_social_startle | spatial_comp_polarization | 2 | 0.096293 | 0.0001 | 0.00095 | 0.0048795 |
| fish_social_startle | spatial_comp_elongation | 4 | 0.026038 | 0.0017 | 0.013458 | 0.069127 |
| startled_fraction | spatial_comp_elongation | 3 | 0.024514 | 0.0023 | 0.016808 | 0.08633 |
| fish_nn_shark_dist | spatial_comp_pair_continuity | 3 | 0.018782 | 0.003 | 0.020357 | 0.10456 |
| spatial_comp_polarization | spatial_comp_pair_continuity | 1 | 0.032461 | 0.0001 | 0.00095 | 0.0048795 |
| startled_fraction | spatial_comp_pair_continuity | 4 | 0.019087 | 0.0101 | 0.0494 | 0.25374 |
| spatial_comp_shark_centroid_dist | global_position_elongation | 1 | 0.020297 | 0.0104 | 0.0494 | 0.25374 |
| fish_nn_fish_dist | singleton_comp_fraction | 1 | 0.071252 | 0.0001 | 0.00095 | 0.0048795 |
| spatial_comp_size | singleton_comp_fraction | 1 | 0.019825 | 0.0067 | 0.035361 | 0.18163 |
| spatial_comp_spacing_cv | singleton_comp_fraction | 1 | 0.02711 | 0.0001 | 0.00095 | 0.0048795 |
| alarm_contact_comp_size | alarm_contact_rate | 3 | 0.032963 | 0.0042 | 0.024937 | 0.12809 |

#### 联合组

| Sources | Target | 主滞后 | 联合 p | 联合 BH q | 协同 p | 协同 BH q | 协同 BY q | 协同 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fish_nn_shark_dist + mean_remaining_startled | startled_fraction | 1 / 1 | 0.0001 | 0.00454 | 1 | 1 | 1 | False |
| mean_remaining_startled + spatial_comp_shark_centroid_dist | startled_fraction | 1 / 2 | 0.0008 | 0.025943 | 1 | 1 | 1 | False |
| alarm_contact_comp_size + fish_direct_startle | fish_social_startle | 3 / 1 | 0.0008 | 0.025943 | 1 | 1 | 1 | False |
| fish_direct_startle + mean_remaining_startled | fish_social_startle | 1 / 2 | 0.0001 | 0.00454 | 1 | 1 | 1 | False |
| fish_direct_startle + startled_fraction | fish_social_startle | 1 / 1 | 0.0001 | 0.00454 | 1 | 1 | 1 | False |
| mean_remaining_startled + startled_fraction | fish_social_startle | 2 / 3 | 0.0001 | 0.00454 | 1 | 1 | 1 | False |
| fish_nn_shark_dist + global_rms_radius | spatial_comp_pair_continuity | 2 / 3 | 0.0001 | 0.00454 | 1 | 1 | 1 | False |
| fish_nn_shark_dist + spatial_comp_shark_centroid_dist | spatial_comp_pair_continuity | 2 / 4 | 0.0001 | 0.00454 | 0.9999 | 1 | 1 | False |
| fish_nn_shark_dist + startled_fraction | spatial_comp_pair_continuity | 3 / 4 | 0.0018 | 0.0454 | 1 | 1 | 1 | False |
| global_polarization + spatial_comp_polarization | spatial_comp_pair_continuity | 4 / 1 | 0.0019 | 0.0454 | 0.8818 | 1 | 1 | False |
| global_polarization + startled_fraction | spatial_comp_pair_continuity | 4 / 4 | 0.0001 | 0.00454 | 0.9603 | 1 | 1 | False |
| global_rms_radius + spatial_comp_shark_centroid_dist | spatial_comp_pair_continuity | 3 / 4 | 0.0001 | 0.00454 | 0.9996 | 1 | 1 | False |
| global_rms_radius + startled_fraction | spatial_comp_pair_continuity | 3 / 4 | 0.0016 | 0.0454 | 1 | 1 | 1 | False |
| spatial_comp_shark_centroid_dist + startled_fraction | spatial_comp_pair_continuity | 2 / 4 | 0.0018 | 0.0454 | 1 | 1 | 1 | False |
| fish_nn_shark_dist + spatial_comp_shark_centroid_dist | global_position_elongation | 1 / 1 | 0.0001 | 0.00454 | 1 | 1 | 1 | False |
| fish_nn_fish_dist + spatial_comp_size | singleton_comp_fraction | 1 / 1 | 0.0001 | 0.00454 | 0.0004 | 0.015133 | 0.10134 | True |
| fish_nn_fish_dist + spatial_comp_spacing_cv | singleton_comp_fraction | 1 / 3 | 0.0002 | 0.0082545 | 0.0475 | 0.45883 | 1 | False |
| fish_nn_shark_dist + spatial_comp_size | singleton_comp_fraction | 3 / 1 | 0.0009 | 0.02724 | 0.9997 | 1 | 1 | False |

#### 三角通路判别

upstream_not_supported 81 · chain_outside_history 4 · inconclusive 2 · direct_plus_mediated 1。

- `fish_nn_fish_dist → spatial_comp_size → singleton_comp_fraction`，状态 `direct_plus_mediated`。链条滞后 [1, 1]，控制中介后的相对增益 7.7504%，p=0.0001，BH q=0.0088，BY q=0.050605。

#### 未获支持的语义假说示例

以下保留程序的筛选结论。源文件名使用 falsified，证据含义是在当前协议和样本中未获支持。

- `fish_knn_alignment → global_polarization`，语义置信度 0.86，相对增益 0.018286，p=0.0795，BH q=0.3021。原语义理由为 局部近邻方向跟随不断把一致朝向扩散到更大范围，使全群平均朝向的合成长度提高。
- `spatial_comp_elongation → global_position_elongation`，语义置信度 0.86，相对增益 -0.0010124，p=1，BH q=1。原语义理由为 多个空间分量沿相近方向被拉长时，其局部伸长会累积成全群位置包络的整体伸长。
- `spatial_comp_polarization → global_polarization`，语义置信度 0.84，相对增益 0.0055157，p=0.8739，BH q=1。原语义理由为 各空间分量内部朝向越一致，若分量间方向不完全抵消，全群平均单位朝向合成长度越高。
- `alarm_contact_comp_social_yield → social_startle_share`，语义置信度 0.84，相对增益 0.0067458，p=0.8584，BH q=1。原语义理由为 接触分量内社会性受惊产出越高，表示报警接触更有效地转化为社会性受惊，从而提高全局社会性受惊占比。

### Covasim 0

46 条外部边，其中 27 条跨尺度，另有 18 条自记忆边。 [正式图](graphs_and_audits/covasim/final_causal_graph.json) · [统计审计](graphs_and_audits/covasim/final_causal_graph_audit/v3_evidence.json)

| Source | Target | 主滞后 | 相对增益 | p | BH q | BY q |
| --- | --- | --- | --- | --- | --- | --- |
| active_infectious_load | daily_new_infections | 1 | 0.040456 | 0.016 | 0.0252 | 0.11915 |
| macro_cumulative_infection_fraction | daily_new_infections | 2 | 0.043549 | 0.0142 | 0.02485 | 0.1175 |
| macro_known_contact_quarantine_share | daily_new_infections | 3 | 0.046756 | 0.0083 | 0.016341 | 0.077263 |
| meso_all_layer_component_infectious_fraction | daily_new_infections | 1 | 0.058883 | 0.0029 | 0.006525 | 0.030852 |
| meso_community_infectious_fraction | daily_new_infections | 1 | 0.044937 | 0.0226 | 0.03164 | 0.1496 |
| meso_household_infectious_fraction | daily_new_infections | 4 | 0.045421 | 0.0134 | 0.02412 | 0.11405 |
| meso_workplace_infectious_fraction | daily_new_infections | 1 | 0.047951 | 0.016 | 0.0252 | 0.11915 |
| micro_infectious_contact_exposure | daily_new_infections | 1 | 0.052245 | 0.0174 | 0.026079 | 0.12331 |
| daily_new_infections | active_infectious_load | 4 | 0.28307 | 0.0001 | 0.000315 | 0.0014894 |
| macro_cumulative_infection_fraction | active_infectious_load | 1 | 0.12587 | 0.0001 | 0.000315 | 0.0014894 |
| macro_known_contact_quarantine_share | active_infectious_load | 2 | 0.08645 | 0.0001 | 0.000315 | 0.0014894 |
| macro_quarantine_coverage | active_infectious_load | 4 | 0.07488 | 0.0001 | 0.000315 | 0.0014894 |
| meso_household_new_infection_count | active_infectious_load | 4 | 0.1474 | 0.0001 | 0.000315 | 0.0014894 |
| micro_new_infection_indicator | active_infectious_load | 4 | 0.28384 | 0.0001 | 0.000315 | 0.0014894 |
| active_infectious_load | micro_infectious_contact_exposure | 1 | 0.13411 | 0.0001 | 0.000315 | 0.0014894 |
| macro_quarantine_coverage | micro_infectious_contact_exposure | 1 | 0.067001 | 0.0002 | 0.0006 | 0.002837 |
| micro_quarantined_indicator | micro_infectious_contact_exposure | 1 | 0.064647 | 0.0003 | 0.00082174 | 0.0038854 |
| active_infectious_load | micro_new_infection_indicator | 1 | 0.039794 | 0.0167 | 0.025661 | 0.12133 |
| macro_cumulative_infection_fraction | micro_new_infection_indicator | 2 | 0.04489 | 0.0105 | 0.019456 | 0.091993 |
| macro_known_contact_quarantine_share | micro_new_infection_indicator | 3 | 0.047729 | 0.0065 | 0.01321 | 0.062459 |
| meso_all_layer_component_infectious_fraction | micro_new_infection_indicator | 1 | 0.058913 | 0.0022 | 0.0051333 | 0.024272 |
| meso_community_infectious_fraction | micro_new_infection_indicator | 1 | 0.044144 | 0.0213 | 0.030498 | 0.1442 |
| meso_household_infectious_fraction | micro_new_infection_indicator | 4 | 0.048327 | 0.009 | 0.017182 | 0.08124 |
| meso_workplace_infectious_fraction | micro_new_infection_indicator | 1 | 0.048597 | 0.0146 | 0.024859 | 0.11754 |
| micro_infectious_contact_exposure | micro_new_infection_indicator | 1 | 0.052749 | 0.0178 | 0.026079 | 0.12331 |
| meso_household_infectious_fraction | micro_diagnosed_indicator | 1 | 0.097083 | 0.0001 | 0.000315 | 0.0014894 |
| micro_new_infection_indicator | micro_diagnosed_indicator | 4 | 0.061067 | 0.0001 | 0.000315 | 0.0014894 |
| meso_household_infectious_fraction | micro_quarantined_indicator | 1 | 0.095105 | 0.0001 | 0.000315 | 0.0014894 |
| meso_workplace_infectious_fraction | micro_quarantined_indicator | 1 | 0.14269 | 0.0001 | 0.000315 | 0.0014894 |
| micro_diagnosed_indicator | micro_quarantined_indicator | 4 | 0.069097 | 0.0001 | 0.000315 | 0.0014894 |
| micro_quarantined_indicator | micro_cumulative_secondary_infections | 1 | 0.029755 | 0.0152 | 0.0252 | 0.11915 |
| meso_community_infectious_fraction | meso_household_infectious_fraction | 1 | 0.1614 | 0.0001 | 0.000315 | 0.0014894 |
| meso_household_new_infection_count | meso_household_infectious_fraction | 3 | 0.12227 | 0.0001 | 0.000315 | 0.0014894 |
| meso_workplace_infectious_fraction | meso_household_infectious_fraction | 1 | 0.18053 | 0.0001 | 0.000315 | 0.0014894 |
| macro_cumulative_infection_fraction | meso_household_new_infection_count | 1 | 0.061002 | 0.0008 | 0.0019385 | 0.0091656 |
| meso_household_infectious_fraction | meso_household_new_infection_count | 4 | 0.062919 | 0.0045 | 0.0097759 | 0.046223 |
| micro_quarantined_indicator | meso_school_infectious_fraction | 4 | 0.056037 | 0.006 | 0.0126 | 0.059576 |
| micro_quarantined_indicator | meso_workplace_infectious_fraction | 1 | 0.056618 | 0.0004 | 0.001008 | 0.0047661 |
| micro_quarantined_indicator | meso_community_infectious_fraction | 4 | 0.06731 | 0.0001 | 0.000315 | 0.0014894 |
| meso_community_infectious_fraction | meso_all_layer_component_infectious_fraction | 1 | 0.16029 | 0.0001 | 0.000315 | 0.0014894 |
| meso_household_infectious_fraction | meso_all_layer_component_infectious_fraction | 1 | 0.093219 | 0.0001 | 0.000315 | 0.0014894 |
| meso_workplace_infectious_fraction | meso_all_layer_component_infectious_fraction | 1 | 0.15611 | 0.0001 | 0.000315 | 0.0014894 |
| micro_infectious_contact_exposure | meso_all_layer_component_infectious_fraction | 1 | 0.17231 | 0.0001 | 0.000315 | 0.0014894 |
| meso_all_layer_component_infectious_fraction | macro_cumulative_infection_fraction | 1 | 0.045274 | 0.0004 | 0.001008 | 0.0047661 |
| micro_diagnosed_indicator | macro_quarantine_coverage | 2 | 0.062673 | 0.0003 | 0.00082174 | 0.0038854 |
| micro_diagnosed_indicator | macro_known_contact_quarantine_share | 4 | 0.054142 | 0.024 | 0.03287 | 0.15542 |

#### 联合组

| Sources | Target | 主滞后 | 联合 p | 联合 BH q | 协同 p | 协同 BH q | 协同 BY q | 协同 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| macro_cumulative_infection_fraction + meso_all_layer_component_infectious_fraction | daily_new_infections | 3 / 1 | 0.0017 | 0.041771 | 0.054 | 0.33775 | 1 | False |
| macro_cumulative_infection_fraction + macro_known_contact_quarantine_share | active_infectious_load | 1 / 1 | 0.0004 | 0.011467 | 0.9568 | 1 | 1 | False |
| macro_cumulative_infection_fraction + macro_quarantine_coverage | active_infectious_load | 3 / 1 | 0.0004 | 0.011467 | 0.9937 | 1 | 1 | False |
| macro_known_contact_quarantine_share + macro_quarantine_coverage | active_infectious_load | 3 / 1 | 0.0001 | 0.0038222 | 0.9022 | 1 | 1 | False |
| active_infectious_load + macro_quarantine_coverage | micro_infectious_contact_exposure | 1 / 1 | 0.0002 | 0.00688 | 0.2729 | 0.96851 | 1 | False |
| active_infectious_load + micro_quarantined_indicator | micro_infectious_contact_exposure | 1 / 1 | 0.0001 | 0.0038222 | 0.4801 | 1 | 1 | False |
| macro_cumulative_infection_fraction + meso_all_layer_component_infectious_fraction | micro_new_infection_indicator | 3 / 1 | 0.0009 | 0.023815 | 0.2676 | 0.96851 | 1 | False |
| macro_cumulative_infection_fraction + meso_household_infectious_fraction | micro_new_infection_indicator | 3 / 1 | 0.002 | 0.043 | 0.3931 | 0.97378 | 1 | False |
| macro_cumulative_infection_fraction + micro_infectious_contact_exposure | micro_new_infection_indicator | 2 / 1 | 0.002 | 0.043 | 0.2965 | 0.96851 | 1 | False |
| meso_household_infectious_fraction + micro_diagnosed_indicator | micro_quarantined_indicator | 1 / 4 | 0.0001 | 0.0038222 | 0.0606 | 0.37226 | 1 | False |
| meso_workplace_infectious_fraction + micro_diagnosed_indicator | micro_quarantined_indicator | 3 / 4 | 0.0001 | 0.0038222 | 0.1113 | 0.57145 | 1 | False |
| meso_community_infectious_fraction + meso_household_infectious_fraction | meso_all_layer_component_infectious_fraction | 1 / 1 | 0.0001 | 0.0038222 | 0.8977 | 1 | 1 | False |
| meso_community_infectious_fraction + meso_workplace_infectious_fraction | meso_all_layer_component_infectious_fraction | 1 / 1 | 0.0001 | 0.0038222 | 0.9263 | 1 | 1 | False |
| meso_community_infectious_fraction + micro_infectious_contact_exposure | meso_all_layer_component_infectious_fraction | 1 / 1 | 0.0001 | 0.0038222 | 0.7559 | 1 | 1 | False |
| meso_household_infectious_fraction + micro_infectious_contact_exposure | meso_all_layer_component_infectious_fraction | 1 / 1 | 0.0001 | 0.0038222 | 0.9348 | 1 | 1 | False |
| meso_workplace_infectious_fraction + micro_infectious_contact_exposure | meso_all_layer_component_infectious_fraction | 1 / 1 | 0.0001 | 0.0038222 | 0.9921 | 1 | 1 | False |

#### 三角通路判别

inconclusive 20 · chain_outside_history 13 · upstream_not_supported 18。


#### 未获支持的语义假说示例

以下保留程序的筛选结论。源文件名使用 falsified，证据含义是在当前协议和样本中未获支持。

- `micro_quarantined_indicator → daily_new_infections`，语义置信度 0.84，相对增益 0.027034，p=0.1184，BH q=0.14918。原语义理由为 被隔离者减少社会接触，降低感染性者向他人传播的机会；隔离比例升高可能减少每日有来源新感染。
- `meso_school_infectious_fraction → daily_new_infections`，语义置信度 0.84，相对增益 -0.00013666，p=0.8536，BH q=0.9846。原语义理由为 学校分量活动性感染比例高意味着学校环境内感染源较多，学校接触可产生较多续发感染，可能增加城市每日新感染。
- `meso_school_infectious_fraction → micro_new_infection_indicator`，语义置信度 0.84，相对增益 -0.00023577，p=0.8712，BH q=0.9846。原语义理由为 学校样连通分量内活动性感染比例较高时，学生和教职员工在固定学校接触网络中遇到感染性同伴的机会增加，易感个体发生新感染的概率可能上升。
- `macro_quarantine_coverage → daily_new_infections`，语义置信度 0.8，相对增益 0.027679，p=0.116，BH q=0.14918。原语义理由为 隔离覆盖率提高减少感染者或密切接触者的社会混流，降低传播事件，从而可能减少每日新感染。

### 干预与归档范围

Covasim 干预转变分析状态为 `not_run`。Frozen design disables regime contrast; held-out runs are reserved for Exp 2. 归档复制保留了源 JSON 的历史绝对路径。启动正式复现以代码包内的冻结输入和新生成轨迹为准。本目录省略原始 trajectories、指标级 Parquet 和拟合时的中间序列。另行保留的 Exp 2 曲线是论文结果。

[配置与完整性清单](configs_and_provenance/MANIFEST_SHA256.json)
