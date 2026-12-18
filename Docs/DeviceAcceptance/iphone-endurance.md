# iPhone 长时间运行和持久恢复验收包

前置：支持应用当前部署目标的真实、开发授权 iPhone、同一候选提交的签名应用、
配对的 macOS/Xcode 开发环境、在同一参考钟上的独立事件观察和归档哈希记录。
需授权读取该应用的私有测试数据；不访问其他应用。以电池供电运行，不强行填满存储、
不删除个人数据，不忽略热预警。准备测试目录与精确系统/构建信息。
见 [真机采集应有原件](../Safety/DEVICE_TEST_READINESS.md#iphone-endurance-and-durable-recovery)。

- 自检：`aerospatial-device-kit selfcheck iphone-endurance --host-collector iphone`。
- 采集：在手机上开启会话录制和 **Local iPhone endurance evidence**。
  只从受保护的应用容器复制独立会话原始资源轨迹，不拷贝个人数据。
  如需安全获取单个已完成的精确原始文件，使用 Apple 记录的只读应用容器导出：

```sh
xcrun devicectl device copy from --device "$DEVICE_ID" --domain-type appDataContainer --domain-identifier "$BUNDLE_ID" --source "Library/Application Support/AeroSpatialEndurance/$RESOURCE_FILE" --destination "$PRIVATE_NEW_FILE"
```

使用 [Apple 的说明](https://developer.apple.com/cn/documentation/xcode/interacting-with-devices-using-the-command-line)
核对开发配对与可读域。`$RESOURCE_FILE` 必须是应用显示的 `resources-…jsonl`，输出文件
必须是本次私有目录中的新文件。不得把文件复制时间当成原始时钟。

重启会换用新的进程时间原点与计数。保留重启前、后的**原始文件**，不得拼接或改写，
使独立见证者为每个片段的首、中、末事件记录设备相对时戳、同一外部参考时戳和 ≤2 ms
不确定度。每个断点用实际两份轨迹 SHA、独立过程重启时戳、已提交检查点前后散列和
恢复记录绑定。只累计原始采样点之间的已观察新增记录，不给断点空档计数。

```sh
python -m aerospatial_tools.iphone_trace_bundle --clock-review ../bench/iphone/clock-review.json --output ../bench/iphone/originals.zip --observations-output ../bench/iphone/projected-observations.json ../bench/iphone/before.jsonl ../bench/iphone/after.jsonl
```

按 [iPhone 模板](../../Fixtures/passive-device-evidence-templates.json) 填写本次私有
`observations.json`，其中 `observations` 用该命令的实际投影数组、
`raw_log_sha256` 用它输出的归档哈希，`raw_log_format` 为它输出的实际格式。
独立保留片段原件以及实测后台返回、重启和存储准入拒绝的后台证据；
如未能安全观察真实存储拒绝，不以模拟事件替填。

- 判定：电池供电 ≥60 分钟、≥61 次采样、间隔 ≤90 秒、≥600 条不同持久记录，
  温控为 nominal/fair。测试前声明电量和 RSS 上限，最多 30 个百分点、4096 MiB；
  三类事件均在 30 秒内返回同一检查点、无重复/未提交发布。持续性与恢复检查
  分别验证稳定运行和故障时的持久数据一致性。
- 失败诊断：`aerospatial-device-kit diagnose iphone-endurance --input ../bench/iphone/staged --trust-store trusted-witnesses.json`。
- 完整打包：`aerospatial-device-kit bundle iphone-endurance --input ../bench/iphone/staged --output ../bench/iphone/evidence.zip --include-raw --device-info ../bench/iphone/device.json`。
- 同一入口等待本次导览归档和已审阅的观察文件，使用 [总手册](physical-acceptance-runbook.md) 的独立签名流程：

```sh
aerospatial-device-kit session iphone-endurance --commit "$REV" --source device-export --config ../bench/iphone/receipt.json --output ../bench/iphone/staged --trust-store trusted-witnesses.json --wait-seconds 6500 --input observations=observations.json --input trace=originals.zip
```
