# FormCoach Android（WebView 短期版）

这是 **安卓可安装 APK** 的短期实现：把 `web-demo` PWA 装进 Android WebView，保留离线资源、相机权限和端侧 ONNX 推理。手机端固定 256 输入、竖屏 3:4；真机实测约 12 fps（WebView WASM 上限），30 fps 需原生 CameraX。

- 包名：`com.formcoach.app`
- minSdk 24 / targetSdk 34
- 版本：`0.1.0`
- 产物：`../dist/FormCoach-0.1.0-debug.apk`
- 许可：AGPL-3.0，见根目录 `LICENSE` / `NOTICE.md`

## 这是什么 / 不是什么

**是**：一个可安装、可打开相机、可离线跑 PWA 的安卓壳。

**不是**：原生 CameraX 应用；相机预览、权限、推理都走 WebView。首屏和模型加载会比原生慢，发热/帧率也未在真机验证。

## 安装

```powershell
adb install -r ..\dist\FormCoach-0.1.0-debug.apk
```

或在本机用脚本（会设置可写的 TEMP 并抓 `FormCoachWeb` 日志）：

```powershell
..\scripts\install_apk.ps1
```

或把 APK 传到手机，允许“安装未知来源”后安装。

首次打开会申请相机权限；拒绝后仍可看视频/示例，但不能实时识别。

调试：APK 已启用 WebView 调试，可用 Chrome 打开 `chrome://inspect`；控制台日志看 `adb logcat -s FormCoachWeb`。

## 构建（手动，无需 Gradle）

本机工具链放在 `.toolchain/`（不提交）：

- JDK 17
- Android SDK platform 34、build-tools 34.0.0
- `aapt2` / `d8` / `zipalign` / `apksigner`

关键步骤：

```powershell
$sdk = "..\.toolchain\android-sdk"
$bt  = "$sdk\build-tools\34.0.0"
$jdk = "..\.toolchain\jdk\jdk-17.0.13+11"
$env:JAVA_HOME = $jdk

# 1. 资源 + assets
& "$bt\aapt2.exe" compile --dir app\src\main\res -o build\res.zip
& "$bt\aapt2.exe" link -o build\app-unsigned.apk `
  -I "$sdk\platforms\android-34\android.jar" `
  --manifest app\src\main\AndroidManifest.xml `
  -R build\res.zip -A app\src\main\assets `
  --auto-add-overlay --min-sdk-version 24 --target-sdk-version 34 `
  --version-code 1 --version-name 0.1.0

# 2. Java -> dex
& "$jdk\bin\javac.exe" -encoding UTF-8 -source 17 -target 17 `
  -classpath "$sdk\platforms\android-34\android.jar" `
  -d build\classes app\src\main\java\com\formcoach\app\MainActivity.java
& "$bt\d8.bat" --lib "$sdk\platforms\android-34\android.jar" --min-api 24 `
  --output build\dex (Get-ChildItem build\classes -Recurse -Filter *.class).FullName

# 3. 把 classes.dex 加进 APK
Push-Location build\dex
& "$jdk\bin\jar.exe" uf ..\app-unsigned.apk classes.dex
Pop-Location

# 4. Windows 下 aapt2 可能把 assets 写成反斜杠，重写 zip 为正斜杠
#    见 scripts/fix_apk_assets.py

# 5. 对齐 + 签名
& "$bt\zipalign.exe" -f 4 build\app-unsigned-fixed.apk build\app-aligned.apk
& "$bt\apksigner.bat" sign --ks ..\.toolchain\debug.keystore `
  --ks-key-alias androiddebugkey --ks-pass pass:android --key-pass pass:android `
  --out build\FormCoach-debug.apk build\app-aligned.apk
```

`scripts/verify_apk.py` 会检查 `resources.arsc` 未压缩/4 字节对齐、assets 正斜杠、dex/HTML 存在、release hash；建议每次发 APK 前跑一次。

`scripts/fix_apk_assets.py` 负责把 `assets\web\...` 改成 `assets/web/...`，否则 `getAssets().open("web/index.html")` 找不到文件；同时把 `resources.arsc` 存为未压缩，避免 Android 11+ 报 `-124 ... resources.arsc ... aligned`。

## 已验证 / 未验证

已验证：

- `aapt2 dump badging`：包名、launchable activity、minSdk 24/targetSdk 34；
- `apksigner verify`：debug 签名有效；
- `zipalign -c`：对齐通过；
- APK 内含 `classes.dex` 和 `assets/web/index.html`、`model.onnx`、ORT wasm。

未验证：

- 真机相机预览/推理帧率；
- Android WebView 的 `getUserMedia` 在目标机型上的兼容性；
- 横竖屏切换、后台恢复；
- 应用商店合规/隐私政策。

## 下一步

1. 在 1 台安卓真机安装，跑“相机→骨架→计数”；
2. 测 WebView 的相机权限、模型加载时间、发热；
3. 如果 WebView 帧率不够，再换原生 CameraX + LiteRT/ONNX Runtime；
4. 开源发布时附 `LICENSE`、`NOTICE.md`，不要把用户视频/标注打进 APK。





