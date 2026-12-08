package com.personalassetmanagement.app;

import android.content.Intent;
import android.content.pm.PackageInfo;
import android.net.Uri;
import android.os.Build;
import android.os.SystemClock;
import android.provider.Settings;
import androidx.core.content.FileProvider;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.URL;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import javax.net.ssl.HttpsURLConnection;

@CapacitorPlugin(name = "AppUpdate")
public class AppUpdatePlugin extends Plugin {
    private static final String APK_PATH = "/downloads/pam-android-latest.apk";
    private static final String APK_TYPE = "application/vnd.android.package-archive";
    private static final String CACHE_PREFIX = "pam-update-";
    private final AtomicBoolean updating = new AtomicBoolean();

    @PluginMethod
    public void downloadAndInstall(PluginCall call) {
        String source = call.getString("url", "");
        String sha256 = call.getString("sha256", "");
        final URL url;
        try {
            URI uri = URI.create(source);
            if (!"https".equals(uri.getScheme()) || uri.getHost() == null || uri.getRawUserInfo() != null
                || !APK_PATH.equals(uri.getRawPath()) || uri.getRawQuery() != null || uri.getRawFragment() != null
                || !sha256.matches("[0-9a-fA-F]{64}")) {
                throw new IllegalArgumentException();
            }
            url = uri.toURL();
        } catch (IOException | IllegalArgumentException error) {
            call.reject("An HTTPS update URL and valid SHA-256 digest are required.", "INVALID_UPDATE");
            return;
        }

        if (!updating.compareAndSet(false, true)) {
            call.reject("An update is already running.", "UPDATE_IN_PROGRESS");
            return;
        }

        getBridge().executeOnMainThread(() -> {
            if (!canInstall(call)) {
                updating.set(false);
                return;
            }
            new Thread(() -> download(call, url, sha256), "pam-app-update").start();
        });
    }

    private boolean canInstall(PluginCall call) {
        try {
            if (getActivity().isFinishing() || getActivity().isDestroyed()) {
                call.reject("The app is no longer active.", "INSTALL_LAUNCH_FAILED");
                return false;
            }
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O
                || getContext().getPackageManager().canRequestPackageInstalls()) {
                return true;
            }
            Uri packageUri = Uri.fromParts("package", getContext().getPackageName(), null);
            getActivity().startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, packageUri));
            call.reject("Allow this app to install updates, then retry.", "INSTALL_PERMISSION_REQUIRED");
        } catch (RuntimeException error) {
            call.reject("Unable to check installation permission.", "INSTALL_LAUNCH_FAILED");
        }
        return false;
    }

    private void download(PluginCall call, URL url, String sha256) {
        File apk = null;
        try {
            File directory = new File(getContext().getCacheDir(), "updates");
            if (!directory.isDirectory() && !directory.mkdirs()) {
                throw new IOException("Unable to create the update cache.");
            }
            removeExpiredDownloads(directory);
            apk = File.createTempFile(CACHE_PREFIX, ".apk", directory);
            if (!downloadApk(url, apk).equalsIgnoreCase(sha256)) {
                failDownload(call, apk, "The APK SHA-256 digest does not match.", "CHECKSUM_MISMATCH");
                return;
            }
            PackageInfo archive = getContext().getPackageManager().getPackageArchiveInfo(apk.getPath(), 0);
            if (archive == null || !getContext().getPackageName().equals(archive.packageName)) {
                failDownload(call, apk, "The APK does not match this app.", "INVALID_APK");
                return;
            }

            File verifiedApk = apk;
            getBridge().executeOnMainThread(() -> launchInstaller(call, verifiedApk));
        } catch (IOException | NoSuchAlgorithmException | RuntimeException error) {
            failDownload(call, apk, "Unable to download the update.", "DOWNLOAD_FAILED");
        }
    }

    private void failDownload(PluginCall call, File apk, String message, String code) {
        if (apk != null) apk.delete();
        updating.set(false);
        call.reject(message, code);
    }

    private static void removeExpiredDownloads(File directory) {
        File[] downloads = directory.listFiles((dir, name) -> name.startsWith(CACHE_PREFIX) && name.endsWith(".apk"));
        if (downloads == null) return;
        long cutoff = System.currentTimeMillis() - TimeUnit.DAYS.toMillis(1);
        for (File apk : downloads) {
            if (apk.lastModified() < cutoff) apk.delete();
        }
    }

    private String downloadApk(URL url, File apk) throws IOException, NoSuchAlgorithmException {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        HttpsURLConnection connection = (HttpsURLConnection) url.openConnection();
        connection.setInstanceFollowRedirects(false);
        connection.setConnectTimeout(15_000);
        connection.setReadTimeout(30_000);
        connection.setUseCaches(false);
        connection.setRequestProperty("Accept-Encoding", "identity");
        try {
            if (connection.getResponseCode() != HttpURLConnection.HTTP_OK) {
                throw new IOException("Unexpected APK download response.");
            }
            long total = connection.getContentLengthLong();
            long downloaded = 0;
            long nextProgress = 0;
            try (InputStream input = connection.getInputStream(); FileOutputStream output = new FileOutputStream(apk)) {
                byte[] buffer = new byte[64 * 1024];
                int count;
                while ((count = input.read(buffer)) != -1) {
                    output.write(buffer, 0, count);
                    digest.update(buffer, 0, count);
                    downloaded += count;
                    long now = SystemClock.elapsedRealtime();
                    if (now >= nextProgress) {
                        reportProgress(downloaded, total);
                        nextProgress = now + 250;
                    }
                }
            }
            reportProgress(downloaded, total);
        } finally {
            connection.disconnect();
        }

        StringBuilder hex = new StringBuilder(64);
        for (byte value : digest.digest()) {
            hex.append(Character.forDigit((value & 0xff) >>> 4, 16));
            hex.append(Character.forDigit(value & 0xf, 16));
        }
        return hex.toString();
    }

    private void reportProgress(long downloaded, long total) {
        JSObject progress = new JSObject();
        progress.put("downloadedBytes", downloaded);
        if (total > 0) progress.put("totalBytes", total);
        getBridge().executeOnMainThread(() -> notifyListeners("progress", progress));
    }

    private void launchInstaller(PluginCall call, File apk) {
        boolean launched = false;
        try {
            if (!canInstall(call)) return;
            Uri uri = FileProvider.getUriForFile(getContext(), getContext().getPackageName() + ".fileprovider", apk);
            Intent install = new Intent(Intent.ACTION_VIEW)
                .setDataAndType(uri, APK_TYPE)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            getActivity().startActivity(install);
            launched = true;
            call.resolve();
        } catch (RuntimeException error) {
            call.reject("Unable to launch the Android package installer.", "INSTALL_LAUNCH_FAILED");
        } finally {
            if (!launched) apk.delete();
            updating.set(false);
        }
    }
}
