package com.personalassetmanagement.app.collector;

import android.app.PendingIntent;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.provider.Settings;
import android.service.quicksettings.Tile;
import android.service.quicksettings.TileService;

public final class CollectorTileService extends TileService {
    static void refresh(Context context) {
        requestListeningState(context, new ComponentName(context, CollectorTileService.class));
    }

    @Override
    public void onStartListening() {
        super.onStartListening();
        update();
    }

    private void update() {
        Tile tile = getQsTile();
        if (tile != null) {
            tile.setState(PamAccessibilityService.connected() ? Tile.STATE_ACTIVE : Tile.STATE_INACTIVE);
            tile.updateTile();
        }
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onClick() {
        super.onClick();
        if (PamAccessibilityService.connected()) {
            PamAccessibilityService.disableSelfAndNotify();
            update();
            return;
        }
        Intent settings = new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        if (Build.VERSION.SDK_INT >= 34) {
            PendingIntent pending = PendingIntent.getActivity(this, 0, settings, PendingIntent.FLAG_IMMUTABLE);
            startActivityAndCollapse(pending);
        } else {
            startActivityAndCollapse(settings);
        }
    }
}
