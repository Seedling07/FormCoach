"""FormCoach rule-engine prototype (squat / push-up / plank)."""

from .config import load_thresholds
from .feedback import Drill, plan_text, recommend
from .rules import assess_lunge, assess_plank, assess_pushup, assess_squat, assess_squat_front
from .synthetic import make_lunge_sequence, make_plank_sequence, make_pushup_sequence, make_squat_sequence
from .types import Check, PoseFrame, PoseSequence, Rep, Report

__all__ = [
    "Check",
    "Drill",
    "PoseFrame",
    "PoseSequence",
    "Rep",
    "Report",
    "assess_plank",
    "assess_pushup",
    "assess_squat",
    "assess_squat_front",
    "assess_lunge",
    "load_thresholds",
    "make_plank_sequence",
    "make_pushup_sequence",
    "make_squat_sequence",
    "make_lunge_sequence",
    "plan_text",
    "recommend",
]
