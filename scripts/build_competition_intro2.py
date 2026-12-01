"""Build the competition brief DOCX (clean two-page version)."""

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

OUT = Path(__file__).resolve().parents[1] / "申报比赛" / "形准FormCoach-项目简介-v2.docx"
DARK = RGBColor(0x1F, 0x3A, 0x5F)
BLUE = RGBColor(0x1F, 0x4E, 0x79)
GRAY = RGBColor(0x59, 0x59, 0x59)
BODY = RGBColor(0x22, 0x22, 0x22)


def cn(run, size=10, bold=False, color=BODY, name="宋体"):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:eastAsia", "w:ascii", "w:hAnsi"):
        rfonts.set(qn(attr), name)


def shade(cell, fill):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcpr.append(shd)


def table_margins(table, top=60, bottom=60, left=110, right=110):
    mar = OxmlElement("w:tblCellMar")
    for side, value in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(value))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    table._tbl.tblPr.append(mar)


def bottom_border(p, color="1F4E79", sz=8):
    ppr = p._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(sz))
    bottom.set(qn("w:space"), "3")
    bottom.set(qn("w:color"), color)
    borders.append(bottom)
    ppr.append(borders)


def heading(doc, text, num):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    cn(p.add_run(num + "  "), 12.5, True, BLUE)
    cn(p.add_run(text), 12.5, True, BLUE)
    bottom_border(p)


def body(doc, text, indent=True):
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.1
    p.paragraph_format.space_after = Pt(2)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if indent:
        p.paragraph_format.first_line_indent = Cm(0.7)
    cn(p.add_run(text), 9.3, False, BODY)


def bullet(doc, lead, text=""):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.5)
    p.paragraph_format.first_line_indent = Cm(-0.3)
    p.paragraph_format.line_spacing = 1.08
    p.paragraph_format.space_after = Pt(1)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    cn(p.add_run("• "), 10, True, BLUE)
    if lead:
        cn(p.add_run(lead), 9.3, True, DARK)
    cn(p.add_run(text), 9.3, False, BODY)


def page_number(paragraph):
    run = paragraph.add_run()
    f1 = OxmlElement("w:fldChar")
    f1.set(qn("w:fldCharType"), "begin")
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = "PAGE"
    f2 = OxmlElement("w:fldChar")
    f2.set(qn("w:fldCharType"), "end")
    run._r.append(f1)
    run._r.append(it)
    run._r.append(f2)
    cn(run, 9, False, GRAY)


doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21), Cm(29.3)
sec.top_margin, sec.bottom_margin = Cm(1.2), Cm(1.0)
sec.left_margin = sec.right_margin = Cm(2.1)
normal = doc.styles["Normal"]
normal.font.name = "宋体"
normal.font.size = Pt(10)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

hp = sec.header.paragraphs[0]
hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
cn(hp.add_run("项目简介 · 申报比赛用"), 9, False, GRAY)

fp = sec.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
cn(fp.add_run("形准 FormCoach · 开源 AGPL-3.0 · 第 "), 9, False, GRAY)
page_number(fp)
cn(fp.add_run(" 页"), 9, False, GRAY)

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(0)
p.paragraph_format.space_after = Pt(0)
cn(p.add_run("形准 FormCoach"), 24, True, DARK, "微软雅黑")
p = doc.add_paragraph()
p.paragraph_format.space_after = Pt(6)
cn(p.add_run("端侧 AI 徒手动作教练 · 项目简介"), 14, True, BLUE, "微软雅黑")

info = [
    ("项目名称", "形准 FormCoach——端侧 AI 徒手动作教练"),
    ("参赛组别", "【待填】"),
    ("申报单位", "【待填】"),
    ("项目负责人", "【待填】    指导教师：【待填】"),
    ("联系方式", "【待填】"),
]
t = doc.add_table(rows=len(info), cols=2)
t.alignment = WD_TABLE_ALIGNMENT.CENTER
t.autofit = False
table_margins(t)
for i, (k, v) in enumerate(info):
    left, right = t.rows[i].cells
    left.width, right.width = Cm(3.0), Cm(13.8)
    left.text = right.text = ""
    cn(left.paragraphs[0].add_run(k), 9.5, True, DARK)
    shade(left, "F2F2F2")
    cn(right.paragraphs[0].add_run(v), 9.5, False, BODY)

