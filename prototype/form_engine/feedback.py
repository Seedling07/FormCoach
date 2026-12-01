"""Turn rule-engine findings into actionable drills.

The rule engine answers "what is wrong"; this module answers "what should the
user do next". It is deliberately template-based (no LLM in the loop) so the
advice is reviewable, testable, and safe.
"""

from __future__ import annotations

from dataclasses import dataclass

from .types import Report


@dataclass(frozen=True)
class Drill:
    code: str
    title: str
    why: str
    dose: str
    cue: str
    regression: str
    progression: str


DRILLS: dict[str, Drill] = {
    "SQUAT_DEPTH": Drill(
        "SQUAT_DEPTH",
        "箱式深蹲",
        "用箱子/椅子设定“大腿接近平行”的深度，解决蹲不深或不敢蹲。",
        "3 组 × 8 次，臀部轻碰箱面，不坐下",
        "下蹲时膝盖朝脚尖方向，底部停 1 秒",
        "扶椅深蹲（双手扶椅背，减轻负重）",
        "暂停深蹲（底部停 2 秒）",
    ),
    "SQUAT_TORSO": Drill(
        "SQUAT_TORSO",
        "高脚杯深蹲（轻负荷）+ 踝背屈拉伸",
        "躯干过度前倾常与踝/髋活动度或核心控制有关；轻负荷高脚杯有助于把胸口立起来。",
        "高脚杯深蹲 3×10；踝背屈拉伸 2×30 秒/侧",
        "胸口“打开”，下蹲时想象头顶向上顶",
        "靠墙深蹲（背贴墙，减少前倾）",
        "徒手深蹲（标准节奏）",
    ),
    "SQUAT_TEMPO": Drill(
        "SQUAT_TEMPO",
        "3-1-2 节奏深蹲",
        "把“下蹲 3 秒、底部 1 秒、起身 2 秒”做成节拍，降低借力和失控。",
        "3 组 × 6 次，用节拍器/口令",
        "下蹲像“坐向身后的椅子”，不要自由落体",
        "箱式深蹲 + 慢速下蹲",
        "正常节奏徒手深蹲",
    ),
    "SQUAT_BALANCE": Drill(
        "SQUAT_BALANCE",
        "靠墙静蹲 + 慢速徒手深蹲",
        "先建立稳定的脚底压力和躯干控制，再追求次数。",
        "靠墙静蹲 3×30 秒；慢速深蹲 3×6",
        "脚掌三点踩实（大脚趾、小脚趾、脚跟）",
        "扶椅深蹲",
        "标准徒手深蹲",
    ),
    "SQUAT_VALGUS": Drill(
        "SQUAT_VALGUS",
        "弹力带侧向走 + 蚌式开合",
        "膝内扣常与臀中肌控制不足有关；先练髋外展/外旋控制，再回到深蹲。",
        "侧向走 3×12 步/侧；蚌式 3×12/侧",
        "起身时把膝盖往小脚趾方向推",
        "无带侧向走",
        "徒手深蹲 + 镜子反馈",
    ),
    "SQUAT_SYMMETRY": Drill(
        "SQUAT_SYMMETRY",
        "单侧箱式深蹲",
        "两侧膝角差明显时，先用单侧动作找出弱侧，再补量。",
        "3 组 × 8 次/侧，弱侧先做",
        "弱侧脚掌踩实，不要向强侧“借力”",
        "双腿箱式深蹲",
        "单侧徒手深蹲",
    ),
    "PUSHUP_DEPTH": Drill(
        "PUSHUP_DEPTH",
        "斜面俯卧撑",
        "用斜面降低难度，先做到完整幅度（胸口接近支撑面），再降高度。",
        "3 组 × 10 次，胸口轻触斜面",
        "身体一条线，胸口先下去",
        "跪姿俯卧撑",
        "标准俯卧撑",
    ),
    "PUSHUP_BODY_LINE": Drill(
        "PUSHUP_BODY_LINE",
        "死虫 + 斜面俯卧撑",
        "塌腰/撅臀通常是核心抗伸展控制不足；先练核心，再练完整俯卧撑。",
        "死虫 3×8/侧；斜面俯卧撑 3×10",
        "肋骨收住，臀部夹紧，身体像一块板",
        "靠墙俯卧撑",
        "标准俯卧撑",
    ),
    "PUSHUP_HAND": Drill(
        "PUSHUP_HAND",
        "肩胛俯卧撑",
        "手位太前/太后会增加肩关节压力；先练肩胛控制与手在肩下的位置。",
        "3 组 × 10 次，手臂伸直，只动肩胛",
        "手腕在肩膀正下方，肘窝朝前",
        "靠墙肩胛俯卧撑",
        "标准俯卧撑",
    ),
    "PUSHUP_TEMPO": Drill(
        "PUSHUP_TEMPO",
        "3-1-2 节奏俯卧撑",
        "用节奏降低惯性，提升控制。",
        "3 组 × 6 次",
        "下放 3 秒，底部停 1 秒，推起 2 秒",
        "跪姿节奏俯卧撑",
        "标准俯卧撑",
    ),
    "PLANK_BODY_LINE": Drill(
        "PLANK_BODY_LINE",
        "靠墙平板 + 臀桥",
        "先建立“肋骨-骨盆”控制，再延长平板时间。",
        "靠墙平板 3×30 秒；臀桥 3×12",
        "收紧核心，臀部与肩同高",
        "跪姿平板",
        "标准平板 3×40 秒",
    ),
    "PLANK_SHOULDER": Drill(
        "PLANK_SHOULDER",
        "肘撑肩胛俯卧撑",
        "肩膀不在肘上方会增加肩部负担；先练肩胛前伸/后缩控制。",
        "3 组 × 10 次",
        "肩膀主动“推离”地面",
        "靠墙版本",
        "标准平板",
    ),
    "PLANK_HEAD": Drill(
        "PLANK_HEAD",
        "靠墙收下巴",
        "头抬太高/太低会让颈椎代偿；先练中立位。",
        "2 组 × 10 次，每次停 3 秒",
        "后脑勺向后顶墙，眼睛看地面",
        "坐姿收下巴",
        "平板中保持",
    ),
    "PLANK_STABILITY": Drill(
        "PLANK_STABILITY",
        "死虫",
        "髋部晃动通常来自核心抗旋转/抗伸展不足。",
        "3 组 × 8 次/侧",
        "腰背贴地，四肢缓慢远伸",
        "单侧死虫",
        "平板 + 抬脚",
    ),
    "LUNGE_DEPTH": Drill(
        "LUNGE_DEPTH",
        "分腿蹲（扶椅）",
        "先用扶椅分腿蹲建立前腿控制和深度，再过渡到完整弓步。",
        "3 组 × 8 次/侧",
        "前脚踩实，后膝向下不向前冲",
        "扶椅分腿蹲（小幅度）",
        "完整弓步蹲",
    ),
    "LUNGE_TORSO": Drill(
        "LUNGE_TORSO",
        "靠墙分腿蹲",
        "躯干前倾常与髋屈肌紧张/核心控制有关；靠墙能提供反馈。",
        "3 组 × 8 次/侧",
        "后脑勺、上背、臀部贴墙",
        "扶椅分腿蹲",
        "完整弓步蹲",
    ),
    "LUNGE_KNEE": Drill(
        "LUNGE_KNEE",
        "侧向弓步 + 臀中肌激活",
        "前膝内扣需要先练髋外展/外旋控制。",
        "侧向弓步 3×10/侧；蚌式 3×12/侧",
        "前膝对准第二脚趾",
        "扶椅分腿蹲",
        "完整弓步蹲",
    ),
    "LUNGE_STEP": Drill(
        "LUNGE_STEP",
        "标记步长分腿蹲",
        "步长太小/太大都会让膝盖和髋关节压力增加；用地面标记固定步长。",
        "3 组 × 8 次/侧，脚踩标记",
        "前脚踝在膝盖正下方附近",
        "缩短步长 + 扶椅",
        "完整弓步蹲",
    ),
    "LUNGE_BALANCE": Drill(
        "LUNGE_BALANCE",
        "扶椅单腿平衡 + 分腿蹲",
        "先建立单腿稳定，再增加动作幅度。",
        "单腿站立 3×30 秒/侧；分腿蹲 3×8/侧",
        "脚掌三点踩实，身体不要左右晃",
        "双手扶椅",
        "完整弓步蹲",
    ),
    "SAFE_KNEE_VALGUS": Drill(
        "SAFE_KNEE_VALGUS",
        "弹力带侧向走 + 蚌式开合",
        "膝内扣是优先处理的安全项；先降难度/次数，练髋外展控制。",
        "侧向走 3×12 步/侧；蚌式 3×12/侧",
        "膝盖对准小脚趾，不要向内夹",
        "无带侧向走",
        "徒手深蹲（镜子反馈）",
    ),
    "SAFE_LUMBAR_SAG": Drill(
        "SAFE_LUMBAR_SAG",
        "靠墙平板 + 死虫",
        "腰部下沉说明核心抗伸展不足；先降难度，避免腰椎代偿。",
        "靠墙平板 3×30 秒；死虫 3×8/侧",
        "肋骨收住，腰背不要塌",
        "跪姿平板",
        "标准平板",
    ),
}


