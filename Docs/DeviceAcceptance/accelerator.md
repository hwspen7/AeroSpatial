# 实际加速、功耗与资源上限验收包

在 NVIDIA 主机和 Apple Silicon 各做一个包，不能跨机器给出 CPU 对照。前置：
同一模型/输入、真实设备驱动、独立工作负载执行轨迹、温控和功耗记录。
NVIDIA CUDA 测试安装 `.[cuda]`、实际 CUDA 驱动、可用的 `nvidia-smi` 和记录执行
时间线的 Nsight Systems；需要显存硬限额时，另需受信任管理员在 Linux 6.14 或更新系统
预置 `dmem` 单进程专用叶子组、CUDA 13.4 或更新驱动、独占进程模式且无显示器任务。
不要用管理员身份执行探针。探针不配置驱动、组或电源。
Apple 使用 Apple Silicon、macOS 和完整 Xcode/Instruments，具有测量本设备功耗的独立仪表；
使用同一物理设备做 Core ML 的 CPU 和期望加速单元测试。
见 [Apple 采集](../Safety/APPLE_ACCELERATOR_CAPTURE.md) 和 [资源授权](../Development/RESOURCE_ADMISSION.md)。

## 自检和实际采集

```sh
aerospatial-device-kit selfcheck accelerator --host-collector nvidia
aerospatial-device-kit selfcheck accelerator --host-collector apple
```

在 NVIDIA 上，用 `observe-nvidia` 记录真实功耗/温控，与独立的实际 CUDA 执行
时间线同一负载协作采集。冻结 CPU 与 CUDA 输入后，按
[真实对照步骤](../Safety/DEVICE_TEST_READINESS.md#nvidia-and-apple-acceleration-power-and-thermal-evidence)
保留各自的 `cpu.json` 和 `accelerated.json`。在 NVIDIA 的证据摘要
`profile.json` 里记录 `device_uuid`；它须与同一台设备的显存试验 UUID 一致。

```sh
aerospatial-device-kit observe-nvidia --device "$GPU_UUID" --output ../bench/accelerator/nvidia-telemetry.json --seconds 600
aerospatial-device-kit observe-npu --maximum-bytes 67108864 --output ../bench/accelerator/npu-authority.json
```

由外部监督器直接在专用组启动下面的探针，或在已处于专用组的唯一 shell 用
`exec` 替换自身，不要在同一组里保留包装器父进程：

```sh
exec python -m aerospatial_tools.Devices.nvidia_memory_pressure --group "$DEDICATED_GROUP" --device "$GPU_UUID" --maximum-bytes "$DEVICE_CAP_BYTES" --output ../bench/accelerator/pressure.json
```

显存试验只在真实、已从驱动和 Linux 内核独立读回相同有限上限、单进程专用域、
无显示进程且全设备余量独立足够时运行。它先分配、触及并释放 4 MiB，
再申请一次比真实有效上限多 4 MiB 的空间，要求驱动明确返回内存不足且不发生越界写入。
设备、权限、隔离或计数器缺失时，在分配前拒绝。环境支持条件、独占域与上限应由
管理员在独立台架受控设置；不要在共享机器、个人数据环境或生产进程下强行测试。
参见 [NVIDIA 对显存划分的定义](https://docs.nvidia.com/deploy/mps/latest/mpsv3-memory-partitioning.html)。

NPU 检查独立于 GPU 性能判定。它读取当前系统可核对的设备端口和控制器元数据，
不加载推理运行时或探测性分配；QNN 没有可独立验证的驱动分配上限时返回非零。
Linux 主机上限和 GPU 上限不是 NPU 上限，记录里的 `allocation_authority` 和
`effective_device_limit_bytes` 是实际检查值。将此 JSON 作为该包的 `npu_authority`
补充输入；观察到端口或内存配置字段不构成 NPU 资格。

Apple 用 `aerospatial-device-kit observe-apple thermal --output PATH` 记录热状态，
结合 Instruments 的 Core ML 轨迹与实测功耗（非估算）按
[Apple 采集和数据格式](../Safety/APPLE_ACCELERATOR_CAPTURE.md) 生成档案。
保留仪器原件与见证记录，`trace.bin` 是与 `profile.json` 摘要绑定的实际原始档案；
Apple 端不要借用 NVIDIA 的显存压力或用 CPU 路径冒充专用执行单元。

## 一条命令与判定

在各平台独立执行一次。NVIDIA 添加 `--input pressure=pressure.json`；
任何平台如果执行过 NPU 读取，可另加 `--input npu_authority=npu-authority.json`，这份
补充证据没有硬限额时不会使 NPU 通过。各平台使用不同目录与采集编号。

```sh
aerospatial-device-kit session accelerator --commit "$REV" --source instrument-export --config ../bench/accelerator/receipt.json --output ../bench/accelerator/staged --trust-store trusted-witnesses.json --wait-seconds 2400 --input profile=profile.json --input cpu=cpu.json --input accelerated=accelerated.json --input trace=trace.bin
```

门槛：同负载电源和温控 ≥600 秒，至少 60 条功耗观测，每个后端至少 100 个计时点。
p95 必须实测低于同一设备的 CPU 对照且数值符合预先声明的精度；独立功耗不超
预登记上限、NVIDIA 温度不超限且无限频、Apple 热状态为 nominal/fair。
这些门槛分别约束长时状态、尾延迟、正确性和实际执行位置；只看到配置提示或 CPU 回退不算。

- 失败诊断：`aerospatial-device-kit diagnose accelerator --input ../bench/accelerator/staged --trust-store trusted-witnesses.json`。
- 完整打包：`aerospatial-device-kit bundle accelerator --input ../bench/accelerator/staged --output ../bench/accelerator/evidence.zip --include-raw --device-info ../bench/accelerator/device.json`。
