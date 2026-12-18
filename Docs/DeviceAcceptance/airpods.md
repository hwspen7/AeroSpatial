# AirPods 姿态与重连验收包

前置：支持应用头部运动能力的 AirPods、真机 iPhone、蓝牙和应用授权，
独立角度参考与盲听记录者。同一主机单调钟，保持静止、舒适音量；使用签名测试构建。
实际设备与 iOS 版本填入设备信息文件。见 [总手册](physical-acceptance-runbook.md)。

- 自检：`aerospatial-device-kit selfcheck airpods`；实际设备配对和动作读数可见后再测。
- 采集：持续记录姿态，转存 `orientation.json` 和原始 `headset.log`；
  观察三次真实断连、静音、连回和新数据；盲听左右前后上下。
  [本地模板](../../Fixtures/passive-device-evidence-templates.json) 的 `airpods` 项用于填实测值。
- 判定：120 秒、至少 61 点、≤2 秒间隔、≤5°。至少三次重连，2 秒内静音、至少持续 1 秒，
  10 秒内只在新姿态后恢复，陈旧提示为零。六方向各至少三次，分别 ≥80%。
  分方向阈值防止方向平均掩盖垂直误判；断连门槛用于隔离陈旧提示。
- 失败诊断：`aerospatial-device-kit diagnose airpods --input ../bench/airpods/staged --trust-store trusted-witnesses.json`。
- 完整打包：`aerospatial-device-kit bundle airpods --input ../bench/airpods/staged --output ../bench/airpods/evidence.zip --include-raw --device-info ../bench/airpods/device.json`。

```sh
aerospatial-device-kit session airpods --commit "$REV" --source device-export --config ../bench/airpods/receipt.json --output ../bench/airpods/staged --trust-store trusted-witnesses.json --wait-seconds 1500 --input observations=orientation.json --input trace=headset.log
```
