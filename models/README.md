# 模型文件

| 文件 | 用途 | 许可 |
|---|---|---|
| `yolo26n-pose.pt` | PyTorch 权重，训练/验证 | AGPL-3.0（Ultralytics） |
| `yolo26n-pose.onnx` | 端到端 ONNX（`[1,300,57]`），移动端部署/benchmark | 同上 |

- 权重来源：Hugging Face 镜像 `openvision/yolo26-n-pose`，COCO-17 预训练；
- 当前**未在 FormCoach 数据上微调**，只用于管线验证；
- 输入/输出契约见 [13-ONNX 与移动端部署](../docs/13-ONNX与移动端部署.md)；
- 商业闭源发布前必须取得 Ultralytics Enterprise License 或换 Apache-2.0 方案。
