# 独立轨迹真值验收包

前置：民用手持或地面静态台架采集装置、经测量的参考定位仪或测量级 RTK/光学追踪器、
校准的共同参考钟、距离与坐标单位。操作员拥有两台设备的读/导出权限，
两者由不同数据源生成；不可用候选轨迹本身拟合参考路径。记录实际系统及仪器固件。

- 自检：`aerospatial-device-kit selfcheck field-track`。
- 采集：同一坐标标定和单调时钟导出 `candidate.json`、独立 `reference.json`、
  保留控制点的 `registration.json`；用 [真值模板](../../Fixtures/field-track-evidence-template.json)。
  不要改变仪器曝光和记录时戳，也不要把落盘时间当作测量时间。
- 判定：≥20 秒、≥100 个匹配、双方覆盖 ≥95%、最长间隔 ≤0.5 秒，参考移动 ≥1 m；
  合并时钟/配对误差 ≤5 ms。RMSE ≤0.10 m、p95 ≤0.15 m、最大绝对误差 ≤0.30 m；
  至少三个保留控制点，p95 ≤0.03 m。持续采样与留出校验分别约束代表性和配准误差。
- 失败诊断：`aerospatial-device-kit diagnose field-track --input ../bench/trajectory/staged --trust-store trusted-witnesses.json`。
- 完整打包：`aerospatial-device-kit bundle field-track --input ../bench/trajectory/staged --output ../bench/trajectory/evidence.zip --include-raw --device-info ../bench/trajectory/device.json`。

```sh
aerospatial-device-kit session field-track --commit "$REV" --source instrument-export --config ../bench/trajectory/receipt.json --output ../bench/trajectory/staged --trust-store trusted-witnesses.json --wait-seconds 1800 --input candidate=candidate.json --input reference=reference.json --input registration=registration.json
```
