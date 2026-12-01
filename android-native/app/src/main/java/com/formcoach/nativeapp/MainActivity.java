package com.formcoach.nativeapp;

import android.Manifest;
import android.app.Dialog;
import android.media.AudioManager;
import android.media.ToneGenerator;
import android.os.CountDownTimer;
import android.os.Looper;
import android.content.Context;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.graphics.ImageFormat;
import android.graphics.Paint;
import android.graphics.Rect;
import android.hardware.camera2.CameraCaptureSession;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CaptureRequest;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.media.Image;
import android.media.ImageReader;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.SystemClock;
import android.util.Log;
import android.util.Size;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.ImageButton;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import androidx.activity.ComponentActivity;
import androidx.annotation.NonNull;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.FloatBuffer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

import ai.onnxruntime.OnnxTensor;
import ai.onnxruntime.OrtEnvironment;
import ai.onnxruntime.OrtSession;

public class MainActivity extends ComponentActivity {
    private static final int INPUT = 256;
    private static final int REQ_CAMERA = 7;

    private ImageView preview;
    private OverlayView overlay;
    private TextView status;
    private LinearLayout hud;
    private LinearLayout bottomPanel;
    private LinearLayout adviceCard;
    private TextView repValue;
    private TextView scoreValue;
    private TextView adviceText;
    private TextView debugText;

    private HandlerThread cameraThread;
    private Handler cameraHandler;
    private CameraManager cameraManager;
    private CameraDevice cameraDevice;
    private CameraCaptureSession captureSession;
    private ImageReader imageReader;
    private int previewW = 640;
    private int previewH = 480;
    private int sensorOrientation = 90;

    private final ExecutorService inferExecutor = Executors.newSingleThreadExecutor();
    private final AtomicBoolean busy = new AtomicBoolean(false);

    private OrtEnvironment env;
    private OrtSession session;
    private String inputName;

