package com.personalassetmanagement.app.collector;

import android.accessibilityservice.AccessibilityService;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.Button;
import android.widget.LinearLayout;
import com.personalassetmanagement.app.R;
import com.personalassetmanagement.app.collector.parser.CaptureResult;
import com.personalassetmanagement.app.collector.parser.CashAdapters;
import com.personalassetmanagement.app.collector.parser.FundCardParser;
import com.personalassetmanagement.app.collector.parser.NodeSnapshot;
import com.personalassetmanagement.app.collector.parser.RectBounds;
import com.personalassetmanagement.app.collector.parser.Source;
import com.personalassetmanagement.app.collector.parser.WebViewSettler;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;

public final class PamAccessibilityService extends AccessibilityService {
    private static final int[] BACKOFF_MS = {250, 500, 1000, 1500, 2000};
    private static final CaptureSessionStore STORE = CaptureSessionStore.INSTANCE;
    private static PamAccessibilityService current;

    private final Handler watchdog = new Handler(Looper.getMainLooper());
    private final Handler capture = new Handler(Looper.getMainLooper());
    private LinearLayout pill;
    private Button read;
    private int activityWindow = -1;
    private String activity;

    static boolean connected() { return current != null; }

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        current = this;
        STORE.touch(SystemClock.elapsedRealtime());
        checkIdle();
        CollectorTileService.refresh(this);
    }

    private void checkIdle() {
        if (current != this) return;
        if (STORE.idle(SystemClock.elapsedRealtime())) {
            disableSelfAndNotify();
        } else {
            watchdog.postDelayed(this::checkIdle, 1000);
        }
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        if (current != this || !STORE.active()) return;
        Source source = Source.fromPackage(event.getPackageName());
        if (source == null) return;
        if (STORE.idle(SystemClock.elapsedRealtime())) {
            disableSelfAndNotify();
            return;
        }
        // Only explicit interactions on allowlisted packages extend the session.
        if (event.getEventType() == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) {
            activityWindow = event.getWindowId();
            activity = source == Source.MORGAN_000857 && event.getClassName() != null
                ? event.getClassName().toString() : null;
        } else {
            STORE.touch(SystemClock.elapsedRealtime());
        }
    }

    static boolean start(Set<String> codes) {
        if (current == null) return false;
        clearDraft();
        STORE.start(codes, SystemClock.elapsedRealtime());
        try {
            current.showPill();
            return true;
        } catch (RuntimeException unavailable) {
            disableSelfAndNotify();
            return false;
        }
    }

    static void clearDraft() {
        if (current != null) current.hidePill();
        STORE.clear();
    }

    public static void disableSelfAndNotify() {
        PamAccessibilityService service = current;
        if (service != null) {
            service.disconnect();
            service.disableSelf();
            CollectorTileService.refresh(service);
        }
    }

    private void disconnect() {
        watchdog.removeCallbacksAndMessages(null);
        hidePill();
        if (current == this) {
            current = null;
            STORE.clear();
        }
    }

    @Override
    public boolean onUnbind(Intent intent) {
        disconnect();
        CollectorTileService.refresh(this);
        return super.onUnbind(intent);
    }

    @Override
    public void onDestroy() {
        disconnect();
        super.onDestroy();
    }

    @Override
    public void onInterrupt() {
        capture.removeCallbacksAndMessages(null);
        if (read != null) resetButton();
    }

    private void showPill() {
        LinearLayout bar = new LinearLayout(this);
        GradientDrawable background = new GradientDrawable();
        background.setColor(0xF0222B42);
        background.setCornerRadius(48 * getResources().getDisplayMetrics().density);
        bar.setBackground(background);
        read = button(R.string.pam_capture);
        read.setOnClickListener(v -> {
            if (STORE.idle(SystemClock.elapsedRealtime())) {
                disableSelfAndNotify();
                return;
            }
            STORE.touch(SystemClock.elapsedRealtime());
            read.setEnabled(false);
            read.setText(R.string.pam_reading);
            new Attempt().run();
        });
        bar.addView(read);
        Button off = button(R.string.pam_disable);
        off.setOnClickListener(v -> disableSelfAndNotify());
        bar.addView(off);

        WindowManager.LayoutParams params = new WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT);
        params.gravity = Gravity.END | Gravity.CENTER_VERTICAL;
        getSystemService(WindowManager.class).addView(bar, params);
        pill = bar;
    }

    private Button button(int label) {
        Button button = new Button(this);
        button.setText(label);
        button.setTextSize(14);
        button.setTextColor(Color.WHITE);
        button.setBackgroundColor(Color.TRANSPARENT);
        return button;
    }

    private void hidePill() {
        capture.removeCallbacksAndMessages(null);
        activityWindow = -1;
        activity = null;
        if (pill != null) {
            try {
                getSystemService(WindowManager.class).removeViewImmediate(pill);
            } catch (IllegalArgumentException alreadyRemoved) {
                // The system may have already detached the overlay during unbind.
            }
        }
        pill = null;
        read = null;
    }

    private void resetButton() {
        read.setText(R.string.pam_capture);
        read.setEnabled(true);
    }

    private void finishCapture(CaptureResult result) {
        STORE.accept(result);
        boolean success = result.balance() != null || !result.funds().isEmpty();
        read.setText(success ? R.string.pam_success : R.string.pam_failed);
        capture.postDelayed(this::resetButton, 1000);
    }

    private final class Attempt implements Runnable {
        private final WebViewSettler settler = new WebViewSettler();
        private Source source;
        private int window;
        private int retry;
        private int remaining;

        @Override
        public void run() {
            if (current != PamAccessibilityService.this || !STORE.active()) return;
            if (STORE.idle(SystemClock.elapsedRealtime())) {
                disableSelfAndNotify();
                return;
            }
            AccessibilityNodeInfo root = null;
            try {
                root = getRootInActiveWindow();
                Source visible = root == null ? null : Source.fromPackage(root.getPackageName());
                if (visible == null || (source != null && (source != visible || window != root.getWindowId()))) {
                    finishCapture(CaptureResult.failure(CaptureResult.Flag.WRONG_WINDOW));
                    return;
                }
                if (retry > 0 && !root.refresh()) {
                    finishCapture(CaptureResult.failure(CaptureResult.Flag.WRONG_WINDOW));
                    return;
                }
                source = visible;
                window = root.getWindowId();
                remaining = 1500;
                NodeSnapshot tree = snapshot(root, 0);
                if (!settler.settled(tree)) {
                    if (retry < BACKOFF_MS.length) capture.postDelayed(this, BACKOFF_MS[retry++]);
                    else finishCapture(CaptureResult.failure(CaptureResult.Flag.UNSTABLE_PAGE));
                    return;
                }
                float density = getResources().getDisplayMetrics().density;
                String screen = window == activityWindow ? activity : null;
                finishCapture(switch (source) {
                    case ALIPAY, ABC, CCB, MORGAN_000857 -> CashAdapters.parse(source, screen, tree, density);
                    default -> FundCardParser.parse(source, tree, density, STORE.targets());
                });
            } catch (RuntimeException unavailable) {
                finishCapture(CaptureResult.failure(CaptureResult.Flag.READ_FAILED));
            } finally {
                recycle(root);
            }
        }

        private NodeSnapshot snapshot(AccessibilityNodeInfo node, int depth) {
            if (--remaining < 0 || depth > 64) throw new IllegalStateException("Page too large");
            if (node.isPassword() || (Build.VERSION.SDK_INT >= 34 && node.isAccessibilityDataSensitive())
                    || Source.fromPackage(node.getPackageName()) != source || !node.isVisibleToUser()) return null;
            Rect rect = new Rect();
            node.getBoundsInScreen(rect);
            List<NodeSnapshot> children = new ArrayList<>();
            for (int i = 0; i < node.getChildCount(); i++) {
                AccessibilityNodeInfo child = node.getChild(i);
                if (child == null) continue;
                try {
                    NodeSnapshot value = snapshot(child, depth + 1);
                    if (value != null) children.add(value);
                } finally {
                    recycle(child);
                }
            }
            CharSequence text = node.getText();
            if ((text == null || text.length() == 0) && node.getChildCount() == 0) text = node.getContentDescription();
            if (text != null && text.length() > 1024) throw new IllegalStateException("Field too large");
            return new NodeSnapshot(text == null ? "" : text.toString(), String.valueOf(node.getClassName()),
                new RectBounds(rect.left, rect.top, rect.right, rect.bottom), children);
        }
    }

    @SuppressWarnings("deprecation")
    private static void recycle(AccessibilityNodeInfo node) {
        if (node != null && Build.VERSION.SDK_INT < 33) node.recycle();
    }
}
