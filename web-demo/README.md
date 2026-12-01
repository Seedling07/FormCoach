# 浏览器 YOLO26 演示

真实 YOLO26n-pose ONNX 在浏览器里跑：视频 → 17 关键点 → 深蹲计数。**不是手机相机版**，但同一模型/输出契约可以迁移到 PWA/Capacitor。

## 运行

```powershell
cd M:\all4system\workflow\form-coach
python -m http.server 8765 --bind 127.0.0.1 --directory web-demo
```

打开 <http://127.0.0.1:8765/>，可以：

- 点“运行示例视频”（视频文件，headless 可测）；
- 点“使用摄像头”请求后置摄像头实时推理（需要浏览器授权；localhost 或 HTTPS）。

- `?auto=1`：自动开始示例视频（用于 headless 截图）。
- 需要 HTTP 服务；直接 `file://` 会因 fetch 限制失败。

## PWA / 离线

- 页面注册 `sw.js`，状态栏显示“离线缓存已就绪”；
- 应用壳（HTML/JS/manifest/图标）预缓存；模型/wasm/示例视频首次加载后按需缓存；
- 浏览器菜单“安装 / 添加到主屏幕”可当独立窗口运行（需 HTTPS 或 localhost）；
- 首次缓存约 40 MB（模型 + wasm），移动网络下注意流量。

## 摄像头模式

- 先弹出“机位校准”：横屏固定、镜头与髋同高、侧对镜头、脚踝/脚掌入镜；勾选“徒手深蹲 + 侧面/脚踝”两项后才打开摄像头；
- 使用 `getUserMedia({video:{facingMode:'environment'}})`，画面只在本机处理；
- 实时循环 80 ms/次，画骨架 + 计数 + 膝角 + 脚踝覆盖率；
- 停止后显示本次计数/最低膝角/踝覆盖；踝覆盖 <70% 判“拍摄质量不足”，不评估深度；
- 本次结果保存到浏览器 `localStorage`（最近 5 条）；
- 报告可**导出 JSON**（`formcoach.session.v1`）和**保存截图**，方便教练评审/校准留档；
- 未在 headless 中验证（无摄像头设备），首次在桌面/手机浏览器需实测权限与性能。

## 文件

| 文件 | 说明 |
|---|---|
| `model.onnx` | YOLO26n-pose 端到端导出（`[1,300,57]`，NMS 已包含） |
| `ort.min.js` + `ort-wasm-*` | ONNX Runtime Web 1.22 + WASM |
| `sample.mp4` | Mixkit 过顶深蹲示例（不适用徒手阈值） |
| `app.js` | 预处理/推理/解码/骨架/计数 |

## 限制

- 示例是**过顶深蹲**，分数/深度只用于演示，不适用徒手深蹲阈值；
- 桌面 WASM 数百 ms/帧（取决于设备），不是手机指标；headless 虚拟时间下计时可能为 0；
- 浏览器摄像头版已实现，但**未在真机/摄像头设备上验证**；正式手机 App 仍建议原生 CameraX/AVFoundation + LiteRT/Core ML；
- 模型许可 AGPL-3.0，仅内部验证。

