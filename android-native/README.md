# FormCoach Native（Camera2 + ONNX Runtime）

CameraX 在这台 HyperOS / Android 17 设备上 `configure` 超时；本工程改用 **Camera2 直接实现**，绕开 CameraX（D23）。

## 已打通

- Camera2 预览 + `ImageReader` YUV_420_888；
- 只取 `ImageReader` 帧，自己转 ARGB、旋转、绘制到 `ImageView`；
- 竖屏 3:4，骨架 `OverlayView` 与画面同一坐标系；
- 256×256 letterbox 输入；
- ONNX Runtime Android CPU 推理（2 线程，`model-256.onnx`，[1,300,57]）；
- REP / 得分 / 膝角 / fps 叠加；
- 中文轻度化 UI：大号“次数 / 得分 / 教练提示”，减少 fps/ms 等技术信息；
- 右上角切换前置/后置；前置换镜像预览；左上角手电筒仅后置可用；
- 实时建议：站好准备下蹲、再蹲低一点、别蹲太深、上身别前倾、慢一点等；
- EMA 平滑 + 2 帧确认 + 有效 rep 过滤（最低膝角 >115° 或时长 <0.8s 不计）；
- “结束并查看报告”：总 rep、组数、平均分、主要问题；
- 真机实测：**约 39–47 ms/帧，17–19 fps**（连续发热后 11–13 fps）。

## 未完成

- 19 fps 仍未到 30；NNAPI/XNNPACK/4 线程均未提速，需要换推理后端或更小模型；
- 原生当前只接深蹲；俯卧撑/平板/弓步仍在 Python 规则层；
- 校准未完成：3 人 / 3 段 / 46 rep，目标 3 人 / 6 段 + 盲评；
- 未做训练历史/导出/账号。

## 构建

```powershell
$env:JAVA_HOME = "..\.toolchain\jdk\jdk-17.0.13+11"
$env:GRADLE_USER_HOME = "..\.gradle"
$env:TEMP = "..\.tmp"
$env:TMP = $env:TEMP
..\.toolchain\gradle\gradle-8.7\bin\gradle.bat assembleDebug
```

测试：

```powershell
..\.toolchain\gradle\gradle-8.7\bin\gradle.bat test
```

依赖：ONNX Runtime Android 1.22.0；CameraX 仅为历史残留（当前代码不使用）。

## 安装

```powershell
adb install -r app\build\outputs\apk\debug\app-debug.apk
```

包名 `com.formcoach.nativeapp`。当前 APK 为 debug 签名，仅用于自测/比赛演示。

## 许可

AGPL-3.0；ONNX Runtime 为 MIT；CameraX 为 Apache-2.0（当前未使用）。


