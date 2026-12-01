# Changelog

## 0.1.0-native — 2026-11-30

- CameraX + ONNX Runtime 原生工程；竖屏 3:4；256 输入；待真机验证。

## 0.1.0-android — 2026-11-29

- 首个安卓 APK（WebView 包装 PWA）：`dist/FormCoach-0.1.0-debug.apk`；
- 包名 `com.formcoach.app`，minSdk 24 / targetSdk 34；
- 相机权限、`getUserMedia` 授权、离线 assets；
- 竖屏 3:4 画布、手机端 256 输入；真机约 12 fps（WebView WASM 上限）；
- 本地 loopback asset server（COOP/COEP 尝试；WebView 未启用 COI，线程仍为 1）；
- debug 签名，仅测试；真机未验证；`resources.arsc` 改为未压缩 + 4 字节对齐，修复 Android 11+ 安装报错 -124。

## 0.1.7 — 2026-11-29

- D21 独立全蹲模式：30–80° pass，与平行模式分开评分；
- D22 开源 AGPL-3.0、不商业化；
- M03 实拍：15 rep、3 组、58.5 分；
- truth 136/136 与 engine 完全一致，标记为“不可用于阈值校准”；
- 标注 UI 增加盲评模式、导出全部 truth、按片段进度；
- 安卓 APK 构建链路（aapt2/d8/apksigner）；
- 57 个单元测试。

## 0.1.6 — 2026-11-29

- D20 严格大腿平行：80–105° pass；50–80° warning；<50° fail；
- M01 17-rep 真实视频验证；
- 报告按组汇总、有效 rep；
- 53 个单元测试。

## 0.1.0 — 2026-11-26

- 设计包、规则引擎、ONNX/PWA 原型。



