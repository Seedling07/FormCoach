# 形准 FormCoach

手机端 AI 动作教练：用摄像头拍摄，端侧 YOLO26 提取人体关键点，按运动项目的标准动作逐次评估，实时给一条纠正提示，组后给评分、问题定位和训练建议。

> 当前版本：**v0.1.8 原生原型**（2026-11-30）
> 状态：**12 项关键决策已确认**（D17 严格徒手、D18 用户选前腿、D20 严格大腿平行、D21 独立全蹲、D22 开源+APK、D23 Camera2 直连）
> 方向：**开源 AGPL-3.0、不商业化；短期目标安卓可用 APK**。

## 安卓 APK（短期）

- **原生 Camera2 版（当前主推）**：[FormCoach-native-0.1.0.apk](FormCoach-native-0.1.0.apk)（[说明](android-native/README.md) · [release](dist/native-release.json)）
- WebView 版（备用演示）：[dist/FormCoach-0.1.0-debug.apk](dist/FormCoach-0.1.0-debug.apk)
- 构建说明：[android-native/README.md](android-native/README.md)、[android-app/README.md](android-app/README.md)
- 安装/验证说明：[dist/README.md](dist/README.md)
- 说明：原生版 Camera2 + ONNX Runtime CPU，竖屏 3:4，256 输入；真机 17–19 fps（39–41 ms/帧），已打通逐 rep 计数、得分、实时建议和会话报告。WebView 版约 12 fps，仅作备用演示。CameraX 在本机 configure 超时，因此改用 Camera2 直连（D23）。
> 约定：你写的“yolov26”按 Ultralytics **YOLO26**（2025-09 发布）理解；若你指 YOLOv8 或其他版本，请在审核时纠正。

## 先看哪几份

**一页纸评审**：[review.html](review.html)（已确认决策、真实验证结果、D17/D18/D20/D21/D22、侧面平衡修正）

**开发交接/状态快照**：[HANDOFF.md](HANDOFF.md)（已交付、怎么跑、未完成、下一步 A/B/C）

| 文档 | 作用 | 适合谁 |
|---|---|---|
| [00-决策简报](docs/00-决策简报.md) | 一页纸看懂方案、默认选择和需要你拍板的事 | 你（产品负责人） |
| [01-产品与体验设计](docs/01-产品与体验设计.md) | 用户、场景、MVP 边界、页面流程、反馈策略 | 产品/设计 |
| [02-技术架构与算法](docs/02-技术架构与算法.md) | 端侧推理、关键点、相位切分、评分引擎、云端边界 | 技术 |
| [03-动作评分规则](docs/03-动作评分规则.md) | 深蹲/俯卧撑/平板/弓步的指标、阈值、扣分与话术 | 教练/技术 |
| [04-数据训练与评测](docs/04-数据训练与评测.md) | 数据采集、标注、训练、真机验收门槛 | 算法/项目 |
| [05-路线图与风险](docs/05-路线图与风险.md) | 16 周 MVP 路线图（12 周版先做 2 个动作）、成本、许可与合规风险 | 你/投资人 |
| [06-设计决策日志](docs/06-设计决策日志.md) | D01–D22 + 8 项技术决策的选项、建议、状态，持续更新 | 全员 |
| [07-内部评分手册](docs/07-内部评分手册.md) | 给内部评审员的 pass/warning/fail 操作手册 + 标注表 | 内部评审/教练 |
| [08-真实视频验证记录](docs/08-真实视频验证记录.md) | 真实视频跑 YOLO26 的结果、暴露的问题与修复 | 技术/产品 |
| [09-徒手深蹲拍摄脚本](docs/09-徒手深蹲拍摄脚本.md) | 校准数据怎么拍、拍多少、怎么交付 | 你/教练/受试者 |
| [10-教练评审工作表](docs/10-教练评审工作表.pdf) | 2 小时抽审：20 段视频 + 阈值/话术 + 签字（[HTML 版](docs/10-教练评审工作表.html)） | 教练/你 |
| [11-数据采集包](docs/11-数据采集包.pdf) | 知情同意 + 受试者信息 + 拍摄记录 + 删除申请（[HTML 版](docs/11-数据采集包.html)） | 你/拍摄执行人 |
| [12-训练与关键点评测](docs/12-训练与关键点评测.md) | 标注格式、YOLO 转换、训练、PCK/OKS 验收 | 算法/技术 |
| [13-ONNX 与移动端部署](docs/13-ONNX与移动端部署.md) | 导出、输入/输出契约、CPU benchmark、LiteRT/Core ML 路径 | 移动/算法 |
| [14-交付审计](docs/14-交付审计.md) | 测试/链接/模型 hash/数据状态/未完成项的一致性审计 | 全员 |
| [15-盲评操作单](docs/15-盲评操作单.md) | 第二评分员：46 rep 盲评 PDF/步骤/回收方式 | 教练/评分员 |
| [LICENSE](LICENSE) / [NOTICE](NOTICE.md) | AGPL-3.0 与第三方组件 | 全员 |
| [CONTRIBUTING](CONTRIBUTING.md) / [SECURITY](SECURITY.md) / [PRIVACY](PRIVACY.md) | 贡献、漏洞、隐私边界 | 贡献者 |
| [CHANGELOG](CHANGELOG.md) | 版本变更 | 全员 |

