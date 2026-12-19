# AeroSpatial 全项目缺口审核

**审核快照：** [`52e717ed3bb185b37225a8ac37bd1339ee6593ba`][base]，开发分支 `refactor/organized-source-layout`。只审查，不更改已有状态、源代码、测试或配置。面向第三方嵌入的民用空间感知与建图：能独立接入传感器、可靠取得可信位姿和地图、部署、排障并长期维护。设备侧只考察被动观察与数据导出。

## 严重度判定

- **阻断交付**：按对外支持范围交付、安装或集成时存在确定阻断，或正常操作会破坏关键持久数据能力、缺必要许可文本或交付授权。
- **严重**：可绕开，但削弱核心功能、可信度、隐私、安全恢复或重要部署承诺，且集成方需要承担实质风险。
- **一般**：有明确约束或替代方案，主要影响可运维性、边界覆盖或开发成本。
- **轻微**：局部磨损，与功能正确性、接入、数据治理和交付阻断无直接关系。

**证据读法：** 表内行号指向该快照。GitHub 实际并行日志用于补充本地无法重跑的环境，只按实际测试范围引用。未来新增的验收统一写作 `audit-gate <描述性契约>`，这是关闭动作要交付的命令接口，**当前仓库没有此入口**。现有测试命令的新增断言也以表中列出的输出为验收前置条件；已有套件绿灯不满足缺失断言。shell 变量表示外部工作目录、文件即可读入的真实采集或已批准的发布地址。测试状态 `1` 仅表示该维度无审核缺口，`0` 表示已发现至少一个有证据的缺口。不会用未知情况代替缺口证据。

## 实际运行证据

- 同一审核提交的 [Foundation CI][foundation-run] 为 16/16 个作业通过。[C++ / Python 日志][foundation] 中 Python 严格门禁 461 项，103.893 秒，无跳过；[空间估计日志][spatial] 有跨会话对齐等测试；[Studio 日志][studio] 有真实浏览器运行，6 个持续诊断用例均通过；[iPhone 模拟器日志][ios] 19 项、0 失败；[DJI 编译][dji] 实际链接通过。[SDK 打包][assets] 三平台通过，本地打包矩阵的日志清楚标注 `local-unpublished-assets`。这些日志覆盖软件与构建；真机和公网交付需独立证据。
- 本次本地：布局和描述性命名检查退出 0，命名扫描零命中；干净的云环境缺 CMake/Swift，默认完整脚本在 CMake 处退出 127。随后用临时构建目录跑四个 Release 原生测试，4/4；临时安装映射依赖后，独立测试时间对齐、融合、对齐地图和在线恢复，34/34、10.532 秒；便携恢复/设备夹具组 12/12，定向 SDK 19/19，Studio 日志与独立接入 6/6。未装依赖的 Python 用例统计用于重现快速开始说明问题，不作产品回归判断。
- 实物 SDK 证据取自审核时提供的三套平台归档，两代二进制分别核对。Linux 动态链接外部 C 实例运行成功；Windows 导出与依赖及 macOS 最低部署版本为**直接读取二进制**，没有用 runner 系统版本代替。两个匿名发布 API 实际 404。[发布工作流][publish] 的权限诊断为实际 POST 返回 403，下载兼容作业跳过。未窥测有权限维护者的草稿或规则。
- `aerospatial-device-kit` 对缺输入实际输出 `0`、退出 1。设备夹具与签名逻辑用于验证判定器，未把模拟或缺失记录当成实测。此次没有向物理设备下发命令。

## 缺口总表

