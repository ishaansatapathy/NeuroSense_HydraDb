"""
Canonical gesture id list — keep in sync with website/src/config/gestures.ts and ghost_hand.POSES.
"""
from __future__ import annotations

GESTURE_IDS: tuple[str, ...] = (
    "open_hand",
    "fist",
    "point",
    "thumbs_up",
    "peace_sign",
    "ok_sign",
    "pinch",
    "flat_hand",
    "shaka",
    "rock_on",
    "stop_hand",
    "claw",
    "pinch_wide",
    "tripod_grasp",
    "lateral_pinch",
    "number_one",
    "number_two",
    "number_three",
    "number_four",
    "number_five",
    "relaxed_spread",
    "half_fist",
    "index_only",
    "thumb_out",
    "spread_wide",
)

# Arm exercises: scored from the arm pose, not the hand shape (website/src/lib/armPose.ts)
ARM_EXERCISE_IDS: tuple[str, ...] = ("arm_raise", "elbow_flex", "shoulder_abduct", "wrist_circle")

# Everything a session can contain: hand poses and arm exercises
EXERCISE_IDS: tuple[str, ...] = GESTURE_IDS + ARM_EXERCISE_IDS