可视化：[应用架构图](diagrams/form-coach-architecture.html) · [四个核心界面线框](wireframes/app-wireframe.html) · [边界状态线框](wireframes/edge-states.html) · [弓步前腿选择](wireframes/lunge-flow.html) · [浏览器 YOLO26 演示](web-demo/README.md) · [标注表 Web UI](web-annotate/README.md)

## 当前建议的 MVP

- **平台**：Android 原生优先（Camera2 + ONNX Runtime），iOS 后续再评估
- **动作**：徒手深蹲、俯卧撑、平板支撑、弓步蹲
- **形态**：端侧实时（当前真机 17–19 FPS）+ 组后报告；原始视频默认不出手机
- **模型**：YOLO26n-pose 微调（实时基线，COCO-17 关键点）；s-pose 作为精度备选，真机二选一；第二阶段加 4 个足部点
- **评分**：可解释的关节角度/身体轴线规则 + 专家模板 DTW；不做黑盒端到端打分
- **反馈**：实时只给 1 条最高优先级提示；组后给总分、逐次问题、1 个纠正练习

### 已确认的 6 项（2026-11-24）

| 决策 | 选择 | 影响 |
|---|---|---|
| 平台 | Android 原生优先（Camera2 + ORT），iOS 后续 | 先交付可用 APK；CameraX 在本机 configure 超时，改 Camera2 直连 |
| MVP 动作 | 深蹲+俯卧撑+平板+弓步 | 排期按 14–16 周；前两个先达上线门槛 |
| 形态 | 端侧实时 + 组后报告 | 视频默认不出手机；对性能/机位要求最高 |
| 许可 | 开源 AGPL-3.0，不商业化 | 代码/模型改动可获取；提供网络服务也需遵守 AGPL |
| 标准来源 | 公开指南 + 内部校准，后面请教练 | **风险点**：v0.1 的“标准”是暂定值，beta 前建议 2 小时教练抽审 |
| 机位 | 固定机位 + App 引导 | 测不了的指标显示“未评估”，不猜测 |

## 已验证的原型

评分引擎的规则部分已用 Python 做了可运行原型（合成骨骼序列，不依赖摄像头和模型）：

- 4 个动作均已实现并测试：**深蹲、俯卧撑、平板、弓步**（弓步支持 `front_leg` 选择）
- 单元测试 57 个，覆盖角度、相位切分、评分、低置信度、未评估、NaN 关键点、建议练习、guardrails、弓步、校准一致性、阈值建议、YOLO 标注转换/PCK/OKS
- 报告内置纠正练习库：按 issue 优先级选 1–2 个动作，含剂量、提示、退阶/进阶
- 真实视频：YOLO26n-pose + 规则引擎跑通（2 个完整 rep），但发现“过顶深蹲用徒手阈值”不可信；见 [08](docs/08-真实视频验证记录.md)
- 安卓原生：Camera2 + ONNX Runtime CPU 跑通，真机 17–19 fps；已打通竖屏 3:4、骨架、逐 rep 计数、实时建议、会话报告；评分逻辑有独立 JUnit 测试
- 原生当前只接深蹲；俯卧撑/平板/弓步仍在 Python 规则层

