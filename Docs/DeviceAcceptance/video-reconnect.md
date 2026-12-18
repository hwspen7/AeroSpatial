# DJI 编码视频与被动遥测验收包

前置：静置拆桨的 DJI Mavic Air 2、兼容遥控器、真机 iPhone、已注册且经签名的应用。
DJI iOS SDK 的实际锁定依赖在 [Podfile](../../Podfile)，用开发机配对审批和应用运行权限，
只读取被动遥测和视频。不发送控制指令，不接通输出。详见 [台架准备](../Safety/DEVICE_TEST_READINESS.md)。

- 自检：`aerospatial-device-kit selfcheck video-reconnect`；使用带相同 SDK 的签名构建并确认只读视频/遥测实际可见。
- 采集：记录三次真实断开与连回，从同一个时钟导出 `reconnect.log`，
  用 [见证模板](../../Fixtures/reconnect-evidence-template.json) 生成 `review.json`；
  原始记录需能区分新关键帧、新鲜遥测以及旧发布。
- 判定：3–12 次，至少 30 个实际观察帧；2 秒内清除旧状态、至少 1 秒处于已清除状态、
  连回 10 秒内刷新且旧消息为零。关键帧必须先于接受的新视频。
  这些阈值同时验证恢复速度和连回后不会发布旧数据，不保证设备链路时延。
- 失败诊断：`aerospatial-device-kit diagnose video-reconnect --input ../bench/dji/staged --trust-store trusted-witnesses.json`。
- 完整打包：`aerospatial-device-kit bundle video-reconnect --input ../bench/dji/staged --output ../bench/dji/evidence.zip --include-raw --device-info ../bench/dji/device.json`。

```sh
aerospatial-device-kit session video-reconnect --commit "$REV" --source device-export --config ../bench/dji/receipt.json --output ../bench/dji/staged --trust-store trusted-witnesses.json --wait-seconds 1500 --input review=review.json --input trace=reconnect.log
```
