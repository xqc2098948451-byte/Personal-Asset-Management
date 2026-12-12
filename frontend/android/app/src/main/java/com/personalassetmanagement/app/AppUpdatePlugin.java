package com.personalassetmanagement.app;

import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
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
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import javax.net.ssl.HttpsURLConnection;

@CapacitorPlugin(name = "AppUpdate")
public class AppUpdatePlugin extends Plugin {
    private static final String APK_PATH = "/downloads/pam-android-latest.apk";
    private static final String APK_TYPE = "application/vnd.android.package-archive";
    private static final String CACHE_PREFIX = "pam-update-";
    private static final long MAX_APK_BYTES = 128L * 1024 * 1024;
    private static final long DOWNLOAD_TIMEOUT_MS = TimeUnit.MINUTES.toMillis(5);
    private final AtomicBoolean updating = new AtomicBoolean();

    @PluginMethod
    public void downloadAndInstall(PluginCall call) {
        String source = call.getString("url", "");
        String sha256 = call.getString("sha256", "");
        long targetVersion = call.getInt("versionCode", 0);
        final URL url;
        try {
            URI uri = URI.create(source);
            if (targetVersion <= 0 || !"https".equals(uri.getScheme()) || uri.getHost() == null || uri.getRawUserInfo() != null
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
            new Thread(() -> download(call, url, sha256, targetVersion), "pam-app-update").start();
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

    private void download(PluginCall call, URL url, String sha256, long targetVersion) {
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
            if (!matchesInstalledApp(apk, targetVersion)) {
                failDownload(call, apk, "The APK does not match this app.", "INVALID_APK");
                return;
            }

            File verifiedApk = apk;
            getBridge().executeOnMainThread(() -> launchInstaller(call, verifiedApk));
        } catch (IOException | NoSuchAlgorithmException | RuntimeException error) {
            failDownload(call, apk, "Unable to download the update.", "DOWNLOAD_FAILED");
        }
    }

    @SuppressWarnings("deprecation")
    private boolean matchesInstalledApp(File apk, long targetVersion) throws NoSuchAlgorithmException {
        PackageManager manager = getContext().getPackageManager();
        String name = getContext().getPackageName();
        boolean modern = Build.VERSION.SDK_INT >= Build.VERSION_CODES.P;
        int flags = modern ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
        try {
            PackageInfo installed = manager.getPackageInfo(name, flags);
            PackageInfo archive = manager.getPackageArchiveInfo(apk.getPath(), flags);
            if (archive == null || !name.equals(archive.packageName)) return false;
            long current = modern ? installed.getLongVersionCode() : installed.versionCode;
            long candidate = modern ? archive.getLongVersionCode() : archive.versionCode;
            if (candidate != targetVersion || candidate <= current) return false;
            Set<String> trusted = signerDigests(installed);
            return !trusted.isEmpty() && trusted.equals(signerDigests(archive));
        } catch (PackageManager.NameNotFoundException | RuntimeException error) {
            return false;
        }
    }

    @SuppressWarnings("deprecation")
    private static Set<String> signerDigests(PackageInfo info) throws NoSuchAlgorithmException {
        Set<String> digests = new HashSet<>();
        Signature[] signers;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            if (info.signingInfo == null) return digests;
            signers = info.signingInfo.getApkContentsSigners();
        } else {
            signers = info.signatures;
        }
        if (signers == null) return digests;
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        for (Signature signer : signers) {
            digests.add(java.util.Base64.getEncoder().encodeToString(digest.digest(signer.toByteArray())));
        }
        return digests;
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
        long deadline = SystemClock.elapsedRealtime() + DOWNLOAD_TIMEOUT_MS;
        ScheduledExecutorService timer = Executors.newSingleThreadScheduledExecutor();
        try {
            timer.schedule(connection::disconnect, DOWNLOAD_TIMEOUT_MS, TimeUnit.MILLISECONDS);
            if (connection.getResponseCode() != HttpURLConnection.HTTP_OK) {
                throw new IOException("Unexpected APK download response.");
            }
            long total = connection.getContentLengthLong();
            if (total > MAX_APK_BYTES || total == 0 || SystemClock.elapsedRealtime() >= deadline) {
                throw new IOException("Invalid APK size or download timeout.");
            }
            long downloaded = 0;
            long nextProgress = 0;
            try (InputStream input = connection.getInputStream(); FileOutputStream output = new FileOutputStream(apk)) {
                byte[] buffer = new byte[64 * 1024];
                int count;
                while ((count = input.read(buffer)) != -1) {
                    if (count > MAX_APK_BYTES - downloaded || SystemClock.elapsedRealtime() >= deadline) {
                        throw new IOException("APK download exceeded size or time limit.");
                    }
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
            if (downloaded == 0 || (total >= 0 && downloaded != total) || SystemClock.elapsedRealtime() >= deadline) {
                throw new IOException("Incomplete or timed out APK download.");
            }
            reportProgress(downloaded, total);
        } finally {
            timer.shutdownNow();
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