box = doc.add_table(rows=1, cols=1)
box.alignment = WD_TABLE_ALIGNMENT.CENTER
cell = box.rows[0].cells[0]
shade(cell, "EAF2F8")
table_margins(box, 100, 100, 140, 140)
cell.text = ""
p = cell.paragraphs[0]
p.paragraph_format.line_spacing = 1.15
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
cn(p.add_run("一句话介绍："), 10, True, BLUE)
cn(p.add_run(
    "一部手机、无需器械，用端侧 YOLO26 识别 17 个人体关键点，"
    "把深蹲等动作拆成可解释的关节角度指标，逐次评分并给出可执行的纠正建议；"
    "视频不上传，开源可审计。"
), 10, False, BODY)

heading(doc, "项目背景：动作评估缺一个“低成本闭环”", "一")
body(doc,
     "居家健身、学生体育练习和基层健身房普遍缺少即时、专业的动作反馈。"
     "动作不标准，轻则训练效果差，重则伤膝、伤腰。现有方案有三个缺口：")
bullet(doc, "成本高：", "依赖教练或可穿戴设备，成本高、难以规模化；")
bullet(doc, "隐私弱：", "多数 AI 健身 App 把视频上传云端，隐私风险大、弱网不可用；")
bullet(doc, "不可解释：", "端到端“黑盒打分”只给分数，不解释哪里错了、怎么改。")
body(doc,
     "手机摄像头已经普及。端侧小模型 + 可解释规则，是让动作评估低成本下沉的现实路径；"
     "这也是本项目选择“手机 + 离线 + 开源”的原因。")

heading(doc, "方案与技术路线", "二")
bullet(doc, "拍摄：", "侧面全身、脚踝入镜，竖屏 3:4；一次拍摄覆盖多组动作。")
bullet(doc, "识别：",
       "YOLO26n-pose（COCO-17），导出 256×256 ONNX；安卓端 Camera2 + ONNX Runtime CPU 推理，"
       "当前真机 39–41 ms/帧、17–19 fps；WebView 演示版约 12 fps。")
bullet(doc, "评估：",
       "自动切分每一次 rep、按休息间隔分组；用二维关节角度计算深度、躯干前倾、节奏与左右平衡；"
       "按权重汇总为 0–100 分，每个扣分项对应一条解释。")
bullet(doc, "建议：", "规则引擎输出“先改什么 + 一句口令 + 一个练习动作”，不做无法解释的端到端评分。")
bullet(doc, "隐私：", "视频与关键点只在手机本地处理，不上传；开源代码可审计。")

doc.add_page_break()

heading(doc, "关键指标（当前实测）", "三")
metrics = [
    ("端侧推理", "39–41 ms/帧", "256 输入，Camera2 + ONNX Runtime CPU"),
    ("真机帧率", "17–19 fps", "连续使用发热后 11–13 fps"),
    ("安卓 APK", "33 MB", "minSdk 24，debug 签名，可直接安装"),
    ("动作规则", "4 个", "深蹲、俯卧撑、平板、弓步"),
    ("真实数据", "3 人 / 3 段 / 46 rep", "侧面；目标 3 人 / 6 段"),
    ("工程质量", "57 个单元测试", "评分另有独立 JUnit 测试"),
]
t = doc.add_table(rows=1, cols=3)
t.alignment = WD_TABLE_ALIGNMENT.CENTER
t.style = "Table Grid"
table_margins(t)
for c, text in zip(t.rows[0].cells, ["指标", "当前", "说明"]):
    c.text = ""
    cn(c.paragraphs[0].add_run(text), 9.5, True, DARK)
    shade(c, "D9E2F3")
for row in metrics:
    cells = t.add_row().cells
    for c, text in zip(cells, row):
        c.text = ""
        cn(c.paragraphs[0].add_run(text), 9.5, c is cells[0], BODY)
