# 被动固定摄像头朝向验收包

前置：在已安装当前签名构建的真机上打开只读朝向元数据；静置的相机无电动输出。
另备数字倾角仪或静态光学角度基准，同一轴和单调钟，观察者不使用应用结果作基准。
开发者/台架操作人必须有只读导出权限。完整硬件要求见 [总手册](physical-acceptance-runbook.md)。

- 自检：`aerospatial-device-kit selfcheck passive-camera`。若模型没有只读角度元数据，不解锁输出。
- 采集/判定：在私有 `camera` 目录导出真实的 `orientation.json`（可从
  [模板](../../Fixtures/passive-device-evidence-templates.json) 中的 `passive-camera` 项准备）
  和 `camera.log`。命令等待这两个本次导出，将主机收件时间与原始单调钟分开。
- 判定：同一静态姿态至少连续 30 秒、31 个独立样本、间隔最多 1 秒，绝对差 ≤5°；
  陈旧数据和输出事件均为零。时长和样本下限避免用快照替代持续有效性，
  角度限值是项目静态一致性界限，与电机性能无关。
- 失败诊断：`aerospatial-device-kit diagnose passive-camera --input ../bench/camera/staged --trust-store trusted-witnesses.json`。
- 完整打包：`aerospatial-device-kit bundle passive-camera --input ../bench/camera/staged --output ../bench/camera/evidence.zip --include-raw --device-info ../bench/camera/device.json`。

```sh
aerospatial-device-kit session passive-camera --commit "$REV" --source device-export --config ../bench/camera/receipt.json --output ../bench/camera/staged --trust-store trusted-witnesses.json --wait-seconds 300 --input observations=orientation.json --input trace=camera.log
```
