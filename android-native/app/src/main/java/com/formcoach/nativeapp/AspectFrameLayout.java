package com.formcoach.nativeapp;

import android.content.Context;
import android.util.AttributeSet;
import android.widget.FrameLayout;

public class AspectFrameLayout extends FrameLayout {
    private float aspect = 4f / 3f;

    public AspectFrameLayout(Context context) { super(context); }
    public AspectFrameLayout(Context context, AttributeSet attrs) { super(context, attrs); }

    public void setAspect(float aspect) {
        this.aspect = aspect;
        requestLayout();
    }

    @Override
    protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
        int width = MeasureSpec.getSize(widthMeasureSpec);
        int height = Math.round(width / aspect);
        int maxHeight = MeasureSpec.getSize(heightMeasureSpec);
        if (maxHeight > 0 && height > maxHeight) height = maxHeight;
        measureChildren(MeasureSpec.makeMeasureSpec(width, MeasureSpec.EXACTLY),
                MeasureSpec.makeMeasureSpec(height, MeasureSpec.EXACTLY));
        setMeasuredDimension(width, height);
    }
}