for row in t.rows:
    row.cells[0].width, row.cells[1].width, row.cells[2].width = Cm(3.2), Cm(4.4), Cm(9.0)

heading(doc, "创新点", "四")
bullet(doc, "端侧可解释评分：",
       "不是黑盒分类，而是“关键点 → 角度 → 规则 → 分数 → 建议”的完整链路，教练可复核、可修改。")
bullet(doc, "平行/全蹲双模式：",
       "同一段视频，平行模式 49 分、全蹲模式 75 分；两种标准独立评分，避免“习惯全蹲的人被一律判低分”。")
bullet(doc, "可校准的评估工程：",
       "覆盖率门禁、盲评标注、κ/F1 与 95% CI、阈值回放；不是“自己说准”，而是可复现的校准流程。")
bullet(doc, "低成本与开源：",
       "AGPL-3.0、不商业化；旧手机也能跑，适合学校、社区和基层健身场景。")

heading(doc, "当前进展与坦诚的边界", "五")
bullet(doc, "安卓 APK 已打通：",
       "Camera2 预览、竖屏 3:4、骨架叠加、逐 rep 计数、得分与实时建议；"
       "“结束并查看报告”可输出组数、平均分和主要问题。")
bullet(doc, "规则引擎：", "深蹲、俯卧撑、平板、弓步 4 个动作；安卓端当前先打通深蹲。")
bullet(doc, "真实数据：", "真实视频 3 名受试者、3 段侧面、46 个 rep；已有逐 rep 报告和评审表。")
bullet(doc, "校准进度：", "目标 3 人/6 段/评分员一致性 ≥80%；当前 3 人/3 段，正在补第 4–6 段和盲评数据。")
body(doc,
     "项目已主动识别并公开一个标注风险：初版 136 条评分与引擎完全一致，无法用于阈值校准；"
     "现已改为“隐藏引擎结果”的盲评流程。我们不把“一致”包装成“正确”，这是项目严谨性的一部分。")

heading(doc, "应用场景与社会价值", "六")
bullet(doc, "家庭健身：", "手机支架 + 一面墙，随时获得动作反馈。")
bullet(doc, "学校体育：", "教师难以逐人纠正，可作为课后练习的辅助工具。")
bullet(doc, "基层健身房/社区：", "低成本标准化动作筛查。")
bullet(doc, "隐私：", "视频不出手机，适合隐私敏感人群。")


heading(doc, "开源与可持续", "七")
body(doc,
     "项目以 AGPL-3.0 开源、不商业化：代码、模型改动和评估流程对用户可获取；"
     "用户视频与标注不进入公开仓库。后续通过学校、教练社群和开源贡献者共建，不依赖付费墙。")

heading(doc, "下一步计划", "八")
roadmap = [
    "补足 6 段可标注视频 + 第二评分员盲评，完成 κ/F1 与阈值建议；",
    "原生端从 19 fps 优化到 25–30 fps（模型/推理后端）；",
    "补齐组间休息、组汇总、训练历史与报告导出；",
    "扩展俯卧撑、平板、弓步，并请教练抽审后冻结 v1.0。",
]
for i, text in enumerate(roadmap, 1):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.5)
    p.paragraph_format.first_line_indent = Cm(-0.3)
    p.paragraph_format.line_spacing = 1.08
    p.paragraph_format.space_after = Pt(1)
    cn(p.add_run(f"{i}. "), 9.3, True, BLUE)
    cn(p.add_run(text), 9.3, False, BODY)

body(doc,
     "团队：负责人【待填】、算法/开发【待填】、指导教师【待填】、教练顾问【待填】。",
     indent=False)

doc.core_properties.title = "形准 FormCoach · 项目简介（申报比赛用）"
doc.core_properties.subject = "手机端 AI 动作教练"
doc.core_properties.author = "FormCoach"
OUT.parent.mkdir(parents=True, exist_ok=True)
doc.save(OUT)
print(f"wrote {OUT}")


