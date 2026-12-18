# 真机验收手册

仅限有人看护的民用被动台架。移除 DJI 螺旋桨，保持飞行与物理输出禁用；不发送控制、
位置或转动指令。耳机以舒适音量验收；手机有热警告、正充电或容量过低时停止。
所有实机判定从 0 开始。仓库中的夹具、模拟器或签名格式测试不能改变实机结果。

## 建议顺序

| 顺序 | 验收包 | 设备和权限 | 预留时间 |
|---|---|---|---:|
| 先 | [固定摄像头朝向](passive-camera.md) | 被动元数据、独立数字倾角仪；读权限 | 5–10 分钟 |
| 再 | [AirPods 姿态和重连](airpods.md) | 真机 iPhone、兼容 AirPods、独立角度参考和盲听者；蓝牙权限 | 15–25 分钟 |
| 再 | [DJI 视频和遥测](video-reconnect.md) | 静止拆桨 DJI、兼容遥控器、签名 iPhone 应用、SDK 注册和读权限 | 15–30 分钟 |
| 再 | [独立轨迹真值](field-track.md) | 地面采集设备、独立光学测量或测量级 RTK、经测定公共时钟 | 20–40 分钟 |
| 再 | [加速、功耗和资源上限](accelerator.md) | NVIDIA 主机、Apple Silicon、真实驱动和独立执行/功耗记录；另读 NPU 分配权限 | 每个平台 20–35 分钟 |
| 最后 | [iPhone 长时与持久恢复](iphone-endurance.md) | 测试 iPhone、签名应用、配对 Mac/Xcode、独立时钟和检查点见证 | 75–100 分钟 |

每项的设备/权限、采集命令、判定和失败诊断在上表相应页面。时间是台架预留，不是产品阈值。
阈值机器文件为 [device_profiles.json](../../aerospatial_tools/Devices/device_profiles.json)；
不可为了通过而更改阈值。对应的原始门槛在 [acceptance-criteria.md](../../acceptance-criteria.md)。

## 一次准备

在测试提交的干净目录安装 Python 3.10 或更高版本；需要签名验收时安装加密依赖：

```sh
python -m pip install '.[privacy]'
aerospatial-device-kit selfcheck
```

签名 iPhone 应用须使用本次提交构建。适用 Apple 台架安装完整 Xcode 并选中其工具链，
与开发者已授权的真机配对。型号、系统版本、驱动/SDK 版本以实际设备为准；
未知的版本不替填。文件放在仓库以外的私有目录，例如 `../bench/camera/`，
以下用 shell 变量 `REV` 表示精确提交。Windows 可在 Git Bash 中运行下列命令，
或在 PowerShell 中把变量和路径替换为实际值。

```sh
REV=$(git rev-parse HEAD)
```

独立见证者使用自己管理的 Ed25519 密钥。接收人先在单独可信渠道确认见证者
公钥与身份，然后在自己的机器生成信任注册表（不要从被测压缩包信任新密钥）。
若尚无密钥，见证者可使用系统 OpenSSL 创建加密私钥并导出公钥：

```sh
openssl genpkey -algorithm ED25519 -aes-256-cbc -out witness-private.pem
openssl pkey -in witness-private.pem -pubout -out witness-public.pem
python -m aerospatial_tools.Devices.physical_attestation trust-entry --witness bench-witness --public-key witness-public.pem > trusted-witnesses.json
```

证据文件就位后，见证者核对实际设备、独立参考、时钟校准和记录里的事件，
再用其私钥签名。以下例子签名文件名必须等于采集命令显示的文件名：

```sh
python -m aerospatial_tools.Devices.physical_attestation sign --config ../bench/camera/receipt.json --witness bench-witness --private-key witness-private.pem --output ../bench/camera/receipt-independent-review.json
```

签名绑定提交、现场采集编号、来源和每份原始记录的 SHA-256；伪签名、换源、换记录、
缺少独立见证、空记录和声明为模拟的记录均被拒绝。签名确认谁审阅了这些字节；
持有受信任私钥的人员若故意虚报观测，软件无法单独识别，所以钥匙必须由真正独立的见证人持有。
请勿把应用密钥、私钥、设备序列号、视频中的第三方或精确地理位置放进共享附件。

## 每项只启动一次采集和判定

每个包列出的 `aerospatial-device-kit session ...` 是用户入口：检查依赖，
等待本次设备/仪器完成导出，保存带主机收件时间的摘要，等待独立签名，
对原始字节做固定哈希的本地快照、运行原有判定并保留逐项报告。
收件时间只记收件，永远不代替曝光、仪器采样或应用单调钟。
真实重连、移动到既定民用测量位置、盲听和插拔设备本身仍需人在台架操作或
仪器记录，命令不会自动控制设备。有些第三方仪器须按该设备导出流程生成
候选/真值/标定 JSON。没有真正导出时命令明确失败。

按本手册先启动导出器，收到配置路径时让独立见证者签名。
使用新文件名和新输出目录运行，禁止覆盖。判定 stdout 严格只有 `1` 或 `0`；
失败、缺输入、模拟或不可信记录输出 `0`，退出非零。诊断在 stderr。
若想核对每个动作，可使用以下分步命令（用各包自己的配置与路径）：

```sh
aerospatial-device-kit selfcheck PROFILE --config CONFIG --trust-store trusted-witnesses.json
aerospatial-device-kit capture PROFILE --config CONFIG --output NEW_STAGE
aerospatial-device-kit gate PROFILE --input NEW_STAGE --trust-store trusted-witnesses.json --save-report
aerospatial-device-kit diagnose PROFILE --input NEW_STAGE --trust-store trusted-witnesses.json
aerospatial-device-kit bundle PROFILE --input NEW_STAGE --output NEW_ZIP --include-raw --device-info DEVICE_INFO.json
```

`DEVICE_INFO.json` 由现场在脱敏后填入 `model`、`os_version`、`driver_version`
三个字符串；例如没有单独驱动版本的手机写明“由当前 iOS 构建提供”，不要留下假版本。
完整 ZIP 包含实际原始记录、原签名、文件摘要、环境自检与判定输出以及设备信息。
只有明确使用 `--include-raw` 才会包含原始记录；共享前逐项检查隐私。
`diagnose` 输出实际观测值和预期阈值；无法取得的值显示为空，不补造数据。
