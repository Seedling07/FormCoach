# 贡献指南

项目是 **AGPL-3.0 开源、不商业化**。提交代码即表示同意以 AGPL-3.0 发布。

## 可以贡献

- 规则/评分逻辑（带单元测试）；
- 安卓 WebView 兼容性、相机权限、真机问题；
- 标注工具、报告可读性；
- 文档、翻译、隐私/安全改进。

## 不要提交

- 用户实拍视频、教练标注、姓名/身高/体重等个人信息；
- `.toolchain/`、`dist/*.apk`、`*.keystore`、`prototype/out/`；
- 未授权的第三方视频/音乐/图片。

## 开发

```powershell
python prototype/run_tests.py
python scripts/check_md_links.py
```

要求：

- Python 3.12；
- 测试通过，链接 0 broken；
- 新规则要有正例/反例测试；
- 不要在 UI 里默认展示 engine 状态给评分员（校准必须盲评）。

## 数据与校准

- 校准数据只在本机，`prototype/data/raw`、`validation` 已被 `.gitignore` 排除；
- 评分员使用盲评模式 `?blind=1`，不要先看 engine；
- 136/136 与 engine 一致的 truth 只能证明“可复现”，不能证明“正确”。

## 许可

- 代码：AGPL-3.0；
- YOLO26 权重：AGPL-3.0（Ultralytics）；
- 第三方素材：见 `NOTICE.md` 与 `prototype/data/README.md`。