```powershell
cd M:\all4system\workflow\form-coach
python -m pip install -r prototype\requirements.txt
python prototype\run_tests.py
python -m prototype.demo
python -m prototype.demo_lunge
```

> 只需 `numpy`。如果本机 `python` 没装 numpy，用 DSH 自带解释器：
> `& "C:\Users\Seedling\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe" prototype\run_tests.py`

产物：`prototype/out/demo-report.html`（深蹲）、`prototype/out/demo-lunge.html`（弓步）。

校准数据覆盖率检查（拍到视频后先跑这个）：

```powershell
python -m prototype.calibrate_dataset --input prototype/data/raw
python -m prototype.make_annotation_sheet
python -m prototype.make_review_sheet --clip <clip_id>
python -m prototype.calibration_status
# 评分员填完 *_truth 后：
python -m prototype.score_agreement
python -m prototype.suggest_thresholds
```

输出 `prototype/out/calibration/coverage.html`（能不能用 + 数据状态）、`subjects.csv`（按人汇总）、`metadata_issues.csv`（缺元数据/重复/孤儿行）、`annotation_sheet.csv`（给评分员填）、`agreement.html`（κ/F1 + 95% CI；not_assessed 不计入）、`annotation_completeness.csv`（填写率）、`thresholds.html`（单变量阈值建议）、`status.html`（整体进度：人数/片段/truth）。只有“可标注”的片段才进入标注；≥3 人、≥6 段才显示“可进入标注”。

ONNX 导出与 benchmark：

```powershell
python -m prototype.benchmark_onnx --onnx models/yolo26n-pose.onnx --pt models/yolo26n-pose.pt
```

真实视频（YOLO26n-pose）验证：

```powershell
python -m prototype.run_video_demo `
  --video prototype/data/source/squat-overhead-752.mp4 `
  --model models/yolo26n-pose.pt `
  --view side --exercise squat `
  --variant overhead --allow-variant `
  --variant-note "过顶深蹲（药球）——不适用徒手深蹲阈值，分数仅用于验证管线"
```

产物：`prototype/out/video-demo-752/`（报告、标注视频、GIF、关键帧）。结果与问题见 [08](docs/08-真实视频验证记录.md)。

> 原型只验证“相位切分 + 指标计算 + 扣分/话术”这条链路，不代表模型精度；模型精度要用真实数据跑 [04](docs/04-数据训练与评测.md) 的验收门槛。

## 重要限制（先说清楚）

1. **单目 2D 不是 3D 动作捕捉**。膝外翻需要正面机位，深蹲深度/躯干前倾需要侧面机位；一个机位不可能同时可靠评估所有指标。产品会按动作规定机位，并明确显示“本次未评估”。
2. **COCO-17 没有脚跟/脚尖**。足跟离地、前脚掌受力这类指标在 v0.1 无法可靠判断，第二阶段加足部关键点后再开放。
3. **“标准动作”不是唯一姿势**。用关节角度目标区间 + 动作阶段 + 节奏，而不是把一个模板骨架硬套到所有身材上。
4. **许可**：项目已转为**开源、不商业化**，整体采用 AGPL-3.0；YOLO26 默认 AGPL，兼容。发布 APK/源码时附 [LICENSE](LICENSE) 与 [NOTICE.md](NOTICE.md)；用户实拍视频、教练标注不进入公开仓库。
5. **不是医疗诊断**。输出是健身动作建议；有疼痛、术后、孕期等情况应提示就医/找线下教练。
6. **性能仍是短板**。原生 Camera2 真机 17–19 fps，连续使用发热后 11–13 fps；NNAPI/XNNPACK/4 线程均未提速，30 fps 需要换推理后端或更小模型。原生端目前只接深蹲，另外 3 个动作仍在 Python 规则层。

## 目录

```
form-coach/
├─ docs/                 设计与决策文档
├─ diagrams/             架构图（Archify HTML）
├─ wireframes/           手机界面线框（HTML）
└─ prototype/            评分引擎 Python 原型
   ├─ form_engine/
   ├─ tests/
   └─ out/
```