| 编号 | 维度 | 缺口描述 | 证据（文件路径与行号、测试名、命令输出） | 对第三方集成方的影响 | 严重度 | 缺口类型 | 关闭所需动作 | 验收命令 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 合并来源刷新隔离 | 建图 | 刷新允许更新已合并的来源行；随后目录用旧来源摘要验证谱系，正常查询也将失败。 | aerospatial_tools/Reconstruction/submap_refresh.py:54–75,100–108；aerospatial_tools/Integration/submap_catalog.py:113–141,232–244；实际 SQLite：merged → 来源刷新改变摘要 → invalid map merge lineage。 | 宿主按普通增量流程刷新旧来源时，可使共享目录无法服务后续查询。 | 阻断交付 | 代码缺口 | 在刷新事务中检查归并状态，拒绝刷新已被替代的来源或写入不改变历史谱系的独立修订。 | `python -m unittest ToolkitTests.Storage.test_online_relocalization_and_merge` → 退出 0；新增合并后刷新测试，目录重开和无关地图查询正常。 |
| 通用时钟域 | 设备无关性 | 核心 C 接口、时钟检查、图配置和 join 将有效域限制为三种示范设备时钟。 | Kernel/include/aerospatial_runtime.h:75–98；Kernel/Runtime/clock_quality.cpp:31–37,65–69；Kernel/Engine/graph_config.cpp:44–49；Kernel/Engine/temporal_join.cpp:80–90,334–341。 | 第三方不能直接注册多个独立相机和 IMU 的真实时钟域。 | 阻断交付 | 代码缺口 | 新增宿主可注册的时钟域接口并将旧编号保留为向后兼容别名。 | `audit-gate host-clock-domains` → 退出 0；四个不同设备时钟域可独立映射并跨域对齐，旧 ABI 用例不退步。 |
| 第三方宿主样例 | SDK 与可嵌入性 | 外部 C/C++ 工程展示图和回调；ROS 示例只发送预构造位姿，未展示第三方相机与 IMU → 标定、追踪 → 地图和诊断的完整无界面应用。 | Examples/Consumer/main.cpp:13–64；Examples/Consumer/graph_c.c:20–51；Examples/ros2_loopback.py:12–39；.github/workflows/core-tests.yml:70–80。 | 集成方仍须自行拼接高风险边界和错误恢复路径。 | 阻断交付 | 验证缺口 | 添加只依赖 SDK 分发工件的无界面宿主示例，贯通独立传感器输入、位姿、地图、诊断和关闭重开。 | `audit-gate external-host` → 退出 0；干净环境不用源码树，输入固定采集，产出位姿和地图，并断言断连、失败、释放及重开。 |
| macOS 部署下限 | 平台与兼容 | Swift 包声明 macOS 13，供公开发布的两个 arm64 动态库实测最低 macOS 26，取包 CI 不检验较旧宿主。 | Package.swift:6；.github/workflows/sdk-release-assets.yml:52–61,93–112；对审核时已打包的两个 Mach-O 实际解析：`minos 26.0.0`。 | 标称最低系统上的第三方无法加载 SDK；在修复前不要发布这批工件。 | 阻断交付 | 代码缺口 | 按声明最低系统重建两套工件并重新固定摘要，再在最低受支持系统运行独立宿主。 | `xcrun vtool -show-build "$SDK_DYLIB"` → 退出 0 且 minos 不超过声明下限；`audit-gate minimum-macos-loader` → 退出 0 并实际加载。 |
| 公开发布权限 | 发布与分发 | 实际发布写入被 GitHub 拒绝；两套公开 release 尚无匿名地址。 | .github/workflows/sdk-publication.yml:41–83；[真实发布日志][publish] POST 返回 HTTP 403 “Resource not accessible by integration”；匿名 API 对批准的两个标签各 404。 | 无权限令牌的用户无法安装 SDK；公开 ABI 下载工作流因前置发布失败被跳过。 | 阻断交付 | 外部条件缺口 | 先修正工件合规和平台下限，拥有授权的维护者发布重新核验的两套工件并运行只读公开校验。 | `curl -fsS "$OLD_RELEASE_API" && curl -fsS "$NEW_RELEASE_API"` → 两条均退出 0 且为目标提交的公开预发行，随后公开验收三平台全部通过。 |
| 再分发缺少项目许可 | 许可证与第三方依赖 | 六个已打包 SDK 归档缺项目 MIT 许可；Linux 仅附工具链通知。 | LICENSE:12–13；Kernel/CMakeLists.txt:111–135；.github/workflows/sdk-release-assets.yml:113–118；实查三平台两套归档均没有项目许可。 | 集成方无法直接从发布包装确认或传递所需许可文本；保留发行阻断。 | 阻断交付 | 代码缺口 | 从各套源提交拷贝准确许可文本，写入随包清单与验证门禁，再重建重签。 | `audit-gate sdk-license-notice` → 退出 0；每个平台每个归档自带原版许可字节及匹配哈希。 |
| 重连时钟世代 | 时间对齐 | 设备重启后新序号与源时钟会被同一连接的旧高水位拒绝。 | Kernel/Engine/temporal_join.cpp:103–125,229–235；NativeTests/Engine/test_temporal_join.cpp:243–264 的断流用例延续原序号；补充 C++ 探针重连返回 regression，计数 1。 | 第三方需要重建连接才能恢复，且须自行隔离旧消息。 | 严重 | 代码缺口 | 为每个输入建立会话世代，重连时原子切断旧消息并重建参考时钟映射。 | `ctest --test-dir build-native -R '^native_temporal_join$' --output-on-failure` → 退出 0；新增断言接受新世代序号起点、拒绝旧世代落后的包并恢复对齐。 |
| 实时曝光来源 | 时间对齐 | 原始输入默认不要求曝光证明，普通 NPZ 也能返回接受；实时物理测量与文件回放没有必选的结果标记。 | aerospatial_tools/Reconstruction/camera_stream.py:100–127,469–503,532–535；aerospatial_tools/Transport/capture_sync.py:74–91；App/Devices/DJIEncodedVideoReceiver.swift:18–23 明确只有回调收取时间。 | 宿主容易以为已接受的结果来自验证过的曝光时刻。 | 严重 | 代码缺口 | 分开受校验实时入口与回放入口，在输出注明时间语义、来源及不确定度。 | `python -m unittest ToolkitTests.Spatial.test_incremental_camera` → 退出 0；新增实时拒绝无来源记录、回放只产出显式未验证标签的断言。 |
| 惯性时间证明 | 时间对齐 | 相机进程接受每帧不确定度，惯性档案只带样本和时间列，未传每流时钟标识、标定修订或不确定度。 | aerospatial_tools/Reconstruction/camera_stream.py:27–33,477–490；aerospatial_tools/Reconstruction/feature_window.py:92–107,115–121。 | 跨硬件惯性时钟有固定差或漂移时，已有校验无法为融合时差提供边界。 | 严重 | 代码缺口 | 为惯性入口增加经验证的时钟映射、修订和误差上限并在状态提交前检查。 | `audit-gate imu-clock-contract` → 退出 0；校准漂移后固定真值达标，错误修订或不确定度超限不写状态。 |
| 同源采样时间域不一致 | 时间对齐 | 普通头姿 JSON 按耳机时钟发布；同一头姿的紧凑编码省略域参数，落到主机时钟默认值。 | Core/Events/SpatialBus+Streams.swift:11–17；Core/Storage/CompactHeadCodec.swift:35–41；Core/Events/SpatialBus.swift:63–70；Tests/Storage/CompactHeadTests.swift:14–19 未断言时钟。 | 调用方切换传输编码可改变数据排序与融合时间。 | 严重 | 代码缺口 | 两种编码共用显式来源时间契约，禁止默认抹掉域。 | `swift test --filter CompactHeadTests` → 退出 0；新增真实来源与模拟来源的域、纳秒值及品质位跨编码相等断言。 |
| 公开真值冷启动 | 位姿融合与轨迹 | 公开数据基准由真值初始化，最多 61 帧，自动判定只比较位置 RMSE。 | Scripts/qualification-euroc.py:99–110,145–157,197–212；本次未重跑公开数据集。 | 集成方无法据此给出自主初始化、姿态误差与长距离累计漂移保证。 | 严重 | 验证缺口 | 固定公开数据集哈希和全序列阈值，以无真值初始化运行并分别输出位置、姿态、相对漂移和覆盖率。 | `audit-gate sequence-truth` → 退出 0；固定序列全部覆盖且位置、姿态、漂移各自达标；注入失跟的子用例按合同回退。 |
| 传感器组合契约 | 位姿融合与轨迹 | 实时度量路径要求对齐深度或校准双目和惯性；单目回放产出非度量边，缺统一能力表及全组合检验。 | aerospatial_tools/Reconstruction/camera_stream.py:72–89,100–127,477–490；aerospatial_tools/Reconstruction/camera_replay.py:230–246。 | 宿主可能对单目或无 IMU 组合承诺未提供的度量位姿。 | 严重 | 设计缺口 | 发布可查询的组合、尺度和失败契约，对支持组合随 SDK 验证，对不支持组合返回明确错误。 | `audit-gate sensor-mode-matrix` → 退出 0；单目、双目、带与不带 IMU 均有明确结果；无度量尺度组合不会产生带米单位的错误值。 |
| 失跟与在线恢复 | 位姿融合与轨迹 | 相机进程普通拒绝和跟踪失效共用拒绝结果；持续失跟后在线接续仍依赖近期已提交批次。 | aerospatial_tools/Reconstruction/camera_stream.py:405–466,491–515；[空间估计日志][spatial] 有锚点接续软件测试。 | 宿主难以区分坏包、失跟及恢复中，也无法对持续遮挡制定稳定恢复行为。 | 严重 | 设计缺口 | 提供带原因的跟踪状态和校准重捕获接口，失跟时不发布有效位姿。 | `audit-gate tracking-recovery` → 退出 0；固定遮挡序列走完跟踪、失跟、恢复；错误候选不更新，历史状态可重开。 |
| 地图提交后回滚 | 建图 | 合并成功覆盖目标地图，只留下旧目标摘要，事务失败回滚无法恢复已成功提交的旧内容。 | aerospatial_tools/Geometry/online_map_merge.py:192–207；工作流 [空间估计日志][spatial] 覆盖事务失败、合并和重定位。 | 一次错误合并获批后，宿主缺少可用的修订恢复操作。 | 严重 | 代码缺口 | 保留可验证的地图修订并提供带依赖检查的显式回滚事务。 | `python -m unittest ToolkitTests.Storage.test_online_relocalization_and_merge` → 退出 0；新增用例在两次重开后恢复原图摘要、复活源图并拒绝过时回滚。 |
| 场景规模基线 | 建图 | 自动建图质量基准用少量合成路标和短序列；目录容量有上限，但缺少独立的大场景容量、延迟和峰值内存验证。 | Scripts/qualification-map.py:10–53；aerospatial_tools/Integration/submap_catalog.py:27–32；本次运行合成基准：100 帧，3 TP、0 FP、0 FN、6 TN，退出 0。 | 无法按路标数量、会话数和图规模为客户估算资源与稳定性。 | 严重 | 验证缺口 | 以固定的大规模真实采集语料测量增量、重开、合并和触顶行为。 | `audit-gate large-map` → 退出 0；至少覆盖声明的目录容量边界，且峰值 RSS、合并延迟、地图误差均满足配置。 |
| 跨标定地图互操作 | 建图 | 目录可登记不同标定，但检索、对齐和合并限制同一个标定标识。 | aerospatial_tools/Integration/submap_catalog.py:199–246；aerospatial_tools/Integration/submap_alignment.py:114–134；aerospatial_tools/Geometry/online_map_merge.py:142–147；固定点云实际返回 `alignment requires distinct frames under the same calibration`。 | 第三方更换相机或汇合不同标定设备时不能复用同一张已知地图。 | 严重 | 设计缺口 | 允许具有独立核验相容性和坐标证明的不同标定设备跨会话对齐，拒绝不相容候选。 | `audit-gate cross-rig-map` → 退出 0；不同标定相容时独立留出点达标，不相容或歧义时地图摘要不变。 |
| 便携核心的设备模块 | 设备无关性 | 无界面 Swift 包仍编入航空专用模型、设备发现、头控策略、模拟场景和 iPhone 记录格式。 | Package.swift:7–19；具体源码见“演示应用耦合清单”。 | 调用方随核心获得不相关的 API 和行为；更换传感器容易误用设备约定。 | 严重 | 代码缺口 | 拆为核心库、观察适配库和演示库，保留有说明的兼容转接。 | `audit-gate core-only-package` → 退出 0；独立宿主仅链接核心导出表可用，设备相关符号位于独立模块。 |
| 分发语言契约矩阵 | SDK 与可嵌入性 | 公开二进制流水线仅运行旧头文件客户端和 Python 探针；没有用解包的共享 SDK 构建新版原生 C 宿主和 Swift 宿主。 | .github/workflows/sdk-publication.yml:111–151；Scripts/Validation/qualify-sdk-release.py:193–225；Examples/Consumer/CMakeLists.txt:5–12；Core/Interop/NativeTypedGraph.swift:1。 | 发布工件头文件、动态链接或 Swift 桥接的差异可逃过回归。 | 严重 | 验证缺口 | 从解包目录运行旧客户端、新 C、Python 和 Swift 的公开矩阵并保留每档证据。 | `audit-gate distributed-language-matrix` → 退出 0；所有声明支持的系统与绑定组合均执行，记录真实加载路径及哈希。 |
| 跨进程统一硬预算 | 资源与性能 | 共享预算是同实例账本；独立进程不共享计数，采样 RSS 和工作区声明均无法强制限制实际分配，非 Linux 缺统一硬约束。 | Docs/Development/RESOURCE_ADMISSION.md:3–19,59–68；Kernel/include/aerospatial_runtime.h:64–73；[Foundation 日志][foundation] 仅有分平台软件测试。 | 同一第三方宿主的多工作进程可能分别通过准入，整体超出配额。 | 严重 | 代码缺口 | 为每个支持目标实现宿主可查的进程树硬预算，缺权威上限时明确拒绝严格模式。 | `audit-gate multi-process-quotas` → 退出 0；多进程解码、推理、建图压力下总峰值受限，拒绝无权威硬约束的运行请求。 |
| 严格 NPU 分配 | 资源与性能 | QNN 路径能探测与拒绝，但探测恒返回无分配权威，无法在严格限额下使用 NPU。 | aerospatial_tools/Memory/npu_memory_authority.py:90–116,119–128；实际探测退出 2，`allocation_authority=false`、`provider_loaded=false`。 | 有强制限额要求的宿主只能显式选用独立获准的 CPU 路径。 | 严重 | 外部条件缺口 | 取得可独立读取且涵盖工作区及共享分配的驱动限额接口，仍保留无权威先拒绝。 | `python -m aerospatial_tools.npu_memory_authority --maximum-bytes 67108864` → 合资格真机退出 0 且 `allocation_authority=true`、实际限额一致；缺权限用例仍退出 2。 |
| 低端性能能力表 | 资源与性能 | 总线和内核吞吐基准与系统峰值指标分开，缺少最低目标设备在同一真实工作负载下的端到端延迟、掉帧、内存、功耗和温控门槛。 | .github/workflows/core-tests.yml:87–94,208–225；Docs/DeviceAcceptance/iphone-endurance.md:28–42；Docs/Development/DEVELOPMENT_TRACKS.md:7–22。 | 无法承诺给客户的低端设备响应时间和持续运行能力。 | 严重 | 验证缺口 | 定义最小硬件与传感器速率并公布负载和测量分位数阈值。 | `audit-gate minimum-device-workload` → 退出 0；固定负载全面输出 p95/p99 延迟、帧率、RSS、功耗、降频和掉帧且达标。 |
| 真实断电恢复 | 可靠性与数据安全 | 持久化软件验证含强制终止和 CRC；系统级突然断电、目录元数据持久性及重新挂载后的提交边界未被现有测试证明。 | Core/Storage/SegmentJournal.swift:31–36,48–69；ToolkitTests/Spatial/test_camera_checkpoint.py:86–105,127–134；[空间估计日志][spatial]；本次未执行断电。 | 突然掉电后最后确认保存的状态是否可读，取决于部署文件系统与写盘保证。 | 严重 | 真机缺口 | 用可废弃存储与受控电源反复断电重启，对照独立记录的提交边界。 | `audit-gate power-loss-restart` → 退出 0；每次重开只暴露完整前缀、已确认事务不丢、原始损坏证据未被覆盖。 |
| 应用会话保留 | 可靠性与数据安全 | iOS 录制每次创建独立目录，分段限制只针对单会话；离线保留工具不自动管理 App 的历史目录。 | App/Services/SessionRecorder.swift:51–66；Core/Storage/SegmentJournal.swift:16–23,43–50；aerospatial_tools/Reconstruction/camera_retention.py:35–63,193–238；Docs/Validation/PORTABLE_PLATFORM_ACCEPTANCE.md:14。 | 长期部署可累积历史会话，宿主得自己控制容量与备份窗口。 | 严重 | 代码缺口 | 接入可配置的应用保留和恢复策略，执行删除仍需显式确认并先备份。 | `audit-gate app-retention` → 退出 0；预览不变更源文件，实删前验证备份，磁盘满、活跃会话和中断重启均正确处理。 |
| 未识别字段的分享 | 隐私与民用合规 | Python 只按字段名过滤已知位置字段；两端保留原始 kind/source，未验证自定义标识符的匿名规则。 | aerospatial_tools/Data/privacy.py:15–26,49–65；Core/Storage/SessionPrivacyExport.swift:10–15,64–69；SECURITY.md:15–17。 | 集成方不能把隐私缩减导出当作可自动外发的去标识化边界。 | 严重 | 代码缺口 | 默认仅输出明确允许的字段和分类值，未知标识符用新映射替换或拒绝。 | `audit-gate safe-export-schema` → 退出 0；两种绑定均通过允许列表、原文件保持不变，自定义与缺省值不泄露。 |
| 宿主隐私授权与密钥 | 隐私与民用合规 | 应用覆盖目录数据保护和排除备份；没有统一宿主授权、密钥生命周期与可审计导出审批接口。 | App/Services/SessionRecorder.swift:51–66；App/ViewModels/AppModel+Recording.swift:78–98；Docs/Validation/PORTABLE_PLATFORM_ACCEPTANCE.md:14；App/Core 的 Keychain 相关符号搜索无命中。 | 嵌入应用需要自行实现访问控制、密钥轮换和准出授权。 | 严重 | 设计缺口 | 定义宿主授权与密钥管理接口并明确平台原生保护与引擎加密的责任。 | `audit-gate host-data-policy` → 退出 0；未授权读写、分享和备份均拒绝；密钥轮换、恢复和拒绝具备审计证据。 |
| 视频治理文档冲突 | 隐私与民用合规 | 治理文档称不接入实时无人机视频，而 App 已有真实可选 SDK 视频回调。 | Docs/Safety/DATA_GOVERNANCE.md:3–10；App/Devices/DJIEncodedVideoReceiver.swift:1–24；[DJI 构建日志][dji]。 | 集成方据此建立的数据流与同意告知会遗漏已存在的输入来源。 | 严重 | 设计缺口 | 发布面向集成方的数据流清单，区分实时、写盘、日志和分享，并记录授权责任。 | `audit-gate governance-inventory` → 退出 0；所有采集和导出入口有对应文档，声明与平台实际回调匹配。 |
| Studio 的宿主诊断 | Studio | 实时接口读取一个本地文件，设备事件采用私有格式；场景和评审文件可导入，但缺少独立宿主的多源诊断契约。 | Studio/serve.py:185–195,215–229,252–266；Studio/device_diagnostics.py:5–8,16–37；Studio/index.html:40–53；[Studio 日志][studio]。 | 第三方可以查看导出图，却不能在同一个诊断视图分辨自定义采集源和多个会话。 | 严重 | 代码缺口 | 发布稳定的宿主诊断格式，并按源隔离地处理摄取、重连、限额和脱敏。 | `audit-gate studio-external-source` → 退出 0；非演示宿主两路数据与地图可导入、独立断连，坏数据不污染另一源。 |
| Windows 干净机依赖 | 平台与兼容 | 候选 DLL 动态依赖 Microsoft VC 运行库；测试在有构建工具的 runner，公开安装契约未声明这些前置条件。 | .github/workflows/sdk-release-assets.yml:55,109–123；实际 PE 导入含 `MSVCP140.dll`、`VCRUNTIME140_1.dll` 等；开发文档未列再发行包。 | 没有开发工具的客户机可能无法加载 DLL。 | 严重 | 验证缺口 | 声明并验证正确的可再发行运行时，或改为已验证的可分发静态运行时。 | `audit-gate clean-windows-loader` → 退出 0；无 Visual Studio 镜像按公开说明安装后加载 ABI 和运行样例。 |
| 发行签名与信任根 | 发布与分发 | 分发校验固定 manifest 和归档摘要，但没有必须验证的工件签名、可独立取得的受信根或发布证明。 | Scripts/Validation/qualify-sdk-release.py:193–225；.github/workflows/sdk-release-assets.yml:124–147；当前 ZIP 只有归档与摘要清单。 | 集成方能查传输差异，但缺独立证明 URL 上的位元来自批准发布流程。 | 严重 | 代码缺口 | 为每个发布归档签名并公开验证身份、受信根、固定来源提交及失败策略。 | `audit-gate signed-release` → 退出 0；三平台有效身份通过，篡改、未知身份与缺签名工件全被拒绝。 |
| 安装升级与回退 | 发布与分发 | 现有流程构建、安装到前缀并验证解包；没有测试对第三方现有应用升级、回退和移除。 | Kernel/CMakeLists.txt:107–135；.github/workflows/sdk-release-assets.yml:109–147；Examples/Consumer/CMakeLists.txt:1–28。 | 客户无法确定安装失败会保留旧运行库，或移除是否会破坏共享数据。 | 严重 | 验证缺口 | 设计可并行安装与原子切换的文档与脚本，回归真实升级、回退、移除和数据保持。 | `audit-gate clean-install-upgrade-rollback` → 退出 0；三平台各两代安装切换，失败回退可运行，卸载后外部用户数据不变。 |
| 真实视频与遥测重连 | 真实环境验证 | 有 SDK 链接与回放验证，没有在真实采集链验证视频与被动遥测三次重连。 | Docs/DeviceAcceptance/video-reconnect.md:1–19；aerospatial_tools/Devices/device_profiles.json；[DJI 构建日志][dji] 只证明编译，硬件样本未取得。 | 刷新与恢复时间、旧帧隔离均无实机保证。 | 严重 | 真机缺口 | 在静置被动台架上采集三次真实重连，并由独立见证者核对记录。 | `aerospatial-device-kit gate video-reconnect --input "$STAGE" --trust-store "$TRUST"` → stdout 1、退出 0；各次重连、恢复延迟及旧包拒绝达标。 |
| 独立现场轨迹 | 真实环境验证 | 已有公开数据基准与独立参考格式，未取得目标设备和独立仪器同步实测。 | Scripts/qualification-euroc.py:145–157,197–212；Docs/DeviceAcceptance/field-track.md:1–19；未取得独立的签名采集包。 | 第三方不能据此承诺实际传感器精度。 | 严重 | 真机缺口 | 用经过标定的设备和独立测量仪器同步采集轨迹、控制点与留出点。 | `aerospatial-device-kit gate field-track --input "$STAGE" --trust-store "$TRUST"` → stdout 1、退出 0；控制点、留出点、匹配覆盖和 RMSE 均达标。 |
| 真实加速与显存压力 | 真实环境验证 | 软件 CUDA 模拟与 CPU 行为已测试；NVIDIA 显存压力和 Apple 实际执行位置、功耗及温控缺签名现场记录。 | .github/workflows/core-tests.yml:103–110；Docs/DeviceAcceptance/accelerator.md:15–73；[Foundation 日志][foundation]；云机硬件自检未通过。 | 加速是否有效及设备能否承受持续负载尚无现场证据。 | 严重 | 真机缺口 | 在实际 NVIDIA 和 Apple 主机做同负载 CPU 基线、加速、功耗、温控和有权威限额的显存压力测试。 | `aerospatial-device-kit gate accelerator --input "$STAGE" --trust-store "$TRUST"` → stdout 1、退出 0；设备放置、性能、电热和显存压力当前阈值全达标。 |
| 真实手机持久运行 | 真实环境验证 | iPhone 模拟器覆盖持久化与资源观察；没有超过一小时的手机采集和独立时钟锚点，也无更长工作日压力证据。 | App/Services/EnduranceObservation.swift:49,107；Docs/DeviceAcceptance/iphone-endurance.md:13–47；[iPhone 模拟器日志][ios] 19 项通过；真机未接入。 | 宿主不知道真实电池、后台中断、空间不足和重启后恢复上限。 | 严重 | 真机缺口 | 在真实已签名手机采集连续资源和持久记录，并验证存储拒绝、后台恢复与重新启动。 | `aerospatial-device-kit gate iphone-endurance --input "$STAGE" --trust-store "$TRUST"` → stdout 1、退出 0；时长、持久记录、热电和重启阈值均达标。 |
| 聚焦套件空绿 | 测试质量 | 全量 Python 门禁明确拒绝跳过；若干单独 CI 步骤及文档聚焦命令仍允许跳过后退出 0。 | Scripts/Validation/run-regression-suite.py:45–56；.github/workflows/core-tests.yml:77–78,286–298；实测未设置 SDK 的图套件：11 项，跳过 8 项，退出 0。 | 客户可把不具备必要依赖的验收误读为通过。 | 严重 | 验证缺口 | 将必需的聚焦测试全部切到预期用例数和禁止跳过的统一入口。 | `audit-gate focused-test-enforcement` → 退出 0；缺 SDK 和依赖的负控均非零，环境齐全时报告预期用例数及零跳过。 |
| 快速开始依赖错误 | 文档与开发者体验 | 文档把全量测试列为不需要第三方依赖，实际严格套件需要映射、隐私、推理环境。 | README.md:224–243；.github/workflows/core-tests.yml:95–111；本次裸测试 `Ran 354 tests`、3 失败、25 错误、60 跳过；缺 cv2 等。 | 第三方按说明搭建时，不能复现项目对外给出的测试结果。 | 严重 | 代码缺口 | 把无依赖示例与完整安装/验收步骤分开，按实际需要给出可重跑的锁定依赖命令。 | `audit-gate documented-quickstart` → 退出 0；全新环境中无依赖演示通过且完整组零失败零跳过。 |
| Windows 检查脚本临时文件 | 文档与开发者体验 | 检查脚本使用固定临时文件并在 finally 中无条件移除，模拟生成器用覆盖写。 | Scripts/Run-Checks.ps1:21–27；aerospatial_tools/Simulation/simulation.py:24；本次未运行 PowerShell。 | 可能破坏用户同名临时文件；并行测试相互干扰。 | 严重 | 代码缺口 | 每次检查创建独立临时目录，只清除本次创建的对象。 | `audit-gate windows-checks-isolation` → 退出 0；并行两次都有独立输出，预先存在的已知文件原样保留。 |
| 依赖与资产来源清单 | 许可证与第三方依赖 | 已有 MIT 与部分运行时通知；未找到可复查的分平台软件物料清单，模型目录不记录授权协议，公开真值脚本未提供数据分发权信息。 | pyproject.toml:14–18；aerospatial_tools/Algorithms/model_catalog.py:22–43；Fixtures/models.json:1–10；Scripts/qualification-euroc.py:1–8；Podfile:1–10。 | 第三方难以区分可随 SDK 再分发的依赖、测试数据、可选供应商 SDK 和模型。 | 严重 | 验证缺口 | 生成每个平台的组件、版本、来源、分发边界以及已人工确认的许可证清单。 | `audit-gate software-and-data-manifest` → 退出 0；打包及实际运行组件均能对表，使用但不再分发的模型或数据单独标注。 |
| Python 包导入身份 | 代码质量与可维护性 | 扁平兼容导入与分组路径会加载重复类；部分分组模块因相对导入不存在而失败。 | aerospatial_tools/__init__.py:11–16；aerospatial_tools/Transport/bus_events.py:14；Scripts/check-layout.py:89–97；实际分组 bus_events 导入报错，Graph/Port 与 CameraCheckpoint 类身份各不相同。 | 宿主混用导入风格时，类型检查、异常捕获和插件互操作可失效。 | 严重 | 代码缺口 | 使用唯一规范模块路径，旧名字只做同一模块的兼容重导出。 | `audit-gate installed-import-identity` → 退出 0；干净 wheel 环境常用深路径与旧路径均导入且类、错误对象身份一致。 |
| 有界乱序策略 | 时间对齐 | 不同流可交错到达；单流只接受严格递增输入，没有可配置的重排窗口。 | Kernel/Engine/temporal_join.hpp:43–46；Kernel/Engine/temporal_join.cpp:116–125；NativeTests/Engine/test_temporal_join.cpp:266–281。 | 无线或多线程采集的正常乱序会表现为丢样，宿主缺少通用处理契约。 | 一般 | 设计缺口 | 定义按流可配置的迟到窗口、水位推进和去重规则并实现有界缓存。 | `audit-gate temporal-reordering` → 退出 0；窗内重排与有序结果一致，窗外样本和重复样本分开计数。 |
| 共享库导出边界 | SDK 与可嵌入性 | Windows 共享库自动导出所有符号，泄露大量 C++ 内部名称并扩大事实兼容面。 | Kernel/CMakeLists.txt:114–126；对实际 Windows 工件 `objdump -p`：3932 个具名导出，3794 个无公共 C 前缀。 | 宿主可能无意依赖内部符号，工具链更换风险无法界定。 | 一般 | 代码缺口 | 为共享库定义逐平台公共 C 导出清单并核对历史兼容符号。 | `audit-gate sdk-export-allowlist` → 退出 0；Windows 和 macOS 精确匹配批准清单，旧头客户端仍可运行。 |
| 临时目录之前的推理时限 | 资源与性能 | 子进程 watchdog 能强制回收；主进程模型读取、暂存与序列化不受该硬时限约束。 | aerospatial_tools/Perception/accelerator_scheduler.py:316–356；实际五次操作系统暂停与子进程回收，再跑 CPU 的哈希均稳定，用时约 201–202 ms；该实验未覆盖父进程 I/O。 | 宿主接口超时不能作为整次调用的延迟上限。 | 一般 | 代码缺口 | 将调用截止时间覆盖准备、I/O、执行和清理，或提供单独有期限的异步准入阶段。 | `audit-gate scheduler-wall-deadline` → 退出 0；慢模型读取、暂存阻塞、子进程停摆各自在规定时限内取消且不发布数据。 |
| 区域法规责任边界 | 隐私与民用合规 | 已有民用和禁止飞控说明；没有给宿主提供按部署区域选择采集、保存或外发政策的可审计边界。 | SECURITY.md:1–17；Docs/Safety/DATA_GOVERNANCE.md:3–19；仓库未见区域政策接口或责任配置。 | 使用方必须自行定义所在地规则；无现成方式验证接入时是否启用其规则。 | 一般 | 设计缺口 | 提供由宿主声明的地区数据政策钩子及交付责任说明，不宣称引擎自动合规。 | `audit-gate regional-policy` → 退出 0；测试两套宿主政策、未知区域拒绝及相应审计记录。 |
| Studio 诊断历史 | Studio | 轮询和渲染只显示最新状态；设备回调失败数与温控字段随接口返回但没有显示，无法在同一会话按时间回看。 | Studio/device_diagnostics.py:65–69；Studio/index.html:291–331；Studio/serve.py:80–117。 | 瞬时故障消失后难以区分掉流、超时与温控。 | 一般 | 代码缺口 | 给诊断增加有界时间线并将关键失效指标和来源状态对齐到地图时间轴。 | `audit-gate studio-diagnostic-history` → 退出 0；浏览器用例能重放回调失败与温控变化并验证过期、异常和恢复。 |
| Studio 连续会话冻结 | Studio | 防重放集合达到上限后，新的会话也长期显示为回放，界面开关不会清掉锁定。 | Studio/device_diagnostics.py:48–65；Studio/serve.py:185–229；实际顺序脚本：第 512、513 个为 `current`，第 514、515 个为 `replayed`。 | 循环运行的监控最终无法接纳任何新设备会话。 | 一般 | 代码缺口 | 按来源加入有界防重放世代及可审计轮换，不开放旧记录重放。 | `audit-gate studio-session-rotation` → 退出 0；第 515 个新会话仍为 current、旧会话回放仍被拒绝。 |
| 宿主坐标与 Studio 导入 | Studio | 浏览器只接受固定内部坐标标签与固定点/轨迹上限；对兼容 JSON 的回放和独立报告已有支持，但不能直接解释宿主声明的站点坐标。 | Studio/index.html:69–88,205–210；aerospatial_tools/Integration/scene_export.py:9–23；[Studio 日志][studio]。 | 第三方必须先自行转换，缺少明确的单位与变换校验入口。 | 一般 | 代码缺口 | 增加基于坐标声明和可校验变换的导入，保留现有精确报告绑定。 | `audit-gate studio-host-coordinate-import` → 退出 0；外部坐标场景和轨迹按真值渲染，未知单位及摘要不符均拒绝。 |
| 架构支持合同 | 平台与兼容 | 实物包仅 Linux x86_64、Windows x86_64 和 macOS arm64；没有产品级支持范围、来源编译范围和未支持范围的统一矩阵。 | .github/workflows/sdk-release-assets.yml:50–61；实际三个打包归档与 [发布构建][assets]；iPhone 只有应用模拟器/编译证据。 | 部署人员可能把源码可构建误读为可下载二进制兼容。 | 一般 | 设计缺口 | 按操作系统、架构、加速器和绑定公布打包与运行支持范围，对承诺覆盖的目标补产物和验收。 | `audit-gate supported-targets` → 退出 0；每个声明可下载的元组都有工件、真实架构和对应运行日志。 |
| 真实耳机姿态与恢复 | 真实环境验证 | 耳机资料包含姿态和声音判定；未取得真实配对、独立角度参考及盲听记录。 | Docs/DeviceAcceptance/airpods.md:1–19；[iPhone 模拟器日志][ios]；没有现场验收包。 | 集成方不能确认示例附件的姿态误差与断开后行为。 | 一般 | 真机缺口 | 在受支持的配对设备进行静置角度参照、断开恢复和盲听采集。 | `aerospatial-device-kit gate airpods --input "$STAGE" --trust-store "$TRUST"` → stdout 1、退出 0；误差、盲听、重连和陈旧样本阈值均达标。 |
| 被动固定摄像头 | 真实环境验证 | 现行证据仅覆盖被动方向的软件判定；没有独立角度仪对真实静置摄像头的验证。 | Docs/DeviceAcceptance/passive-camera.md:1–19；ToolkitTests/Storage/test_passive_device_evidence.py；本次相关便携套件 12/12，无设备测量。 | 附件示例的固定朝向元数据无实机准确性证据。 | 一般 | 真机缺口 | 用静置、无动力输出的固定相机和独立角度仪核对朝向及无输出记录。 | `aerospatial-device-kit gate passive-camera --input "$STAGE" --trust-store "$TRUST"` → stdout 1、退出 0；静置时长、读数数量、方向误差和被动边界达标。 |
| 真实网络运行 | 真实环境验证 | ROS 示例是本地两节点且发布合成位姿，未测试真实分机部署的抖动、丢包和重连。 | Examples/ros2_loopback.py:1,12–39；.github/workflows/core-tests.yml:415–430；[ROS 日志][ros] 证明本地可靠传输。 | 跨主机应用无可量化的重连时间和旧消息边界。 | 一般 | 验证缺口 | 在两台独立网络主机上用固定真实录制和可记录的网络故障包络验收。 | `audit-gate external-network` → 退出 0；丢包、时延突变、断连与恢复均有记录，旧位姿不被标为实时。 |
| 性能烟测无门槛 | 测试质量 | 原生工作队列 benchmark 打印吞吐，退出码不判定回退；总线及原生烟测不足以拦截性能骤降。 | Kernel/Tools/work_benchmark.cpp:23–39；.github/workflows/core-tests.yml:65–94；[Foundation 日志][foundation] 输出真实吞吐，但无该项阈值。 | 第三方可在 CI 绿时收到效率明显下降的包。 | 一般 | 验证缺口 | 加入固定资源档位的多轮吞吐和尾延迟门槛，保留绝对数值与相对回归。 | `audit-gate benchmark-regression` → 退出 0；运行固定组数，正常、超阈值负控及资源指标都被识别。 |
| 开发安装路径失效 | 文档与开发者体验 | 开发指南要求从已不存在的 Toolkit 目录作可编辑安装。 | Docs/Development/DEVELOPMENT.md:17；pyproject.toml:1–9,24–29；实测 `pip install -e Toolkit` 退出 1，`not a valid editable requirement`。 | 新开发者不能据开发说明安装 CLI。 | 一般 | 代码缺口 | 修正安装根目录并给 Linux、macOS、Windows 提供可复制的安装例。 | `audit-gate documented-editable-install` → 退出 0；干净虚拟环境按文档安装后两个 CLI 的帮助命令为退出 0。 |
| Windows 检查入口不完整 | 文档与开发者体验 | 文档推荐 Windows 检查脚本；脚本不启用共享 SDK，只设置一个探针并允许必需测试被跳过。 | README.md:253；Scripts/Run-Checks.ps1:5,15–18；Scripts/run-checks.sh:21–40；[Foundation 日志][foundation] 的 Windows 独立完整矩阵没有运行用户入口。 | 集成方执行公开脚本与项目 CI 的验收覆盖有差异。 | 一般 | 代码缺口 | 让 Windows 入口自动检查所有所需工件和可选依赖并调用严格回归。 | `pwsh -File Scripts/Run-Checks.ps1` → 退出 0；报告必需 SDK、各探针及零跳过，缺任一前置时退出非零。 |
| 发行工具 Python 下限 | 文档与开发者体验 | 仓库明示 Python 3.10+，发行校验脚本使用 3.11 才提供的 file_digest，没有为工具单列要求。 | README.md:224；pyproject.toml:9；Scripts/Validation/qualify-sdk-release.py:77；Scripts/Validation/publish-sdk-release.py:190–193；.github/workflows/sdk-release-assets.yml:81–83。 | 用户沿用文档的解释器会在下载/摘要核验时失败。 | 一般 | 代码缺口 | 提供向后兼容的流式摘要，或为发行工具单列版本要求并在入口快速拒绝。 | `audit-gate documented-python-support` → 退出 0；在每个声明支持的版本跑实际本地归档校验，低于工具下限有清晰错误。 |
| 构建依赖可复现性 | 许可证与第三方依赖 | 映射等依赖只有下限，CI 中安装的推理与浏览器组件可漂移；有写权限的发布工作流也使用可移动的 Action 标签。 | pyproject.toml:14–18；.github/workflows/core-tests.yml:101–102,398–402；.github/workflows/sdk-publication.yml:50–74；跟踪文件未见对应联合锁定清单。 | 同一提交重新安装可能得到不同行为或不同物料，不能准确追溯发布。 | 一般 | 代码缺口 | 锁定支持平台的 CI 和运行依赖、审核有权限工作流依赖并留存校验摘要。 | `audit-gate dependency-reproducibility` → 退出 0；全新环境只安装固定清单，构建产物附实际解析的组件锁定记录。 |
| 相机服务职责集中 | 代码质量与可维护性 | 单函数同时处理协议、资源准入、估计器状态和持久化发布。 | aerospatial_tools/Reconstruction/camera_stream.py:275–520；语法树计数 246 行、69 个分支/循环/异常处理节点；Docs/Development/DEVELOPMENT.md:19–27。 | 修改任一输入协议容易影响恢复和提交边界，难以做隔离回归。 | 一般 | 代码缺口 | 拆出有界协议分派、纯状态转换与提交协调层，保持输出和事务语义。 | `audit-gate camera-service-boundaries` → 退出 0；行为回归通过，模块边界和函数复杂度符合已登记的预算。 |

