# 13 · ONNX 导出与移动端部署

- 版本：v0.1（2026-11-26）
- 目的：把 PyTorch 模型变成手机可用的推理包，并验证导出前后的数值一致性
- 模型：`models/yolo26n-pose.pt` → `models/yolo26n-pose.onnx`
- 脚本：[benchmark_onnx.py](../prototype/benchmark_onnx.py)

---

## 1. 导出命令（Windows 可跑 ONNX）

```powershell
# 端到端输出（推荐移动端）：300 个候选，带 NMS/end2end
python -c "from ultralytics import YOLO; YOLO('models/yolo26n-pose.pt').export(format='onnx', imgsz=640, nms=True)"

# 原始输出（需自己解码 + NMS）：56 x 8400
python -c "from ultralytics import YOLO; YOLO('models/yolo26n-pose.pt').export(format='onnx', imgsz=640, nms=False)"
```

导出产物：

| 文件 | 大小 | 输出 |
|---|---:|---|
| `models/yolo26n-pose.onnx` | 11.6 MB | `[1, 300, 57]`（nms=True） |

**建议移动端用 `nms=True` 的 300×57 输出**：后处理简单，不需要在手机上实现 NMS。

---

## 2. 输入/输出契约

### 输入

```
name: images
shape: [1, 3, 640, 640]
type: float32
layout: NCHW
color: RGB
scale: /255
pad: letterbox 114
```

### 输出（nms=True）

```
name: output0
shape: [1, 300, 57]

每个候选 57 维：
  [0:4]   bbox: cx, cy, w, h（640 输入坐标系）
  [4]     score
  [5]     class（单类 person，恒 0）
  [6:57]  17 × (x, y, conf)
```

- 取 `score` 最高且大于阈值的候选；
- 关键点坐标从 640 letterbox 反变换回原图；
- 置信度低于 0.3 的关键点标为缺失；
- 单人场景取 score 最高；多人后续再做跟踪。

> 注意：不同 Ultralytics 版本的输出布局可能不同；必须在导出时固定版本，并把 layout 写进模型 manifest。

---

## 3. 实测（桌面 CPU，非手机）

环境：i9-13900H，ONNX Runtime 1.32.0，CPUExecutionProvider，640×640，20 次。

| 指标 | 结果 |
|---|---:|
| ONNX 平均延迟 | **37.1 ms** |
| p50 | 37.5 ms |
| p95 | 40.8 ms |
| 最高 person score | 0.888 |
| PyTorch vs ONNX 关键点最大差 | **2.20 px** |

结论：

- ONNX 导出后数值一致（2.2 px 属于 letterbox/插值差异，可接受）；
- 桌面 CPU 37 ms ≈ 27 FPS，但这**不能推算手机**；
- 手机上还要加相机采集、预处理、渲染，目标仍是中端机 ≥15 FPS。

模型文件：[yolo26n-pose.onnx](../models/yolo26n-pose.onnx)。可用 [Netron](https://netron.app) 打开查看结构。

---

## 4. 手机端部署路径

### Android

1. `yolo26n-pose.onnx` → LiteRT/TFLite（建议 Linux/macOS 导出）；
2. INT8 全整数量化，校准集 500–1000 帧；
3. NNAPI/GPU delegate；失败回退 CPU；
4. 输入 `[1,3,640,640]`，输出 `[1,300,57]`；
5. 预处理与 Python 逐像素一致（RGB、/255、letterbox 114）。

### iOS

1. 导出 Core ML（`format='coreml'`，FP16）；
2. `MLModel` + Vision/CoreVideo；
3. 输出布局同上；
4. 注意 Core ML 的 NMS/端到端支持，导出后必须用同一张图比对。

### 量化验收

- INT8 后 OKS 下降 ≤1.5 个点；
- 膝/肘角 MAE 增加 ≤2°；
- 真机 p95 延迟 ≤80 ms（中端）；
- 连续 10 分钟不降频到 10 FPS 以下。

---

## 5. 模型 manifest

```json
{
  "name": "yolo26n-pose",
  "version": "0.1.0",
  "input": {"shape": [1, 3, 640, 640], "color": "RGB", "scale": 0.0039215686, "pad": 114},
  "output": {"shape": [1, 300, 57], "layout": "cxcywh_score_class_kpts"},
  "kpt_shape": [17, 3],
  "sha256": "...",
  "min_app_version": "0.1.0",
  "license": "AGPL-3.0 (Ultralytics)"
}
```

模型与阈值分开版本化；manifest 写入 App/OTA 包，端侧校验 sha256。

---

## 6. 当前状态与限制

- ONNX 导出、CPU benchmark、PyTorch/ONNX 一致性已验证；
- **TFLite/Core ML 尚未导出**：LiteRT 导出在 Windows 上受限，建议 Linux/macOS；
- **没有手机真机数据**：37 ms 是桌面 CPU，不是手机；
- 许可证仍是 AGPL-3.0，商业化前需企业许可/替代方案；
- 模型尚未在 FormCoach 数据上微调，当前只是 COCO 预训练权重。

下一步：拿到校准数据 → 微调 → 导出 LiteRT/Core ML → 真机 benchmark。
