# 开发交接 / 状态快照

- 版本：v0.1.7（2026-11-29）
- 状态：设计 + 可运行原型；**未完成真实数据校准与原生 App**
- 测试：57 个单元测试通过
- 一页纸评审：[review.html](review.html)

---

## 1. 已交付

### 设计与决策

| 文档 | 内容 |
|---|---|
| [00-决策简报](docs/00-决策简报.md) | 8 项已确认决策 + 待评审项 |
| [01-产品与体验设计](docs/01-产品与体验设计.md) | 用户、MVP、四屏流程、相机契约 |
| [02-技术架构与算法](docs/02-技术架构与算法.md) | 端侧推理、关键点、相位、评分、云端边界 |
| [03-动作评分规则](docs/03-动作评分规则.md) | 4 个动作的指标/阈值/扣分/话术 |
| [04-数据训练与评测](docs/04-数据训练与评测.md) | 采集、标注、训练、验收门槛 |
| [05-路线图与风险](docs/05-路线图与风险.md) | 16 周路线、成本、许可 |
| [06-设计决策日志](docs/06-设计决策日志.md) | D01–D19 |
| [07-内部评分手册](docs/07-内部评分手册.md) | 评分员操作手册 |
| [08-真实视频验证记录](docs/08-真实视频验证记录.md) | 真实视频结果、bug、修复 |
| [09-徒手深蹲拍摄脚本](docs/09-徒手深蹲拍摄脚本.md) | 3–5 人拍摄协议 |
| [10-教练评审工作表](docs/10-教练评审工作表.pdf) | 2 小时抽审 |
| [11-数据采集包](docs/11-数据采集包.pdf) | 同意书/信息表/记录/删除 |
| [12-训练与关键点评测](docs/12-训练与关键点评测.md) | YOLO 转换/训练/PCK/OKS |
| [13-ONNX 与移动端部署](docs/13-ONNX与移动端部署.md) | 导出/输入输出/benchmark |
| [14-交付审计](docs/14-交付审计.md) | 测试/链接/hash/数据状态/未完成项 |

### 可运行原型

| 模块 | 位置 | 状态 |
|---|---|---|
| 评分引擎 | `prototype/form_engine/` | 4 动作 + 建议练习 + 报告 |
| 真实视频管线 | `prototype/run_video_demo.py` | YOLO26n-pose + 机位/变式门禁 |
| 校准工具链 | `prototype/calibrate_dataset.py` 等 | 覆盖率 → 标注 → κ/F1 → 阈值建议 |
| 训练管线 | `prototype/training/` | 标注转换 + 训练脚本 + PCK/OKS |
| ONNX | `models/yolo26n-pose.onnx` | `[1,300,57]`，11.6 MB |
| 浏览器 PWA | `web-demo/` | 视频/摄像头 + 骨架 + 计数 + 踝覆盖 + 导出 |

---

## 2. 怎么跑

```powershell
# 测试
python prototype\run_tests.py

# 合成报告
python -m prototype.demo
python -m prototype.demo_lunge

# 真实视频（本地模型）
python -m prototype.run_video_demo `
  --video prototype/data/source/matlab-squat/SquatExerciseVideo.mp4 `
  --variant bodyweight --model models/yolo26n-pose.pt `
  --out prototype/out/video-demo-matlab

# 浏览器 PWA
python -m http.server 8765 --bind 127.0.0.1 --directory web-demo
# http://127.0.0.1:8765/
```

---

## 3. 证据

- MathWorks 徒手侧面样本：1299 帧、7 rep、踝 100%、总分 54.5；机位实际是侧前 30–45°，不能当校准标签。
- 用户首段 M01：17 rep、踝 91.5%、4 组（3/5/4/5）；D20 后 61.2 分。
- 用户 M02 侧面：14 rep、踝 95.7%、3 组（4/5/5）、49.3 分。
- 用户 M03 侧面：15 rep、踝 92.4%、3 组（5/5/5）、58.5 分；节奏全部 fail。
- 当前数据：3 人 / 3 段 / 46 rep；truth 136/136，但与 engine 完全一致，不能校准阈值；目标还差 3 段 + 盲评。
- 开源：AGPL-3.0；APK：dist/FormCoach-0.1.0-debug.apk（WebView 包装，真机未验证；resources.arsc 已改为未压缩解决 -124）。
- 全蹲模式：D21，`--depth-profile full`；M02 49.3→75.0。
- 发现并修复“侧面平衡误杀”：旧阈值 0.08 肩宽把每个 rep 判 fail；D19 改为 `not_assessed`，报告显示“部分评估”。
- 3 段 Mixkit 数据：752 过顶、21273 踝 48%、52116 正面；全部被覆盖率/变式门禁拦下。
- ONNX：CPU 37 ms，PyTorch/ONNX 关键点最大差 2.2 px。

---

## 4. 未完成 / 阻塞

| 项 | 阻塞原因 | 需要谁 |
|---|---|---|
| 真实阈值校准 | 缺 3–5 人严格侧面视频与教练 truth | 你/教练 |
| YOLO26 微调 | 缺标注数据 | 算法 |
| 原生 App | 本机无 Flutter/Android 工具链 | 开发 |
| 教练评审 | 2 小时抽审未做 | 教练 |
| 商业许可 | AGPL-3.0，闭源需企业许可/替代 | 你/法务 |

---

## 5. 下一步可选

### A. 继续等校准数据（推荐）

按 09 拍 3–5 人 → `calibrate_dataset` → 标注 → κ/F1 → 阈值建议 → 教练评审 → 冻结 v1.0 阈值。

### B. 先做 Android 原型 APK

用 WebView/Capacitor 包装现有 PWA，能安装、能开相机；**不是最终 Flutter + 原生推理架构**，只用于演示/内测。需要安装 JDK + Android SDK + Gradle。

### C. 冻结设计，转开发交接

不再加功能；把接口、验收、排期、风险整理给开发团队。当前 `HANDOFF.md` 可作为起点。

---

## 6. 开放问题

1. D19 侧面平衡永久不评，还是以后用足部接触/3D 补？——待教练评审。
2. 原生 App 是否坚持 Flutter + CameraX/AVFoundation，还是先用 WebView APK 抢内测？——待你决定。
3. 校准数据的归属/保留期限？——数据采集包默认 12 个月，需你确认。
