## 统计

共 **56** 条，不重复计算支撑证据和耦合位置。

**严重度：** 阻断交付 6；严重 33；一般 17；轻微 0。

**类型：** 代码缺口 28；验证缺口 11；真机缺口 7；外部条件缺口 2；设计缺口 8。

## 维度结论

| 维度 | 0 或 1 | 缺口数 |
| --- | --- | --- |
| 时间对齐 | 0 | 5 |
| 位姿融合与轨迹 | 0 | 3 |
| 建图 | 0 | 4 |
| 设备无关性 | 0 | 2 |
| SDK 与可嵌入性 | 0 | 3 |
| 资源与性能 | 0 | 4 |
| 可靠性与数据安全 | 0 | 2 |
| 隐私与民用合规 | 0 | 4 |
| Studio | 0 | 4 |
| 平台与兼容 | 0 | 3 |
| 发布与分发 | 0 | 3 |
| 真实环境验证 | 0 | 7 |
| 测试质量 | 0 | 2 |
| 文档与开发者体验 | 0 | 5 |
| 许可证与第三方依赖 | 0 | 3 |
| 代码质量与可维护性 | 0 | 2 |

## 演示应用耦合清单

计数单位为**可独立迁移的耦合位置**，同一运行职责会包含多个源码落点。仅描述边界和剥离方式；不纳入适配层本身、通用算法中的安全注释或真正通用的数据类型。共 **9** 处。