MAINTENANCE = Drill(
    "MAINTENANCE",
    "保持动作质量",
    "本次没有明显问题；维持当前动作质量，逐步增加次数/难度。",
    "2–3 组 × 8–12 次，保留 1–2 次余力",
    "动作可控，最后 1–2 次仍然标准",
    "减次数/减幅度",
    "增加 1–2 次或减少休息",
)


def _priority(code: str, report: Report) -> tuple[int, float]:
    if code.startswith("SAFE_"):
        return (0, -100.0)
    for c in report.top_issues:
        if c.code == code:
            return (1, -(c.weight * c.severity))
    return (2, 0.0)


def recommend(report: Report, limit: int = 2) -> list[Drill]:
    """Return up to `limit` drills, safety first, then the highest-weight issue.

    Returns an empty list when the clip has no valid reps / no score: in that
    case the correct advice is "fix the capture", not a training drill.
    """
    if not report.reps or report.score is None:
        return []
    codes: list[str] = []
    for c in report.top_issues:
        if c.code in DRILLS and c.code not in codes:
            codes.append(c.code)
    for r in report.reps:
        for c in r.issues:
            if c.code in DRILLS and c.code not in codes:
                codes.append(c.code)
    codes.sort(key=lambda code: _priority(code, report), reverse=False)
    picked = [DRILLS[c] for c in codes[:limit]]
    return picked or [MAINTENANCE]


def plan_text(report: Report, limit: int = 2) -> str:
    drills = recommend(report, limit)
    if not drills:
        return "本次拍摄质量不足/没有完整动作；先按机位引导重拍，暂不建议训练动作。"
    if len(drills) == 1 and drills[0].code == "MAINTENANCE":
        return "维持当前动作质量；下次训练增加 1–2 次或减少休息。"
    parts = [f"{d.title}（{d.dose}）" for d in drills]
    return "下次训练先做：" + "；".join(parts) + "。"
