package local.loopadb;

import local.assistant.speaker.LinkStatus;

import local.assistant.speaker.R;
import local.assistant.speaker.BuildConfig;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.os.IBinder;
import android.os.SystemClock;
import android.util.Log;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;

import io.github.muntashirakon.adb.AdbConnection;

public final class GuardService extends Service {
    static final String WATCH = "local.loopadb.WATCH";
    static final String STOP = "local.loopadb.STOP";
    static volatile boolean running;
    static volatile boolean watching;
    private static final String ALERT = "shutdown";
    private NotificationManager notifications;
    private volatile boolean stop, cancelRetry;

    @Override public IBinder onBind(Intent intent) { return null; }

    @Override public void onCreate() {
        notifications = getSystemService(NotificationManager.class);
        notifications.createNotificationChannel(new NotificationChannel(
                ALERT, "ADB shutdowns", NotificationManager.IMPORTANCE_HIGH));
    }

    private Notification notification(String channel, String title, String text) {
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        return new Notification.Builder(this, channel).setSmallIcon(R.drawable.ic_guard)
                .setContentTitle(title).setContentText(text).setContentIntent(open)
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setAutoCancel(true).build();
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent == null ? WATCH : intent.getAction();
        if (running) {
            if (STOP.equals(action)) stop = true;
            if ("local.loopadb.CANCEL".equals(action)) cancelRetry = true;
            return START_STICKY;
        }
        LinkStatus.start(this, "Checking ADB");
        if ("local.loopadb.CANCEL".equals(action) || STOP.equals(action)) {
            stopSelf();
            return START_NOT_STICKY;
        }
        running = true;
        new Thread(() -> {
            try {
                if ("local.loopadb.START".equals(action) && !restore()) return;
                if (!LocalAdb.listening()) return;
                if (Intent.ACTION_MY_PACKAGE_REPLACED.equals(action) && !LocalAdb.authorized(this, false)) {
                    notifications.notify(2, notification(ALERT, "ADB is on without monitoring",
                            "Open Loop ADB to check authorization or turn ADB off."));
                    return;
                }
                guard();
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            } finally {
                watching = false;
                running = false;
                stopSelf();
            }
        }, "Loop ADB guard").start();
        return START_STICKY;
    }

    @Override public void onDestroy() {
        LinkStatus.stop(this);
        super.onDestroy();
    }

    private boolean restore() {
        long deadline = SystemClock.elapsedRealtime() + 15 * 60_000L;
        while (!stop && !cancelRetry && SystemClock.elapsedRealtime() < deadline) {
            if (LocalAdb.listening()) return true;
            try {
                LocalAdb.setEnabled(this, true, true);
                return true;
            } catch (Exception e) {
                if (LocalAdb.listening()) return true;
                for (int i = 0; i < 30 && !stop && !cancelRetry; i++) SystemClock.sleep(1000);
            }
        }
        if (!stop && !cancelRetry) {
            notifications.notify(2, notification(ALERT, "ADB stayed off",
                    "Could not restore ADB on trusted Wi-Fi. Connect over USB and run LoopADB.cmd."));
        }
        return LocalAdb.listening();
    }

    private void guard() {
        String reason;
        try (AdbConnection connection = LocalAdb.create(this, 5555)) {
            if (!connection.connect(4, java.util.concurrent.TimeUnit.SECONDS, true)) {
                throw new IOException("No authorization");
            }
            reason = watch(connection);
        } catch (Exception e) {
            Log.w("LoopADB", "Monitoring ended", e);
            reason = "Lost access to the phone’s ADB connection list.";
        }
        watching = false;
        try {
            LocalAdb.setEnabled(this, false, true);
        } catch (Exception e) {
            Log.w("LoopADB", "Failed to close TCP", e);
        }
        boolean open = LocalAdb.listening();
        if (!stop || open) {
            if (open) reason += " Port 5555 is still open. Use USB to stop it or reboot now.";
            notifications.notify(2, notification(ALERT, open ? "ADB shutdown failed" : "ADB over TCP is off", reason));
        }
    }

    // Filter on the phone. Only the peer addresses for adbd's TCP listener enter the app.
    private String watch(AdbConnection connection) throws Exception {
        String command = "shell:while true; do ss -tn 2>/dev/null | awk "
                + "'$1==\"ESTAB\" && $4 ~ /:5555$/ {print $5} END {print \".\"}' || exit; sleep 1; done";
        try (var stream = connection.open(command);
             var lines = new BufferedReader(new InputStreamReader(
                     stream.openInputStream(), StandardCharsets.UTF_8))) {
            boolean local = false;
            String line;
            while (!stop && (line = lines.readLine()) != null) {
                if (line.equals(".")) {
                    if (!local) return "Android stopped reporting ADB connections.";
                    local = false;
                    if (!watching) {
                        watching = true;
                        LinkStatus.update(this, "ADB guarded", false);
                    }
                    continue;
                }
                int colon = line.lastIndexOf(':');
                if (colon < 1) return "Could not verify an ADB connection.";
                String peer = line.substring(0, colon);
                if (peer.startsWith("[::ffff:") && peer.endsWith("]")) {
                    peer = peer.substring(8, peer.length() - 1);
                }
                if (peer.equals("127.0.0.1")) local = true;
                else if (!peer.equals(BuildConfig.TRUSTED_PC)) {
                    return "Unexpected connection from " + peer + " on port 5555.";
                }
            }
            return stop ? "Stopped in Loop ADB." : "The ADB monitor disconnected.";
        }
    }
}