| 位置 | 代码证据 | 解耦方式 |
| --- | --- | --- |
| 时钟域与默认域 | `Kernel/include/aerospatial_runtime.h:75–98`、`Kernel/Runtime/clock_quality.cpp:19–34,64–71`、`Kernel/Engine/engine.cpp:316`、`Kernel/Engine/graph_config.cpp:43–47`、`Kernel/Engine/temporal_join.cpp:75–85,333–340`、`Kernel/Engine/cue_state.hpp:23–36`、`Core/Events/SpatialBus.swift:4–9,63–70`、`aerospatial_tools/Transport/bus_events.py:21–24`、`Studio/graph.html:73–78`。 | 核心只接收宿主注册的域；旧设备域作兼容别名，不限制新时钟。 |
| 设备画像与标称能力 | `Core/Algorithms/Models.swift:44–91`、`Core/Devices/AircraftProfile.swift:4–20`、`Core/Devices/DeviceCapabilities.swift:3–39`、`Core/Devices/DeviceDiscovery.swift:26–45`、`Core/Devices/ObservationPolicy.swift:18–59`。 | 将机型、设备发现和能力策略从通用目标移到可选适配包；引擎只消费观测和通用能力。 |
| 固定演示总线拓扑 | `Core/Events/SpatialEvent.swift:3–10`、`Core/Events/SpatialBus.swift:17–35`、`aerospatial_tools/Transport/bus_events.py:16–24,71–73`。 | 核心包装层接受宿主主题目录、队列和背压策略，演示拓扑作为预置。 |
| 头姿和设备遥测桥 | `Core/Events/SpatialBus+Streams.swift:11–26`、`Core/Events/SpatialIngressPublisher.swift:14–48`、`Core/Timing/Synchronization.swift:4–106`、`Core/Safety/SensorHealth.swift:87–93`、`Core/Storage/CompactHeadCodec.swift:35–46`。 | 把头姿/遥测快捷编码、健康统计和专用同步放到观察适配；统一使用显式来源时间戳。 |
| 回调分片入口 | `Core/Video/VideoPacketPublisher.swift:3–8,100–101,135–136,152–155`；对照中性的 `Core/Video/VideoIngress.swift:4–49`。 | 保留通用 H.264 组包器，回调分片、收件时钟和设备复位由适配器注入。 |
| 设备演示运算与安全层 | `Core/Tracking/HeadTracking.swift:59–122`、`Core/Tracking/PassiveAdvisor.swift:35–64`、`Core/Tracking/HeadRelativeAwareness.swift:26–62`、`Core/Algorithms/AdaptivePerception.swift:23–44`、`Core/Safety/CommandGate.swift:35–79`、`Core/Safety/SafetySupervisor.swift:5–24`。 | 将演示提示、设备策略与安全边界移入单独可选模块；核心只提供通用姿态、框架变换和健康状态，不接管设备。 |
| 演示运行入口 | `Package.swift:7–19`、`Core/Storage/ScenarioRunner.swift:24–107`、`Kernel/Tools/engine_demo.cpp:17–30`、`Kernel/CMakeLists.txt:107–114,136–138`。 | 让演示数据发生器和 CLI 依赖核心，而不是在核心公共目标内编译场景。 |
| 设备诊断与存档政策 | `Core/Storage/EnduranceResourceTrace.swift:33,65`、`Core/Storage/StudioDeviceDiagnostic.swift:4–10`、`Core/Storage/SessionPrivacyExport.swift:10–12`、`aerospatial_tools/Data/audit.py:7–10`。 | 通用日志与审计入口接收具名 schema；手机测试与设备字段规则作为可选配置。 |
| 回放惯性安装先验 | `aerospatial_tools/Reconstruction/camera_replay.py:243–251` 与 `aerospatial_tools/Reconstruction/camera_stream.py:105–108`。 | 统一到通用刚体标定，旧设备安装别名只在适配入口转换。 |

