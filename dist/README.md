# FormCoach 0.1.0 Android APK

- 文件：`FormCoach-0.1.0-debug.apk`
- 大小：23,287,421
- SHA256：`A3C4C8C15EB548FE596247879AD46ADDDD9F6410BC9EB3F5E60360B88D1554E1`
- 包名：`com.formcoach.app`
- minSdk 24 / targetSdk 34
- 签名：Android debug key（仅测试，不可用于商店发布）

## 安装

```powershell
adb install -r FormCoach-0.1.0-debug.apk
```

或传到手机，允许“安装未知来源”后安装。

## 这是什么

WebView 包装 `web-demo` PWA：

- 离线 assets（模型/ORT wasm/示例视频）；
- 首次启动申请相机权限；
- `getUserMedia` 权限由 `WebChromeClient.onPermissionRequest` 授予；
- 相机页面在 `https://appassets.androidplatform.net/assets/web/index.html`。

## 已验证

`python scripts/verify_apk.py`：resources.arsc 未压缩/4 字节对齐、assets 正斜杠、dex/HTML 存在。

## 已验证

- `apksigner verify` 通过；
- `zipalign -c` 通过；
- `aapt dump badging` 包名/launchable activity 正确；
- APK 内含 `classes.dex`、`assets/web/index.html`、`model.onnx`、ORT wasm。

## 未验证

- 真机安装/启动；
- 相机权限弹窗与实时预览；
- WebView 的 `getUserMedia` 兼容性；
- 推理帧率、发热、后台恢复；
- 应用商店/隐私合规。

## 许可

AGPL-3.0，见根目录 `LICENSE` / `NOTICE.md`。第三方 YOLO26 权重同为 AGPL-3.0。







