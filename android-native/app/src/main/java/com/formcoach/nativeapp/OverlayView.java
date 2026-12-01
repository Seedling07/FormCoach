package com.formcoach.nativeapp;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.util.AttributeSet;
import android.view.View;

public class OverlayView extends View {
    private static final int[][] BONES = {
            {5, 6}, {5, 7}, {7, 9}, {6, 8}, {8, 10},
            {5, 11}, {6, 12}, {11, 12},
            {11, 13}, {13, 15}, {12, 14}, {14, 16}
    };

    private final Paint bone = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint joint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);

    private final float[] xs = new float[17];
    private final float[] ys = new float[17];
    private final boolean[] valid = new boolean[17];
    private String stats = "";

    public OverlayView(Context context) { this(context, null); }

    public OverlayView(Context context, AttributeSet attrs) {
        super(context, attrs);
        bone.setColor(Color.rgb(125, 211, 252));
        bone.setStrokeWidth(5f);
        bone.setStyle(Paint.Style.STROKE);
        joint.setColor(Color.WHITE);
        joint.setStyle(Paint.Style.FILL);
        text.setColor(Color.WHITE);
        text.setTextSize(42f);
        text.setShadowLayer(6f, 0f, 2f, Color.BLACK);
        setWillNotDraw(false);
    }

    public void setPose(float[] px, float[] py, boolean[] ok) {
        for (int i = 0; i < 17; i++) {
            xs[i] = px[i];
            ys[i] = py[i];
            valid[i] = ok[i];
        }
        invalidate();
    }

    public void clearPose() {
        for (int i = 0; i < 17; i++) valid[i] = false;
        invalidate();
    }

    public void setStats(String value) {
        stats = value;
        invalidate();
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        for (int[] b : BONES) {
            if (valid[b[0]] && valid[b[1]]) {
                canvas.drawLine(xs[b[0]], ys[b[0]], xs[b[1]], ys[b[1]], bone);
            }
        }
        for (int i = 0; i < 17; i++) {
            if (valid[i]) canvas.drawCircle(xs[i], ys[i], 7f, joint);
        }
        if (!stats.isEmpty()) canvas.drawText(stats, 32f, 64f, text);
    }
}