## 推荐关闭顺序

1. **先解决交付阻断的代码缺口。** 并行保护地图合并谱系、建立通用时钟注册、重建符合最低系统与项目许可要求的 SDK 工件；这三组互不依赖。当前暂存包有许可和部署下限缺口，不应直接公开发布。
2. **跑阻断交付的外部宿主验证。** 依赖通用时钟和健康地图目录，构建干净宿主走通采集、位姿、建图、恢复。并行补齐绑定矩阵、导出清单和干净机、签名及升级回退验证；签名和公开矩阵依赖纠正后的实际工件。
3. **解除外部权限并公开验证。** 依赖正确的工件、许可、门槛和固定摘要，使用有权维护者发布，再核验公开下载地址上的同一份字节与相同宿主环境。
4. **完善核心边界与数据治理。** 在时钟/地图回归之后修复时间语义、重排、跟踪和跨标定；在持久化边界固定后补会话保留、隐私授权和地区政策。设备模块隔离、诊断接口和导入身份须先稳定，再做 Studio 和开发文档的端到端验证。
5. **收真实规模、设备与长期证据。** 依赖已固定的软硬件门槛、独立见证和干净公开工件；并行跑低端及双机网络、公开全序列、独立现场真值、各设备和受控断电。NPU 正向资格还依赖权威驱动接口，不降低拒绝规则。
6. **锁依赖，复验全部入口。** 名称与包导入整理依赖前述接口边界；用锁定依赖从空环境运行安装说明、发布校验和所有必需聚焦套件，检查没有跳过并公布构建测量结果。

