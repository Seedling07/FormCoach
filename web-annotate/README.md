# 标注表 Web UI

给评分员用的逐 rep 标注页：engine 状态预填，点 P/W/F/?，填备注，导出 CSV。

## 运行

```powershell
cd M:\all4system\workflow\form-coach
python -m prototype.serve 8766 --bind 127.0.0.1 --directory .
```

打开 <http://127.0.0.1:8766/web-annotate/>：默认显示 M01；M02 用 <http://127.0.0.1:8766/web-annotate/?clip=M02_side_standard>；M03 用 <http://127.0.0.1:8766/web-annotate/?clip=M03_side_standard>。

盲评模式：加 `&blind=1`（M01：`?blind=1`；M02：`?clip=M02_side_standard&blind=1`），隐藏 engine 状态，使用独立 localStorage key，导出文件名带 `_blind`。校准阈值应优先用盲评数据，避免被 engine 锚定。

- 默认载入 `prototype/out/calibration-raw/annotation_sheet.csv`；
- 自动载入 `prototype/data/raw/<clip_id>.mp4`；点每行“▶”跳到该 rep，到 `end_t` 自动暂停；
- 若自动载入失败，点“载入 CSV”；视频需放在 `prototype/data/raw/`；
- 数据只存本机 `localStorage`，不上传；
- **填完必须点“导出 CSV”或“导出全部 truth”**；换端口（8765/8766）会换 origin，旧 truth 不会自动出现；
- 导出 `annotation_sheet_filled_<clip>.csv` 或 `annotation_sheet_all_filled.csv`。

## 导出后

```powershell
copy prototype/out/calibration-raw/annotation_sheet_filled_S01_M_175_70_standard_t1.csv prototype/out/calibration-raw/annotation_sheet.csv
python -m prototype.score_agreement --reps prototype/out/calibration-raw/reps.csv --annotations prototype/out/calibration-raw/annotation_sheet.csv --out prototype/out/calibration-raw
```

`SQUAT_BALANCE` 是 `not_assessed`，不计入 0/51 进度，也不参与一致性；只填深度/躯干/节奏即可。

多个片段可以分别导出，然后一次合并分析：

```powershell
python -m prototype.score_agreement `
  --reps prototype/out/calibration-raw/reps.csv `
  --annotations annotation_M01.csv annotation_M02.csv `
  --out prototype/out/calibration-raw
```



