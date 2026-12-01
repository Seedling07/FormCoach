package com.formcoach.nativeapp;

/** Pure scoring logic for one squat rep; kept testable off-device. */
public final class SquatScorer {
    private SquatScorer() { }

    public static final class Result {
        public final float score;
        public final String advice;

        Result(float score, String advice) {
            this.score = score;
            this.advice = advice;
        }
    }

    public static Result score(float minKnee, float maxTorso, float duration) {
        float depth = minKnee >= 80 && minKnee <= 105 ? 100
                : minKnee >= 50 && minKnee <= 115 ? 60 : 0;
        float torso = maxTorso <= 40 ? 100 : maxTorso <= 50 ? 60 : 0;
        float tempo = duration >= 1.2f && duration <= 3.0f ? 100
                : duration >= 0.8f && duration <= 4.0f ? 60 : 0;
        float total = 0.5f * depth + 0.3f * torso + 0.2f * tempo;

        String advice;
        if (minKnee < 50) advice = "蹲得过深，回到大腿平行";
        else if (minKnee < 80) advice = "深度偏深，接近全蹲，注意标准";
        else if (minKnee > 105) advice = "深度不够，再蹲低一点";
        else if (maxTorso > 50) advice = "躯干前倾，收紧核心";
        else if (duration < 1.2f) advice = "下放过快，放慢节奏";
        else if (duration > 3.0f) advice = "节奏偏慢，保持连贯";
        else advice = "动作达标，保持";
        return new Result(total, advice);
    }
}