## 待确认问题

- **本次未审核：** 原始 EuRoC 全序列和其他标准实测语料。需取得语料、核对来源及摘要后按固定轨迹协议实跑；现有脚本阈值范围已审核。
- **本次未审核：** 当前物理设备的固件、独立见证与签名采集；同时没有进行真实断电、低端或多机器网络长时测试。需授权设备、独立参考、记录和各自验收工件。
- **本次未审核：** 最低 macOS 版本及一台无构建工具的 Windows 上的实际加载；本次有二进制元数据证据。需精确系统镜像或实体设备。
- **本次未审核：** 版本兼容之外的三方完整授权法律判断、许可证兼容性意见及实时漏洞公告。需有权维护者提供供应商协议、完整物料清单及具体模型/数据来源；本报告只描述代码、包内容与文档事实。
- **本次未审核：** GitHub 管理权限默认值、非公开草稿与分支保护。已用受限身份读取，相关管理 API 返回 403；应由维护者核查，不能凭工作流拒绝推定某条规则存在。
- **本次未审核：** 异常磁盘介质类型与具体文件系统的完整边界、本地 PowerShell 路径、非声明平台和公司级并发吞吐；需独立设备、文件系统故障夹具、Windows 镜像和容量负载。
- **本次未审核：** 覆盖率百分比和测试变异评分。审查使用逐条验收、现有断言阅读、定向运行和反例；要判断剩余薄弱路径，应取得分平台行/分支覆盖报告及变异结果。只测到模拟路径的设备条目已单列。

