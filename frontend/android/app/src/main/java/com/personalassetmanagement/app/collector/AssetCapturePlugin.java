package com.personalassetmanagement.app.collector;

import android.app.StatusBarManager;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.drawable.Icon;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.personalassetmanagement.app.R;
import com.personalassetmanagement.app.collector.parser.CaptureResult.Balance;
import com.personalassetmanagement.app.collector.parser.CaptureResult.Fund;
import com.personalassetmanagement.app.collector.parser.Source;
import java.util.HashSet;
import java.util.Set;
import org.json.JSONObject;

@CapacitorPlugin(name = "AssetCapture")
public final class AssetCapturePlugin extends Plugin {
    private final Handler main = new Handler(Looper.getMainLooper());
    private final CaptureSessionStore store = CaptureSessionStore.INSTANCE;

    @PluginMethod
    public void getEnvironmentStatus(PluginCall call) {
        main.post(() -> {
            JSArray installed = new JSArray();
            for (Source source : Source.values()) {
                try {
                    getContext().getPackageManager().getPackageInfo(source.packageName, 0);
                    installed.put(source.packageName);
                } catch (PackageManager.NameNotFoundException absent) {
                    // Missing or hidden packages are not available to the collector.
                }
            }
            call.resolve(new JSObject().put("sdkInt", Build.VERSION.SDK_INT)
                .put("installedPackages", installed)
                .put("accessibilityConnected", PamAccessibilityService.connected())
                .put("sessionActive", store.active())
                .put("canRequestAddTile", Build.VERSION.SDK_INT >= 33));
        });
    }

    @PluginMethod
    public void openAccessibilitySettings(PluginCall call) {
        open(call, new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS));
    }

    @PluginMethod
    public void openAppDetailsSettings(PluginCall call) {
        open(call, new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
            Uri.fromParts("package", getContext().getPackageName(), null)));
    }

    private void open(PluginCall call, Intent intent) {
        main.post(() -> {
            try {
                getActivity().startActivity(intent);
                call.resolve();
            } catch (RuntimeException error) {
                call.unavailable("Settings unavailable");
            }
        });
    }

    @PluginMethod
    public void requestAddTile(PluginCall call) {
        if (Build.VERSION.SDK_INT < 33) {
            call.unavailable("Add the tile manually in Quick Settings");
            return;
        }
        main.post(() -> {
            try {
                getActivity().getSystemService(StatusBarManager.class).requestAddTileService(
                    new ComponentName(getContext(), CollectorTileService.class),
                    getContext().getString(R.string.pam_collector),
                    Icon.createWithResource(getContext(), R.drawable.ic_pam_collector),
                    getContext().getMainExecutor(),
                    result -> call.resolve(new JSObject().put("result", result)));
            } catch (RuntimeException error) {
                call.unavailable("Quick Settings unavailable");
            }
        });
    }

    @PluginMethod
    public void disableAccessibilityService(PluginCall call) {
        main.post(() -> {
            boolean connected = PamAccessibilityService.connected();
            PamAccessibilityService.disableSelfAndNotify();
            call.resolve(new JSObject().put("disableRequested", connected));
        });
    }

    /** Empty targetCodes enables cash/MMF only. Always preserve leading zeros. */
    @PluginMethod
    public void startCaptureSession(PluginCall call) {
        JSArray codes = call.getArray("targetCodes");
        if (codes == null && call.getData().has("targetCodes")) {
            call.reject("Expected targetCodes array");
            return;
        }
        Set<String> targets = new HashSet<>();
        for (int i = 0; codes != null && i < codes.length(); i++) {
            Object value = codes.opt(i);
            if (!(value instanceof String code) || !code.matches("[0-9]{6}")) {
                call.reject("Expected six-digit fund codes");
                return;
            }
            targets.add(code);
        }
        main.post(() -> {
            if (PamAccessibilityService.start(targets)) call.resolve();
            else call.unavailable("Accessibility collector unavailable");
        });
    }

    /** Decimal strings for all fen fields prevent precision loss across the JS boundary. */
    @PluginMethod
    public void getCaptureDraft(PluginCall call) {
        main.post(() -> {
            if (store.active() && store.idle(SystemClock.elapsedRealtime())) {
                PamAccessibilityService.disableSelfAndNotify();
            }
            JSArray cash = new JSArray();
            JSArray mmf = new JSArray();
            JSArray funds = new JSArray();
            JSArray flags = new JSArray();
            for (Balance balance : store.balances()) {
                JSArray parts = new JSArray();
                balance.breakdown().forEach((label, fen) ->
                    parts.put(new JSObject().put("label", label).put("amountFen", fen.toString())));
                JSObject item = new JSObject().put("source", balance.source().name())
                    .put("currency", "CNY").put("amountFen", Long.toString(balance.amountFen()))
                    .put("breakdown", parts).put("inTransit", balance.inTransit());
                if (balance.source() == Source.MORGAN_000857) mmf.put(item.put("code", "000857"));
                else cash.put(item);
            }
            for (Fund fund : store.previews()) {
                funds.put(new JSObject().put("source", fund.source().name()).put("code", fund.code())
                    .put("currency", "CNY").put("marketValueFen", Long.toString(fund.marketValueFen()))
                    .put("holdingProfitFen", fund.holdingProfitFen() == null ? JSONObject.NULL : fund.holdingProfitFen().toString())
                    .put("cumulativeOnly", fund.cumulativeOnly()).put("inTransit", fund.inTransit())
                    .put("navDate", fund.navDate() == null ? JSONObject.NULL : fund.navDate())
                    .put("unitNav", fund.unitNav() == null ? JSONObject.NULL : fund.unitNav()));
            }
            store.flags().forEach(flag -> flags.put(flag.name()));
            call.resolve(new JSObject().put("active", store.active()).put("cashItems", cash)
                .put("mmfItems", mmf).put("fundPreviews", funds).put("flags", flags));
        });
    }

    @PluginMethod
    public void clearCaptureDraft(PluginCall call) {
        main.post(() -> {
            PamAccessibilityService.clearDraft();
            call.resolve();
        });
    }

    @Override
    protected void handleOnDestroy() {
        main.post(PamAccessibilityService::clearDraft);
        super.handleOnDestroy();
    }
}
