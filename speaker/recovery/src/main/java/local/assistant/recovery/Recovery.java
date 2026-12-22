package local.assistant.recovery;

import android.app.*;
import android.content.*;
import android.net.*;
import android.os.*;
import android.provider.Settings;

public class Recovery extends Service {
    static final String WIFI_ADB = "adb_wifi_enabled";
    private static final String PAUSE = "pause";
    private final Handler handler = new Handler(Looper.getMainLooper());
    private ConnectivityManager cm;
    private Network attempted;
    private boolean registered;
    private final Runnable check = this::recover;
    private final android.database.ContentObserver setting = new android.database.ContentObserver(handler) {
        @Override public void onChange(boolean selfChange) { schedule(); }
    };
    private final ConnectivityManager.NetworkCallback events = new ConnectivityManager.NetworkCallback() {
        @Override public void onAvailable(Network network) { schedule(); }
        @Override public void onCapabilitiesChanged(Network network, NetworkCapabilities caps) { schedule(); }
        @Override public void onLinkPropertiesChanged(Network network, LinkProperties links) { schedule(); }
        @Override public void onLost(Network network) {
            if (network.equals(attempted)) attempted = null;
            schedule();
        }
    };

    static boolean enabled(Context context) {
        return context.getSharedPreferences("recovery", MODE_PRIVATE).getBoolean("enabled", false);
    }

    static boolean debugging(Context context) {
        return Settings.Global.getInt(context.getContentResolver(), WIFI_ADB, 0) == 1;
    }

    static void pause(Context context) {
        context.getSharedPreferences("recovery", MODE_PRIVATE).edit().putBoolean("enabled", false).apply();
        context.stopService(new Intent(context, Recovery.class));
    }

    private void schedule() {
        if (!handler.hasCallbacks(check)) handler.postDelayed(check, 4000);
    }

    static String vpnAddress(ConnectivityManager manager) {
        for (Network network : manager.getAllNetworks()) {
            NetworkCapabilities caps = manager.getNetworkCapabilities(network);
            if (caps == null || !caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) continue;
            LinkProperties links = manager.getLinkProperties(network);
            if (links == null) continue;
            for (LinkAddress link : links.getLinkAddresses()) {
                byte[] address = link.getAddress().getAddress();
                if (address.length == 4 && address[0] == 100 && (address[1] & 192) == 64)
                    return link.getAddress().getHostAddress();
            }
        }
        return null;
    }

    private void recover() {
        if (!enabled(this)) return;
        Network wifi = null;
        String address = vpnAddress(cm);
        if (address == null || !address.equals(getSharedPreferences("recovery", MODE_PRIVATE).getString("vpn", ""))) return;
        for (Network network : cm.getAllNetworks()) {
            NetworkCapabilities caps = cm.getNetworkCapabilities(network);
            if (caps == null) continue;
            if (!caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN) && caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
                    && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)) wifi = network;
        }
        if (wifi == null) return;
        // Only a stable on state rearms recovery on the same network.
        if (debugging(this)) {
            attempted = null;
            return;
        }
        if (wifi.equals(attempted)) return;
        attempted = wifi;
        // Android checks its own trusted AP list. Never approve a network or retry a refusal.
        try {
            if (!Settings.Global.putInt(getContentResolver(), WIFI_ADB, 1)) pause(this);
        } catch (SecurityException denied) { pause(this); }
    }

    @Override public int onStartCommand(Intent intent, int flags, int id) {
        if (!enabled(this) || (intent != null && PAUSE.equals(intent.getAction()))) {
            pause(this);
            return START_NOT_STICKY;
        }
        if (registered) return START_STICKY;
        NotificationManager manager = getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel("recovery", "Recovery", NotificationManager.IMPORTANCE_LOW));
        PendingIntent show = PendingIntent.getActivity(this, 0, new Intent(this, Main.class), PendingIntent.FLAG_IMMUTABLE);
        PendingIntent pause = PendingIntent.getService(this, 0, new Intent(this, Recovery.class).setAction(PAUSE), PendingIntent.FLAG_IMMUTABLE);
        startForeground(1, new Notification.Builder(this, "recovery")
                .setSmallIcon(android.R.drawable.stat_notify_sync_noanim)
                .setContentTitle("Galaxy Recovery")
                .setContentText("Watching Wireless debugging on Wi-Fi")
                .setContentIntent(show).setOngoing(true)
                .addAction(new Notification.Action.Builder(null, "Pause", pause).build()).build());
        cm = getSystemService(ConnectivityManager.class);
        cm.registerNetworkCallback(new NetworkRequest.Builder().removeCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
                .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
                .addTransportType(NetworkCapabilities.TRANSPORT_VPN).build(), events, handler);
        getContentResolver().registerContentObserver(Settings.Global.getUriFor(WIFI_ADB), false, setting);
        registered = true;
        schedule();
        return START_STICKY;
    }

    @Override public void onDestroy() {
        if (registered) {
            cm.unregisterNetworkCallback(events);
            getContentResolver().unregisterContentObserver(setting);
        }
        handler.removeCallbacksAndMessages(null);
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }
}