    private volatile int reps = 0;
    private volatile boolean down = false;
    private volatile float lastKnee = Float.NaN;
    private volatile float lastScore = Float.NaN;
    private volatile String lastAdvice = "等待动作";
    private boolean inRep = false;
    private float smoothKnee = Float.NaN;
    private float smoothTorso = Float.NaN;
    private int downFrames = 0;
    private int upFrames = 0;
    private long lastPoseAt = 0;
    private long lastScoreAt = 0;
    private long lastRepEndAt = 0;
    private int setIndex = 1;
    private boolean finished = false;
    private Button endBtn;
    private ImageButton switchBtn;
    private ImageButton flashBtn;
    private TextView timerText;
    private boolean recording = false;
    private long timerStart = 0;
    private final Handler uiHandler = new Handler(Looper.getMainLooper());
    private ToneGenerator tone;
    private CountDownTimer countdownTimer;
    private boolean countdownShown = false;
    private int targetReps = 10;
    private int targetSets = 3;
    private int repInSet = 0;
    private int completedSets = 0;
    private TextView repLabelView;
    private TextView repSuffixView;
    private Button backBtn;
    private Dialog setupDialog;
    private boolean flashOn = false;
    private CaptureRequest.Builder requestBuilder;
    private String cameraId;
    private boolean useFront = true;
    private boolean frontCamera = false;
    private final List<Rep> repList = new ArrayList<>();
    private long repStart = 0;
    private float repMinKnee = 180f;
    private float repMaxTorso = 0f;
    private volatile float lastMs = 0f;
    private volatile float fps = 0f;
    private volatile long lastFrameAt = 0;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        buildUi();
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA)
                != PackageManager.PERMISSION_GRANTED) {
            ActivityCompat.requestPermissions(this, new String[]{Manifest.permission.CAMERA}, REQ_CAMERA);
        } else {
            initOrt();
            beginCountdown();
        }
    }

    private void buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.BLACK);

        LinearLayout topBar = new LinearLayout(this);
        topBar.setOrientation(LinearLayout.HORIZONTAL);
        topBar.setGravity(Gravity.CENTER_VERTICAL);
        topBar.setPadding(dp(16), dp(8), dp(12), dp(6));

        TextView brand = new TextView(this);
        brand.setText("形准 · 动作教练");
        brand.setTextColor(Color.rgb(203, 213, 225));
        brand.setTextSize(14);
        topBar.addView(brand, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        timerText = new TextView(this);
        timerText.setText("00:00");
        timerText.setTextColor(Color.WHITE);
        timerText.setTextSize(16);
        timerText.setTypeface(android.graphics.Typeface.MONOSPACE, android.graphics.Typeface.BOLD);
        timerText.setGravity(Gravity.CENTER);
        topBar.addView(timerText, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        flashBtn = iconButton(R.drawable.flash_off);
        flashBtn.setOnClickListener(v -> toggleFlash());
        LinearLayout.LayoutParams flashLp = new LinearLayout.LayoutParams(dp(44), dp(44));
        flashLp.setMargins(0, 0, dp(8), 0);
        topBar.addView(flashBtn, flashLp);

        switchBtn = iconButton(R.drawable.camera_switch);
        switchBtn.setOnClickListener(v -> switchCamera());
        topBar.addView(switchBtn, new LinearLayout.LayoutParams(dp(44), dp(44)));

        root.addView(topBar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        AspectFrameLayout stage = new AspectFrameLayout(this);
        stage.setAspect(3f / 4f);
        preview = new ImageView(this);
        preview.setScaleType(ImageView.ScaleType.FIT_CENTER);
        stage.addView(preview, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        overlay = new OverlayView(this);
        stage.addView(overlay, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        hud = new LinearLayout(this);
        hud.setOrientation(LinearLayout.VERTICAL);
        hud.setPadding(dp(14), dp(14), dp(14), dp(12));
        stage.addView(hud, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        LinearLayout topRow = new LinearLayout(this);
        topRow.setOrientation(LinearLayout.HORIZONTAL);
        topRow.setGravity(Gravity.TOP);
        hud.addView(topRow, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        LinearLayout repCard = card();
        repCard.setGravity(Gravity.CENTER_VERTICAL);
        repLabelView = label("第 1 组 · 次数");
        repCard.addView(repLabelView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        LinearLayout repRow = new LinearLayout(this);
        repRow.setOrientation(LinearLayout.HORIZONTAL);
        repRow.setGravity(Gravity.BOTTOM);
        repValue = valueText("0", 54);
        repRow.addView(repValue, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        repSuffixView = new TextView(this);
        repSuffixView.setText(" / 10 次");
        repSuffixView.setTextColor(Color.rgb(203, 213, 225));
        repSuffixView.setTextSize(15);
        repSuffixView.setPadding(0, 0, 0, dp(8));
        repRow.addView(repSuffixView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        repCard.addView(repRow, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        LinearLayout.LayoutParams repLp = new LinearLayout.LayoutParams(
                0, dp(118), 1f);
        repLp.setMargins(0, 0, dp(8), 0);
        topRow.addView(repCard, repLp);

        LinearLayout scoreCard = card();
        scoreCard.setGravity(Gravity.CENTER_VERTICAL);
        scoreCard.addView(label("得分"), new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        LinearLayout scoreRow = new LinearLayout(this);
        scoreRow.setOrientation(LinearLayout.HORIZONTAL);
        scoreRow.setGravity(Gravity.CENTER_VERTICAL);
        scoreValue = valueText("待评", 28);
        scoreRow.addView(scoreValue, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        TextView scoreSuffix = new TextView(this);
        scoreSuffix.setText(" 分");
        scoreSuffix.setTextColor(Color.rgb(203, 213, 225));
        scoreSuffix.setTextSize(15);
        scoreRow.addView(scoreSuffix, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        scoreCard.addView(scoreRow, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        topRow.addView(scoreCard, new LinearLayout.LayoutParams(
                0, dp(118), 1f));

        int stageHeight = Math.round(getResources().getDisplayMetrics().widthPixels * 4f / 3f);
        root.addView(stage, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, stageHeight));

        View gap = new View(this);
        root.addView(gap, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        bottomPanel = new LinearLayout(this);
        bottomPanel.setOrientation(LinearLayout.VERTICAL);
        bottomPanel.setPadding(dp(16), 0, dp(16), dp(12));

        adviceCard = card();
        adviceCard.setBackground(rounded(Color.argb(235, 8, 15, 30), 18));
        TextView adviceLabel = label("教练提示");
        adviceLabel.setTextColor(Color.rgb(125, 211, 252));
        adviceLabel.setTextSize(12);
        adviceCard.addView(adviceLabel, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        adviceText = new TextView(this);
        adviceText.setText("站好，准备下蹲");
        adviceText.setTextColor(Color.WHITE);
        adviceText.setTextSize(21);
        adviceText.setLineSpacing(dp(2), 1f);
        adviceText.setPadding(0, dp(4), 0, 0);
        adviceCard.addView(adviceText, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        LinearLayout.LayoutParams adviceLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        adviceLp.setMargins(0, dp(6), 0, 0);
        bottomPanel.addView(adviceCard, adviceLp);

        debugText = new TextView(this);
        debugText.setText("");
        debugText.setTextColor(Color.argb(170, 203, 213, 225));
        debugText.setTextSize(10);
        debugText.setGravity(Gravity.END);
        debugText.setVisibility(View.GONE);
        bottomPanel.addView(debugText, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        status = new TextView(this);
        status.setTextColor(Color.WHITE);
        status.setTextSize(18f);
        status.setGravity(Gravity.CENTER);
        status.setLineSpacing(dp(5), 1f);
        status.setPadding(dp(20), dp(14), dp(20), dp(14));
        status.setText("");
        status.setVisibility(View.GONE);
        bottomPanel.addView(status, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        endBtn = new Button(this);
        endBtn.setText("结束并看报告");
        endBtn.setTextSize(16);
        endBtn.setAllCaps(false);
        endBtn.setTextColor(Color.WHITE);
        endBtn.setBackground(rounded(Color.rgb(37, 99, 235), 22));
        endBtn.setPadding(0, dp(12), 0, dp(12));
        endBtn.setStateListAnimator(null);
        endBtn.setOnClickListener(v -> {
            if (finished) resetSession(); else finishSession();
        });
        bottomPanel.addView(endBtn, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        root.addView(bottomPanel, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        setContentView(root);
    }

    private ImageButton iconButton(int res) {
        ImageButton button = new ImageButton(this);
        button.setImageResource(res);
        button.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
        button.setPadding(dp(11), dp(11), dp(11), dp(11));
        button.setBackground(rounded(Color.argb(190, 15, 23, 42), 22));
        return button;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private LinearLayout card() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(14), dp(10), dp(14), dp(10));
        card.setBackground(rounded(Color.argb(210, 15, 23, 42), 18));
        return card;
    }

    private GradientDrawable rounded(int color, int radiusDp) {
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(color);
        bg.setCornerRadius(dp(radiusDp));
        return bg;
    }

    private TextView label(String text) {
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextColor(Color.rgb(203, 213, 225));
        view.setTextSize(12);
        view.setLetterSpacing(0.08f);
        return view;
    }

    private TextView valueText(String text, int sizeSp) {
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextColor(Color.WHITE);
        view.setTextSize(sizeSp);
        view.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        view.setIncludeFontPadding(false);
        return view;
    }

    private final Runnable timerTick = new Runnable() {
        @Override
        public void run() {
            if (!recording) return;
            long elapsed = (SystemClock.elapsedRealtime() - timerStart) / 1000;
            timerText.setText(String.format("%02d:%02d", elapsed / 60, elapsed % 60));
            uiHandler.postDelayed(this, 250);
        }
    };

    private LinearLayout stepperRow(String title, int initial, int min, int max,
                                    java.util.function.IntConsumer onChange) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(14), dp(10), dp(14), dp(10));
        row.setBackground(rounded(Color.rgb(17, 27, 48), 16));

        TextView name = new TextView(this);
        name.setText(title);
        name.setTextColor(Color.rgb(203, 213, 225));
        name.setTextSize(15);
        row.addView(name, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        int[] value = {initial};
        TextView number = new TextView(this);
        number.setText(String.valueOf(initial));
        number.setTextColor(Color.WHITE);
        number.setTextSize(24);
        number.setGravity(Gravity.CENTER);
        number.setMinWidth(dp(44));
        cnTypeface(number);

        Button minus = new Button(this);
        minus.setText("−");
        minus.setTextSize(20);
        minus.setAllCaps(false);
        minus.setTextColor(Color.WHITE);
        minus.setBackground(rounded(Color.rgb(30, 41, 59), 14));
        minus.setPadding(0, 0, 0, 0);
        minus.setOnClickListener(v -> {
            value[0] = Math.max(min, value[0] - 1);
            number.setText(String.valueOf(value[0]));
            onChange.accept(value[0]);
        });

        Button plus = new Button(this);
        plus.setText("+");
        plus.setTextSize(20);
        plus.setAllCaps(false);
        plus.setTextColor(Color.WHITE);
        plus.setBackground(rounded(Color.rgb(37, 99, 235), 14));
        plus.setPadding(0, 0, 0, 0);
        plus.setOnClickListener(v -> {
            value[0] = Math.min(max, value[0] + 1);
            number.setText(String.valueOf(value[0]));
            onChange.accept(value[0]);
        });

        row.addView(minus, new LinearLayout.LayoutParams(dp(40), dp(40)));
        row.addView(number, new LinearLayout.LayoutParams(dp(54), ViewGroup.LayoutParams.WRAP_CONTENT));
        row.addView(plus, new LinearLayout.LayoutParams(dp(40), dp(40)));
        return row;
    }

    private void cnTypeface(TextView view) {
        view.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
    }

    private void showSetupDialog() {
        if (setupDialog != null && setupDialog.isShowing()) return;
        Dialog dialog = new Dialog(this, android.R.style.Theme_Black_NoTitleBar_Fullscreen);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setBackgroundColor(Color.rgb(8, 15, 30));
        box.setPadding(dp(26), dp(28), dp(26), dp(28));

        TextView title = new TextView(this);
        title.setText("准备训练");
        title.setTextColor(Color.WHITE);
        title.setTextSize(30);
        cnTypeface(title);
        box.addView(title);

        TextView sub = new TextView(this);
        sub.setText("先选每组次数和组数，再开始倒数");
        sub.setTextColor(Color.rgb(148, 163, 184));
        sub.setTextSize(14);
        sub.setPadding(0, dp(6), 0, dp(26));
        box.addView(sub);

        int[] reps = {10};
        int[] sets = {3};
        TextView summary = new TextView(this);
        summary.setTextColor(Color.rgb(147, 197, 253));
        summary.setTextSize(15);
        summary.setGravity(Gravity.CENTER);

        Runnable refreshSummary = () -> summary.setText(
                reps[0] + " 次 × " + sets[0] + " 组 = " + (reps[0] * sets[0]) + " 次");

        box.addView(stepperRow("每组次数", reps[0], 1, 30, v -> { reps[0] = v; refreshSummary.run(); }),
                new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        View gap = new View(this);
        box.addView(gap, new LinearLayout.LayoutParams(1, dp(10)));
        box.addView(stepperRow("组数", sets[0], 1, 10, v -> { sets[0] = v; refreshSummary.run(); }),
                new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        LinearLayout.LayoutParams summaryLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        summaryLp.setMargins(0, dp(20), 0, dp(14));
        box.addView(summary, summaryLp);
        refreshSummary.run();

        Button start = new Button(this);
        start.setText("开始训练");
        start.setTextSize(17);
        start.setAllCaps(false);
        start.setTextColor(Color.WHITE);
        start.setBackground(rounded(Color.rgb(37, 99, 235), 22));
        start.setPadding(0, dp(14), 0, dp(14));
        start.setStateListAnimator(null);
        start.setOnClickListener(v -> {
            targetReps = reps[0];
            targetSets = sets[0];
            dialog.dismiss();
            setupDialog = null;
            repInSet = 0;
            completedSets = 0;
            MainActivity.this.reps = 0;
            repList.clear();
            beginCountdown();
        });
        box.addView(start, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        TextView hint = new TextView(this);
        hint.setText("建议：手机竖放，离人 2–3 米，全身入镜");
        hint.setTextColor(Color.rgb(100, 116, 139));
        hint.setTextSize(12);
        hint.setGravity(Gravity.CENTER);
        hint.setPadding(0, dp(14), 0, 0);
        box.addView(hint);

        dialog.setContentView(box);
        dialog.setCancelable(false);
        dialog.show();
        setupDialog = dialog;
    }


    private void beginCountdown() {
        if (countdownShown) return;
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA)
                != PackageManager.PERMISSION_GRANTED) {
            ActivityCompat.requestPermissions(this, new String[]{Manifest.permission.CAMERA}, REQ_CAMERA);
            return;
        }
        countdownShown = true;
        openCamera();
        hud.setVisibility(View.INVISIBLE);
        bottomPanel.setVisibility(View.INVISIBLE);

        Dialog dialog = new Dialog(this, android.R.style.Theme_Black_NoTitleBar_Fullscreen);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setBackgroundColor(Color.rgb(8, 15, 30));

        TextView hint = new TextView(this);
        hint.setText("准备好");
        hint.setTextColor(Color.rgb(148, 163, 184));
        hint.setTextSize(16);
        hint.setGravity(Gravity.CENTER);
        box.addView(hint);

        TextView number = new TextView(this);
        number.setText("3");
        number.setTextColor(Color.WHITE);
        number.setTextSize(120);
        number.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        number.setGravity(Gravity.CENTER);
        box.addView(number);

        TextView sub = new TextView(this);
        sub.setText("倒数结束后开始计时");
        sub.setTextColor(Color.rgb(148, 163, 184));
        sub.setTextSize(14);
        sub.setGravity(Gravity.CENTER);
        box.addView(sub);

        dialog.setContentView(box);
        dialog.setCancelable(false);
        dialog.show();

        if (tone == null) tone = new ToneGenerator(AudioManager.STREAM_MUSIC, 80);
        countdownTimer = new CountDownTimer(3000, 1000) {
            @Override
            public void onTick(long ms) {
                int sec = (int) Math.ceil(ms / 1000f);
                number.setText(String.valueOf(sec));
                try { tone.startTone(ToneGenerator.TONE_PROP_BEEP, 120); } catch (Exception ignored) { }
            }

            @Override
            public void onFinish() {
                dialog.dismiss();
                hud.setVisibility(View.VISIBLE);
                bottomPanel.setVisibility(View.VISIBLE);
                startRecording();
                try { tone.startTone(ToneGenerator.TONE_PROP_BEEP2, 420); } catch (Exception ignored) { }
            }
        };
        countdownTimer.start();
    }

    private void startRecording() {
        recording = true;
        timerStart = SystemClock.elapsedRealtime();
        timerText.setText("00:00");
        adviceText.setText("站好，准备下蹲");
        uiHandler.removeCallbacks(timerTick);
        uiHandler.post(timerTick);
    }

    private void pauseRecording() {
        if (!recording) return;
        recording = false;
        uiHandler.removeCallbacks(timerTick);
        long elapsed = (SystemClock.elapsedRealtime() - timerStart) / 1000;
        timerText.setText(String.format("%02d:%02d", elapsed / 60, elapsed % 60));
    }

    private void initOrt() {
        if (env != null) return;
        inferExecutor.execute(() -> {
            try {
                env = OrtEnvironment.getEnvironment();
                OrtSession.SessionOptions opts = new OrtSession.SessionOptions();
                opts.setIntraOpNumThreads(2);
                byte[] model = readAsset("model-256.onnx");
                session = env.createSession(model, opts);
                inputName = session.getInputNames().iterator().next();
                runOnUiThread(() -> status.setText("模型就绪"));
            } catch (Exception e) {
                runOnUiThread(() -> showError("模型加载失败：" + e.getMessage()));
            }
        });
    }

    private String pickCameraId(CameraManager cm) throws Exception {
        String front = null;
        String back = null;
        String first = null;
        for (String id : cm.getCameraIdList()) {
            if (first == null) first = id;
            Integer facing = cm.getCameraCharacteristics(id).get(CameraCharacteristics.LENS_FACING);
            if (facing != null && facing == CameraCharacteristics.LENS_FACING_FRONT) front = id;
            else if (facing != null && facing == CameraCharacteristics.LENS_FACING_BACK) back = id;
        }
        if (useFront && front != null) return front;
        if (back != null) return back;
        return first;
    }

    private void openCamera() {
        if (cameraManager != null) return;
        try {
            cameraManager = (CameraManager) getSystemService(Context.CAMERA_SERVICE);
            String id = pickCameraId(cameraManager);
            cameraId = id;
            CameraCharacteristics cc = cameraManager.getCameraCharacteristics(id);
            Integer facing = cc.get(CameraCharacteristics.LENS_FACING);
            frontCamera = facing != null && facing == CameraCharacteristics.LENS_FACING_FRONT;
            Log.d("FormCoachCam", "id=" + id + " facing=" + facing + " front=" + frontCamera);
            runOnUiThread(this::updateFlashUi);
            Integer orientation = cc.get(CameraCharacteristics.SENSOR_ORIENTATION);
            sensorOrientation = orientation == null ? 90 : orientation;
            StreamConfigurationMap map = cc.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
            Size chosen = chooseSize(map.getOutputSizes(ImageFormat.YUV_420_888), 640, 480);
            previewW = chosen.getWidth();
            previewH = chosen.getHeight();

            imageReader = ImageReader.newInstance(previewW, previewH, ImageFormat.YUV_420_888, 3);
            imageReader.setOnImageAvailableListener(this::onImage, cameraHandler());
            if (ActivityCompat.checkSelfPermission(this, Manifest.permission.CAMERA)
                    != PackageManager.PERMISSION_GRANTED) return;
            cameraManager.openCamera(id, new CameraDevice.StateCallback() {
                @Override
                public void onOpened(@NonNull CameraDevice camera) {
                    cameraDevice = camera;
                    createSession();
                }

                @Override
                public void onDisconnected(@NonNull CameraDevice camera) {
                    camera.close();
                    cameraDevice = null;
                }

                @Override
                public void onError(@NonNull CameraDevice camera, int error) {
                    camera.close();
                    cameraDevice = null;
                    runOnUiThread(() -> showError("相机错误：" + error));
                }
            }, cameraHandler());
        } catch (Exception e) {
            runOnUiThread(() -> showError("相机启动失败：" + e.getMessage()));
        }
    }

    private Handler cameraHandler() {
        if (cameraThread == null) {
            cameraThread = new HandlerThread("camera2");
            cameraThread.start();
            cameraHandler = new Handler(cameraThread.getLooper());
        }
        return cameraHandler;
    }

    private void createSession() {
        try {
            cameraDevice.createCaptureSession(
                    Collections.singletonList(imageReader.getSurface()),
                    new CameraCaptureSession.StateCallback() {
                        @Override
                        public void onConfigured(@NonNull CameraCaptureSession session) {
                            captureSession = session;
                            try {
                                CaptureRequest.Builder b = cameraDevice.createCaptureRequest(
                                        CameraDevice.TEMPLATE_PREVIEW);
                                b.addTarget(imageReader.getSurface());
                                b.set(CaptureRequest.CONTROL_AF_MODE,
                                        CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE);
                                b.set(CaptureRequest.CONTROL_AE_MODE, CaptureRequest.CONTROL_AE_MODE_ON);
                                b.set(CaptureRequest.FLASH_MODE,
                                        flashOn ? CaptureRequest.FLASH_MODE_TORCH : CaptureRequest.FLASH_MODE_OFF);
                                requestBuilder = b;
                                session.setRepeatingRequest(b.build(), null, cameraHandler());
                                runOnUiThread(() -> {
                                status.setVisibility(View.GONE);
                                hud.setVisibility(View.VISIBLE);
                                adviceText.setText("站好，准备下蹲");
                            });
                            } catch (Exception e) {
                                runOnUiThread(() -> showError("预览失败：" + e.getMessage()));
                            }
                        }

                        @Override
                        public void onConfigureFailed(@NonNull CameraCaptureSession session) {
                            runOnUiThread(() -> showError("相机会话配置失败"));
                        }
                    }, cameraHandler());
        } catch (Exception e) {
            runOnUiThread(() -> showError("相机会话失败：" + e.getMessage()));
        }
    }

    private void closeCamera() {
        try { if (captureSession != null) captureSession.close(); } catch (Exception ignored) { }
        captureSession = null;
        try { if (cameraDevice != null) cameraDevice.close(); } catch (Exception ignored) { }
        cameraDevice = null;
        try { if (imageReader != null) imageReader.close(); } catch (Exception ignored) { }
        imageReader = null;
        cameraManager = null;
    }

    private void onImage(ImageReader reader) {
        Image image = null;
        try {
            image = reader.acquireLatestImage();
            if (image == null) return;
            Bitmap bmp = yuvToBitmap(image);
            image.close();
            image = null;
            runOnUiThread(() -> preview.setImageBitmap(bmp));
            if (busy.getAndSet(true)) return;
            final Bitmap frame = bmp;
            inferExecutor.execute(() -> runModel(frame));
        } catch (Exception e) {
            runOnUiThread(() -> showError("取帧失败：" + e.getMessage()));
            if (busy.get()) busy.set(false);
        } finally {
            if (image != null) image.close();
        }
    }

    private Bitmap yuvToBitmap(Image image) {
        int imgW = image.getWidth();
        int imgH = image.getHeight();
        boolean rotate = sensorOrientation == 90 || sensorOrientation == 270;
        int outW = rotate ? imgH : imgW;
        int outH = rotate ? imgW : imgH;
        int[] argb = new int[outW * outH];

        Image.Plane[] planes = image.getPlanes();
        ByteBuffer yBuf = planes[0].getBuffer();
        ByteBuffer uBuf = planes[1].getBuffer();
        ByteBuffer vBuf = planes[2].getBuffer();
        int yRow = planes[0].getRowStride();
        int uRow = planes[1].getRowStride();
        int vRow = planes[2].getRowStride();
        int uPix = planes[1].getPixelStride();
        int vPix = planes[2].getPixelStride();

        for (int oy = 0; oy < outH; oy++) {
            for (int ox = 0; ox < outW; ox++) {
                int sx;
                int sy;
                if (sensorOrientation == 90) {
                    sx = oy;
                    sy = imgH - 1 - ox;
                } else if (sensorOrientation == 270) {
                    sx = imgW - 1 - oy;
                    sy = ox;
                } else {
                    sx = ox;
                    sy = oy;
                }
                if (sx < 0 || sx >= imgW || sy < 0 || sy >= imgH) {
                    argb[oy * outW + ox] = Color.BLACK;
                    continue;
                }
                int yi = sy * yRow + sx;
                int ui = (sy / 2) * uRow + (sx / 2) * uPix;
                int vi = (sy / 2) * vRow + (sx / 2) * vPix;
                if (yi >= yBuf.limit() || ui >= uBuf.limit() || vi >= vBuf.limit()) {
                    argb[oy * outW + ox] = Color.BLACK;
                    continue;
                }
                int Y = yBuf.get(yi) & 0xff;
                int U = (uBuf.get(ui) & 0xff) - 128;
                int V = (vBuf.get(vi) & 0xff) - 128;
                int r = clamp((int) (Y + 1.402 * V));
                int g = clamp((int) (Y - 0.344136 * U - 0.714136 * V));
                int b = clamp((int) (Y + 1.772 * U));
                argb[oy * outW + ox] = Color.rgb(r, g, b);
            }
        }
        if (frontCamera) {
            for (int oy = 0; oy < outH; oy++) {
                int row = oy * outW;
                for (int ox = 0; ox < outW / 2; ox++) {
                    int tmp = argb[row + ox];
                    argb[row + ox] = argb[row + outW - 1 - ox];
                    argb[row + outW - 1 - ox] = tmp;
                }
            }
        }
        Bitmap bmp = Bitmap.createBitmap(outW, outH, Bitmap.Config.ARGB_8888);
        bmp.setPixels(argb, 0, outW, 0, 0, outW, outH);
        return bmp;
    }

    private void runModel(Bitmap upright) {
        if (session == null) {
            busy.set(false);
            return;
        }
        Bitmap input = null;
        try {
            input = letterbox(upright);
            int[] px = new int[INPUT * INPUT];
            input.getPixels(px, 0, INPUT, 0, 0, INPUT, INPUT);
            float[] data = new float[3 * INPUT * INPUT];
            for (int i = 0; i < px.length; i++) {
                int c = px[i];
                data[i] = ((c >> 16) & 0xff) / 255f;
                data[INPUT * INPUT + i] = ((c >> 8) & 0xff) / 255f;
                data[2 * INPUT * INPUT + i] = (c & 0xff) / 255f;
            }

            long t0 = SystemClock.elapsedRealtimeNanos();
            try (OnnxTensor tensor = OnnxTensor.createTensor(
                    env, FloatBuffer.wrap(data), new long[]{1, 3, INPUT, INPUT});
                 OrtSession.Result result = session.run(Collections.singletonMap(inputName, tensor))) {
                float[][][] out = (float[][][]) result.get(0).getValue();
                handleOutput(out[0], upright.getWidth(), upright.getHeight());
            }
            lastMs = (SystemClock.elapsedRealtimeNanos() - t0) / 1_000_000f;
            long now = SystemClock.elapsedRealtime();
            if (lastFrameAt > 0) {
                float inst = 1000f / Math.max(1, now - lastFrameAt);
                fps = fps == 0 ? inst : fps * 0.8f + inst * 0.2f;
            }
            lastFrameAt = now;
        } catch (Exception e) {
            runOnUiThread(() -> showError("推理失败：" + e.getMessage()));
        } finally {
            if (input != null) input.recycle();
            busy.set(false);
        }
    }

    private void handleOutput(float[][] det, int outW, int outH) {
        int best = -1;
        float score = 0f;
        for (int i = 0; i < det.length; i++) {
            if (det[i][4] > score) {
                score = det[i][4];
                best = i;
            }
        }
        if (best < 0 || score < 0.35f) {
            runOnUiThread(() -> {
                overlay.clearPose();
                adviceText.setText("把全身放进画面，再站远一点");
                debugText.setText(String.format("%.0f fps", fps));
            });
            return;
        }

        float scale = Math.min(INPUT / (float) outW, INPUT / (float) outH);
        int nw = Math.round(outW * scale);
        int nh = Math.round(outH * scale);
        int padX = (INPUT - nw) / 2;
        int padY = (INPUT - nh) / 2;

        float[] xs = new float[17];
        float[] ys = new float[17];
        boolean[] ok = new boolean[17];
        float[] d = det[best];
        for (int j = 0; j < 17; j++) {
            float x = d[6 + j * 3];
            float y = d[6 + j * 3 + 1];
            float c = d[6 + j * 3 + 2];
            if (c > 0.3f) {
                float ux = (x - padX) / scale;
                float uy = (y - padY) / scale;
                if (ux >= 0 && ux <= outW && uy >= 0 && uy <= outH) {
                    xs[j] = ux / outW * overlay.getWidth();
                    ys[j] = uy / outH * overlay.getHeight();
                    ok[j] = true;
                }
            }
        }

        float knee = Float.NaN;
        if (ok[11] && ok[13] && ok[15]) knee = angle(xs[11], ys[11], xs[13], ys[13], xs[15], ys[15]);
        else if (ok[12] && ok[14] && ok[16]) knee = angle(xs[12], ys[12], xs[14], ys[14], xs[16], ys[16]);

        float torso = Float.NaN;
        int sh = ok[5] && ok[11] && ok[13] ? 5 : (ok[6] && ok[12] && ok[14] ? 6 : -1);
        if (sh >= 0) {
            int hip = sh == 5 ? 11 : 12;
            float dx = xs[sh] - xs[hip];
            float dy = ys[sh] - ys[hip];
            torso = (float) Math.toDegrees(Math.atan2(Math.abs(dx), Math.abs(dy)));
        }

        if (!Float.isNaN(knee)) {
            long now = SystemClock.elapsedRealtime();
            smoothKnee = Float.isNaN(smoothKnee) ? knee : smoothKnee * 0.65f + knee * 0.35f;
            if (!Float.isNaN(torso)) {
                smoothTorso = Float.isNaN(smoothTorso) ? torso : smoothTorso * 0.65f + torso * 0.35f;
            }
            lastPoseAt = now;

            if (now - lastScoreAt > 2000) {
                if (smoothKnee > 150) lastAdvice = "站立准备，开始下蹲";
                else if (smoothKnee > 105) lastAdvice = "深度不够，再蹲低一点";
                else if (smoothKnee < 50) lastAdvice = "蹲得过深，回到大腿平行";
                else if (smoothKnee < 80) lastAdvice = "深度偏深，接近全蹲";
                else if (smoothTorso > 50) lastAdvice = "躯干前倾，收紧核心";
                else lastAdvice = "深度合适，保持";
            }

            if (smoothKnee < 100) {
                downFrames += 1;
                upFrames = 0;
                if (!inRep && downFrames >= 2) {
                    inRep = true;
                    repStart = now;
                    repMinKnee = smoothKnee;
                    repMaxTorso = Float.isNaN(smoothTorso) ? 0f : smoothTorso;
                }
            } else if (smoothKnee > 160) {
                upFrames += 1;
                downFrames = 0;
                if (inRep && upFrames >= 2) {
                    inRep = false;
                    float duration = Math.max(0.1f, (now - repStart) / 1000f);
                    if (repMinKnee > 115) {
                        lastAdvice = "未达到有效深度，再蹲低一点";
                        lastScore = 0f;
                    } else if (duration < 0.8f) {
                        lastAdvice = "下放过快，未计数";
                        lastScore = 0f;
                    } else {
                        SquatScorer.Result r = SquatScorer.score(repMinKnee, repMaxTorso, duration);
                        lastScore = r.score;
                        lastAdvice = r.advice;
                        reps += 1;
                        repInSet += 1;
                        if (lastRepEndAt > 0 && now - lastRepEndAt > 8000) setIndex += 1;
                        repList.add(new Rep(r.score, repMinKnee, repMaxTorso, duration, setIndex));
                        lastRepEndAt = now;
                        if (repInSet >= targetReps) {
                            completedSets += 1;
                            repInSet = 0;
                            if (completedSets >= targetSets) {
                                finishSession();
                                return;
                            }
                            lastAdvice = "第 " + completedSets + " 组完成，休息一下";
                            lastScoreAt = now;
                        }
                    }
                    lastScoreAt = now;
                }
            } else {
                downFrames = 0;
                upFrames = 0;
            }
            if (inRep) {
                repMinKnee = Math.min(repMinKnee, smoothKnee);
                if (!Float.isNaN(smoothTorso)) repMaxTorso = Math.max(repMaxTorso, smoothTorso);
            }
            lastKnee = smoothKnee;
        }

        final float fKnee = lastKnee;
        final float fScore = score;
        final String fAdvice = lastAdvice;
        runOnUiThread(() -> {
            if (finished) return;
            overlay.setPose(xs, ys, ok);
            repValue.setText(String.valueOf(repInSet));
            repLabelView.setText("第 " + Math.min(completedSets + 1, targetSets) + " 组 · 次数");
            repSuffixView.setText(" / " + targetReps + " 次");
            if (Float.isNaN(lastScore)) {
                scoreValue.setText("待评");
                scoreValue.setTextSize(28);
            } else {
                scoreValue.setText(String.format("%.0f", lastScore));
                scoreValue.setTextSize(46);
            }
            scoreValue.setTextColor(scoreColor(lastScore));
            adviceText.setText(friendlyAdvice(fAdvice));
            debugText.setText(String.format("%.0f fps", fps));
        });
    }

    private static Bitmap letterbox(Bitmap src) {
        Bitmap out = Bitmap.createBitmap(INPUT, INPUT, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(out);
        c.drawColor(Color.rgb(114, 114, 114));
        float scale = Math.min(INPUT / (float) src.getWidth(), INPUT / (float) src.getHeight());
        int nw = Math.round(src.getWidth() * scale);
        int nh = Math.round(src.getHeight() * scale);
        int left = (INPUT - nw) / 2;
        int top = (INPUT - nh) / 2;
        Paint p = new Paint(Paint.FILTER_BITMAP_FLAG);
        c.drawBitmap(src, null, new Rect(left, top, left + nw, top + nh), p);
        return out;
    }

    private static int clamp(int v) {
        return Math.max(0, Math.min(255, v));
    }

    private int scoreColor(float score) {
        if (Float.isNaN(score)) return Color.WHITE;
        if (score >= 80) return Color.rgb(134, 239, 172);
        if (score >= 60) return Color.rgb(253, 224, 71);
        return Color.rgb(252, 165, 165);
    }

    private static String friendlyAdvice(String advice) {
        if (advice == null) return "站好，准备下蹲";
        if (advice.contains("站立")) return "站好，准备下蹲";
        if (advice.contains("深度不够")) return "再蹲低一点";
        if (advice.contains("未达到")) return "还没蹲到位，再低一点";
        if (advice.contains("过深")) return "别蹲太深，到大腿平行";
        if (advice.contains("偏深")) return "有点深，保持大腿平行";
        if (advice.contains("前倾")) return "上身别前倾，收紧肚子";
        if (advice.contains("过快")) return "慢一点，别急着起来";
        if (advice.contains("偏慢")) return "连贯一点，别停";
        if (advice.contains("达标") || advice.contains("合适")) return "很好，保持这个深度";
        return "把全身放进画面，开始下蹲";
    }

    private static float angle(float ax, float ay, float bx, float by, float cx, float cy) {
        double abx = ax - bx, aby = ay - by;
        double cbx = cx - bx, cby = cy - by;
        double dot = abx * cbx + aby * cby;
        double mag = Math.hypot(abx, aby) * Math.hypot(cbx, cby);
        if (mag == 0) return Float.NaN;
        return (float) Math.toDegrees(Math.acos(Math.max(-1, Math.min(1, dot / mag))));
    }

    private static Size chooseSize(Size[] sizes, int targetW, int targetH) {
        if (sizes == null || sizes.length == 0) return new Size(targetW, targetH);
        Size best = sizes[0];
        long bestDiff = Long.MAX_VALUE;
        for (Size s : sizes) {
            if (s.getWidth() > 1280 || s.getHeight() > 1280) continue;
            long diff = Math.abs((long) s.getWidth() * s.getHeight() - (long) targetW * targetH);
            if (diff < bestDiff) {
                bestDiff = diff;
                best = s;
            }
        }
        return best;
    }

    private byte[] readAsset(String name) throws Exception {
        try (InputStream is = getAssets().open(name);
             ByteArrayOutputStream bos = new ByteArrayOutputStream()) {
            byte[] buf = new byte[64 * 1024];
            int n;
            while ((n = is.read(buf)) != -1) bos.write(buf, 0, n);
            return bos.toByteArray();
        }
    }

    private void showError(String message) {
        status.setText(message);
        status.setVisibility(View.VISIBLE);
        hud.setVisibility(View.GONE);
    }

    private void switchCamera() {
        useFront = !useFront;
        closeCamera();
        if (adviceText != null) adviceText.setText(useFront ? "前置镜头" : "后置镜头");
        openCamera();
    }

    private void toggleFlash() {
        if (frontCamera || flashBtn == null) return;
        flashOn = !flashOn;
        updateFlashUi();
        try {
            if (requestBuilder != null && captureSession != null) {
                requestBuilder.set(CaptureRequest.FLASH_MODE,
                        flashOn ? CaptureRequest.FLASH_MODE_TORCH : CaptureRequest.FLASH_MODE_OFF);
                captureSession.setRepeatingRequest(requestBuilder.build(), null, cameraHandler());
            }
        } catch (Exception e) {
            showError("闪光灯切换失败：" + e.getMessage());
        }
    }

    private void updateFlashUi() {
        if (flashBtn == null) return;
        flashBtn.setVisibility(frontCamera ? View.GONE : View.VISIBLE);
        flashBtn.setImageResource(flashOn ? R.drawable.flash_on : R.drawable.flash_off);
    }

    private void backToSetup() {
        pauseRecording();
        closeCamera();
        finished = false;
        countdownShown = false;
        hud.setVisibility(View.GONE);
        bottomPanel.setVisibility(View.GONE);
        status.setVisibility(View.GONE);
        showSetupDialog();
    }

    private void finishSession() {
        pauseRecording();
        closeCamera();
        finished = true;
        endBtn.setText("重新开始");
        hud.setVisibility(View.GONE);
        adviceCard.setVisibility(View.GONE);
        status.setVisibility(View.VISIBLE);
        overlay.clearPose();
        if (repList.isEmpty()) {
            status.setText("这次还没识别到完整动作\n站远一点，让全身进画面，再试一次");
            return;
        }
        float sum = 0f;
        int deep = 0, shallow = 0, lean = 0, fast = 0;
        for (Rep r : repList) {
            sum += r.score;
            if (r.minKnee < 50) deep++;
            else if (r.minKnee > 105) shallow++;
            if (r.torso > 50) lean++;
            if (r.duration < 1.2f) fast++;
        }
        float avg = sum / repList.size();
        String issue = "保持动作质量";
        int max = Math.max(Math.max(deep, shallow), Math.max(lean, fast));
        if (max == deep && deep > 0) issue = "蹲得过深，回到大腿平行";
        else if (max == shallow && shallow > 0) issue = "深度不够，再蹲低一点";
        else if (max == lean && lean > 0) issue = "躯干前倾，收紧核心";
        else if (max == fast && fast > 0) issue = "下放过快，放慢节奏";
        status.setText(String.format("这次做了 %d 次 · %d 组\n平均 %.0f 分\n%s",
                repList.size(), Math.max(1, completedSets), avg, friendlyAdvice(issue)));
    }

    private void resetSession() {
        repList.clear();
        reps = 0;
        setIndex = 1;
        lastRepEndAt = 0;
        lastScore = Float.NaN;
        lastAdvice = "等待动作";
        inRep = false;
        downFrames = 0;
        upFrames = 0;
        finished = false;
        endBtn.setText("结束并看报告");
        repValue.setText("0");
        scoreValue.setText("待评");
        scoreValue.setTextSize(28);
        scoreValue.setTextColor(Color.WHITE);
        adviceText.setText("站好，准备下蹲");
        debugText.setText("");
        adviceCard.setVisibility(View.VISIBLE);
        timerText.setText("00:00");
        hud.setVisibility(View.INVISIBLE);
        status.setVisibility(View.GONE);
        countdownShown = false;
        beginCountdown();
    }

    private static final class Rep {
        final float score, minKnee, torso, duration;
        final int set;

        Rep(float score, float minKnee, float torso, float duration, int set) {
            this.score = score;
            this.minKnee = minKnee;
            this.torso = torso;
            this.duration = duration;
            this.set = set;
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, @NonNull String[] permissions,
                                           @NonNull int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQ_CAMERA && grantResults.length > 0
                && grantResults[0] == PackageManager.PERMISSION_GRANTED) {
            initOrt();
            beginCountdown();
        } else {
            showError("未授予相机权限，请到系统设置打开相机");
        }
    }

    @Override
    protected void onPause() {
        closeCamera();
        super.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (recording && cameraManager == null
                && ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA)
                == PackageManager.PERMISSION_GRANTED) openCamera();
    }

    @Override
    protected void onDestroy() {
        closeCamera();
        if (cameraThread != null) cameraThread.quitSafely();
        if (session != null) {
            try { session.close(); } catch (Exception ignored) { }
        }
        inferExecutor.shutdown();
        super.onDestroy();
    }
}




































