[base]: https://github.com/hwspen7/AeroSpatial/commit/52e717ed3bb185b37225a8ac37bd1339ee6593ba
[foundation-run]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403937383
[foundation]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403937383/job/155513173340
[spatial]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403937383/job/155513173409
[studio]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403937383/job/155513173569
[ros]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403937383/job/155513173338
[ios]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403937333/job/155513172527
[dji]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403937287/job/155513172521
[assets]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403937313
[publish]: https://github.com/hwspen7/AeroSpatial/actions/runs/50403169663/job/155510902219

## 最终复审

本次代码验收来源固定为 [e0882bb](https://github.com/hwspen7/AeroSpatial/commit/e0882bb191cb6997482fa6042c66e5cc37d4f11d)。
[验收命令与输出](../../status.md#exact-developer-tooling-and-repository-audit-receipts)：
Foundation 17/17，iPhone 模拟器 23/23，Linux、macOS、Windows 严格
Python 各 664/664、零跳过，原始 56 条中 44 条为 1、12 条为 0。

### 十六个维度

| 维度 | 状态 1 | 状态 0 | 未关闭的原条目 |
| --- | ---: | ---: | --- |
| 建图 | 4 | 0 | — |
| 设备无关性 | 2 | 0 | — |
| SDK 与可嵌入性 | 2 | 1 | 分发语言契约矩阵 |
| 平台与兼容 | 3 | 0 | — |
| 发布与分发 | 1 | 2 | 公开发布权限、发行签名与信任根 |
| 许可证与第三方依赖 | 3 | 0 | — |
| 时间对齐 | 5 | 0 | — |
| 位姿融合与轨迹 | 3 | 0 | — |
| 资源与性能 | 2 | 2 | 严格 NPU 分配、低端性能能力表 |
| 可靠性与数据安全 | 1 | 1 | 真实断电恢复 |
| 隐私与民用合规 | 4 | 0 | — |
| Studio | 4 | 0 | — |
| 真实环境验证 | 1 | 6 | 真实视频与遥测重连、独立现场轨迹、真实加速与显存压力、真实手机持久运行、真实耳机姿态与恢复、被动固定摄像头 |
| 测试质量 | 2 | 0 | — |
| 文档与开发者体验 | 5 | 0 | — |
| 代码质量与可维护性 | 2 | 0 | — |

### 原条目逐项复核

| 缺口名称 | 0 或 1 | 证据 |
| --- | :---: | --- |
| 合并来源刷新隔离 | 1 | 原合并回归与重开证据，来源退役后刷新拒绝，独立地图可查。 |
| 通用时钟域 | 1 | host-clock-domains 4/4；四独立域可对齐，旧 ABI 兼容。 |
| 第三方宿主样例 | 1 | external-host 安装态运行；两个地图、三次故障拒绝、五次释放。 |
| macOS 部署下限 | 1 | 获批准的范围为 Apple silicon 27.0 起；27.0.1 实机托管环境加载两代包。精确 SDK 日志验证两个 Mach-O 均为 minos 27.0。 |
| 公开发布权限 | 0 | 两标签匿名 404；维护者写入授权未获。 |
| 再分发缺少项目许可 | 1 | sdk-license-notice 六份原版 MIT 字节和 SHA-256 匹配。 |
| 重连时钟世代 | 1 | 原生 temporal join 接受新世代、拒绝旧包；专用夹具 100 次。 |
| 实时曝光来源 | 1 | 增量相机 12/12；实时输入证明必需，回放明确标记。 |
| 惯性时间证明 | 1 | imu-clock-contract；错误校准、域、不确定度在提交前拒绝。 |
| 同源采样时间域不一致 | 1 | CompactHeadTests 2/2；两编码时域、纳秒和品质一致。 |
| 公开真值冷启动 | 1 | sequence-truth 独立 TUM-VIE 429/429；失跟负控及三组误差达标。 |
| 传感器组合契约 | 1 | sensor-mode-matrix 8/8；六组合、无尺度结果无米单位。 |
| 失跟与在线恢复 | 1 | tracking-recovery 8/8；拒绝失跟发布、复获、拒绝损坏证明及重开。 |
| 地图提交后回滚 | 1 | 原合并回归 13/13；重开恢复原摘要及来源，拒绝陈旧和依赖冲突。 |
| 场景规模基线 | 1 | large-map；16 会话、16,384 路标，录制测试峰值 RSS 96,817,152 B。 |
| 跨标定地图互操作 | 1 | cross-rig-map 5/5；留出点最大 4 mm，门槛 20 mm。 |
| 便携核心的设备模块 | 1 | core-only-package；独立 Swift 宿主仅核心可链接。 |
| 分发语言契约矩阵 | 0 | 本地工件矩阵通过；两公开标签 404，公开矩阵未启动。 |
| 跨进程统一硬预算 | 1 | multi-process-quotas Linux/Windows 权威上限；macOS 无权威严格拒绝。 |
| 严格 NPU 分配 | 0 | 驱动权威未取得；无权威调用退出 2。 |
| 低端性能能力表 | 0 | 当前固定夹具三轮各 120/120 按时，p99 27.074、27.048、22.887 ms；原门槛 150 ms。i3 真机功耗及热节流凭据待采。 |
| 真实断电恢复 | 0 | 缺受控电源、独立记录和见证；进程终止不是断电。 |
| 应用会话保留 | 1 | app-retention；确认删除前验证备份，压力、活跃会话、重启负控。 |
| 未识别字段的分享 | 1 | safe-export-schema；Swift/Python 未知字段拒绝，原数据不变。 |
| 宿主隐私授权与密钥 | 1 | host-data-policy；拒绝未授权读写、分享、备份，核验密钥轮换和恢复。 |
| 视频治理文档冲突 | 1 | governance-inventory；实际采集/日志/写盘/分享与授权映射。 |
| Studio 的宿主诊断 | 1 | studio-external-source；真实 Chromium 双源隔离和故障恢复。 |
| Windows 干净机依赖 | 1 | clean-windows-loader；Windows Server Core build 26100 两代 ABI，无开发工具/VC 再发行运行库。 |
| 发行签名与信任根 | 0 | 已验证缺签拒绝；发布者未提供两代明确签名的分发包。 |
| 安装升级与回退 | 1 | clean-install-upgrade-rollback；三平台迁移、损坏拒绝、回退和用户文件保留。 |
| 真实视频与遥测重连 | 0 | 缺签名静置实拍及三次真实重连。 |
| 独立现场轨迹 | 0 | 缺目标硬件与独立光学/RTK 的同步轨迹和留出点。 |
| 真实加速与显存压力 | 0 | 缺 NVIDIA 与 Apple 真机归属、电热和权威显存压力记录。 |
| 真实手机持久运行 | 0 | iPhone 模拟器与真机分开，缺真机连续采集和恢复包。 |
| 聚焦套件空绿 | 1 | 指定数量门禁 9/9；缺 SDK、缺依赖、空套件均非零退出。 |
| 快速开始依赖错误 | 1 | Linux 无依赖演示 64 条、锁定环境 Python 664/664；macOS POSIX 与 Windows PowerShell 文档入口复跑通过。 |
| Windows 检查脚本临时文件 | 1 | Windows 两次并发、两个独立临时目录；预存哨兵 SHA-256 保持。 |
| 依赖与资产来源清单 | 1 | software-and-data-manifest 39 组件、13 仓库资产、5 外部输入；三平台两代包核验。 |
| Python 包导入身份 | 1 | Linux、macOS、Windows 各 1/1；离线 wheel 内新旧导入路径指向同一类型和异常。 |
| 有界乱序策略 | 1 | temporal-reordering；窗内重排、窗外丢弃、重复独立计数。 |
| 共享库导出边界 | 1 | sdk-export-allowlist；旧 136、新 142 导出均匹配，旧客户端可调用两代。 |
| 临时目录之前的推理时限 | 1 | scheduler-wall-deadline；父进程准备、子进程停止、清理、回收及配额保持验证。 |
| 区域法规责任边界 | 1 | regional-policy；两套宿主政策、未知地区拒绝和可审计拒绝。 |
| Studio 诊断历史 | 1 | studio-diagnostic-history；实浏览器时间线和过期、乱序、恢复。 |
| Studio 连续会话冻结 | 1 | studio-session-rotation；第 515 个新会话接纳，旧重放拒绝。 |
| 宿主坐标与 Studio 导入 | 1 | studio-host-coordinate-import；外部变换按真值、九类负控。 |
| 架构支持合同 | 1 | supported-targets；3 目标、6 归档，未声明架构拒绝。 |
| 真实耳机姿态与恢复 | 0 | 缺配对 AirPods、独立角度仪、断开恢复及盲听。 |
| 被动固定摄像头 | 0 | 缺固定无动力采集和独立角度见证。 |
| 真实网络运行 | 1 | external-network：两个隔离非回环网络栈，原始录制 8/8，旧包拒绝 2，超时 6，未把回放标实时；物理独立时钟未测。 |
| 性能烟测无门槛 | 1 | benchmark-regression；5 轮×4 负载，原生独立基线、绝对/相对与减速负控。 |
| 开发安装路径失效 | 1 | 三个系统的干净虚拟环境均可从仓库外运行两个 CLI 的帮助。 |
| Windows 检查入口不完整 | 1 | 公开 PowerShell 命令 C++ 44/44、Python 664/664 且零跳过；缺共享 SDK 或 NumPy 均非零退出。 |
| 发行工具 Python 下限 | 1 | documented-python-support；CPython 3.10 实档归档、3.11 平台通道、3.9 退出 2。 |
| 构建依赖可复现性 | 1 | 三个系统的 hash-only 清单安装、构建和已解析组件凭据通过；写权限工作流 Action 以提交摘要固定。 |
| 相机服务职责集中 | 1 | 原命令 44/44、零跳过；覆盖协议分派、状态迁移、原子提交、损坏和超时回滚。 |

### 复审新增发现

| 缺口名称 | 0 或 1 | 证据 |
| --- | :---: | --- |
| 专项运行器未进入出处清单 | 1 | 旧候选报 `workflow input declarations differ`；按可执行配置重新生成锁定来源清单，精确 SDK 验证及全量回归通过。 |
| 网络试验未接通独立链路 | 1 | 初次 20 次全部超时；保留两套独立栈和真实虚拟链路，修正观察者本地中继路由，同一固定记录通过缺包、延时、断连、损坏和过期测试。 |
| 测试脚本超出目录容量 | 1 | 托管曾报告 13 个文件超出 12；移到 Networking，清洁检出的布局和名称门禁通过。 |
| Windows 测试读连接阻止清理 | 1 | 两次 WinError 32 源于测试用 SQLite 读连接未关闭；显式关闭，保留原断言，Windows 664/664 全过。 |
| 同步写盘阻塞测量流水线 | 1 | 逐帧同步、独立运行器加块盘、及独立有界提交三条路径均保留过失败证据；使用顺序 FULL WAL 提交和提交后确认，不改时间门槛。[本次原命令三轮全部通过](https://github.com/hwspen7/AeroSpatial/actions/runs/50440420417/job/155635101610)。物理 i3 结果归入原清单。 |

### 我需要手动做的事

- **GitHub SDK 发布**：在仓库 Actions → **SDK release assets**，选择已验收开发分支并开启 `sign_bundles`。将同一次运行产生的归档、清单和对应 Sigstore 签名附件分别添加到两个经批准的公开预发行；不要混用未签名工件。公开后运行 `python Scripts/Distribution/resume-sdk-public-matrix.py target-support-receipt.json`。
- **低端参考机**：用 Linux Intel Core i3-12100 实机接规定块设备，固定原始 EuRoC 归档，运行 `audit-gate minimum-device-workload --native --recorded-archive V1_01_easy.zip`，保留原始电热数据和三轮记录。
- **严格 NPU**：把支持可独立查询硬限额的 QNN 设备接入并授权驱动计量，运行 `python -m aerospatial_tools.npu_memory_authority --maximum-bytes 67108864`。
- **真实断电**：连接可丢弃测试盘、独立提交记录仪和受控电源，按 `Docs/DeviceAcceptance/power-loss-restart.md` 采集，运行 `audit-gate power-loss-restart --report report.json --instrument instrument.json --commit "$REV" --review witness-review.json --trust-store trusted-witnesses.json`。
- **视频重连**：接静置的受支持相机与被动遥测链路；按对应手册录制三次中断后运行 `aerospatial-device-kit gate video-reconnect --input "$STAGE" --trust-store "$TRUST"`。
- **独立轨迹**：接目标传感器和独立光学测量或 RTK 仪器，采集同步真值与留出点；运行 `aerospatial-device-kit gate field-track --input "$STAGE" --trust-store "$TRUST"`。
- **真实加速**：连接 NVIDIA 物理 GPU 和 Apple Silicon 宿主，采集 CPU/加速、电热及授权显存限额记录；运行 `aerospatial-device-kit gate accelerator --input "$STAGE" --trust-store "$TRUST"`。
- **iPhone 续航**：连接已签名的实体 iPhone 和独立时钟，按手册采集连续运行、空间拒绝、后台及重启；运行 `aerospatial-device-kit gate iphone-endurance --input "$STAGE" --trust-store "$TRUST"`。
- **AirPods**：配对 AirPods 并接独立角度仪，记录断开重连和盲听；运行 `aerospatial-device-kit gate airpods --input "$STAGE" --trust-store "$TRUST"`。
- **被动固定相机**：接不带动力输出的静置相机及独立角度仪；运行 `aerospatial-device-kit gate passive-camera --input "$STAGE" --trust-store "$TRUST"`。
