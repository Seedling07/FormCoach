# NOTICE

FormCoach（形准）是一个开源项目，整体以 **AGPL-3.0** 发布，见 [LICENSE](LICENSE)。

## 第三方组件

| 组件 | 许可 | 说明 |
|---|---|---|
| Ultralytics YOLO26 / `yolo26n-pose.pt` | AGPL-3.0 | 模型权重与训练/推理代码；分发或提供网络服务时必须遵守 AGPL |
| ONNX Runtime / onnxruntime-web | MIT | 端侧推理运行时 |
| 示例视频 | 见 `prototype/data/README.md` | Mixkit / MathWorks 素材仅内部验证，不随应用分发 |
| 用户实拍视频 | 仅项目内部 | 不进入开源仓库；分发前需单独授权 |

## 为什么选 AGPL

- 项目目标改为**开源应用，不商业化**；
- YOLO26 默认 AGPL-3.0，闭源分发需要企业许可；
- 采用 AGPL 可以让代码、模型改动和网络服务对用户保持可获取；
- 如果未来要闭源商业化，必须重新评估许可，不能直接沿用本仓库。

## 分发注意

- 发布 APK/源码时附带 `LICENSE` 与本 `NOTICE`；
- 修改 YOLO26 或 FormCoach 代码后，需按 AGPL 提供对应源码；
- 不要把用户实拍视频、教练标注或个人数据打进公开仓库。
