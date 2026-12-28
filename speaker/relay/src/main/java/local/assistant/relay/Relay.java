package local.assistant.relay;

import android.app.*;
import android.bluetooth.*;
import android.content.Intent;
import android.os.IBinder;
import android.util.Log;
import org.json.JSONObject;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.time.Instant;

public class Relay extends Service {
    static final String MAC = "02:00:00:00:00:01";
    static volatile boolean running;
    static volatile String bluetooth = "Waiting for Flipper", network = "Waiting for Tailscale";
    private volatile boolean stopped;
    private volatile Link active;
    private volatile ServerSocket server;
    private Thread radio, listener;

    @Override public IBinder onBind(Intent intent) { return null; }
    @Override public int onStartCommand(Intent intent, int flags, int startId) { return START_STICKY; }

    @Override public void onCreate() {
        super.onCreate();
        if (!Main.allowed(this)) { stopSelf(); return; }
        getSystemService(NotificationManager.class).createNotificationChannel(
            new NotificationChannel("relay", "Flipper connection", NotificationManager.IMPORTANCE_LOW));
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, Main.class),
            PendingIntent.FLAG_IMMUTABLE);
        startForeground(1, new Notification.Builder(this, "relay")
            .setSmallIcon(android.R.drawable.stat_sys_data_bluetooth)
            .setContentTitle("Flipper Relay").setContentText("Tap to check the connection or stop")
            .setOngoing(true).setContentIntent(open).build());
        bluetooth = "Waiting for Flipper";
        running = true;
        radio = new Thread(this::connect, "Flipper BLE");
        listener = new Thread(this::serve, "Tailnet listener");
        radio.start();
        listener.start();
    }

    private void connect() {
        BluetoothAdapter adapter = getSystemService(BluetoothManager.class).getAdapter();
        int delay = 2;
        while (!stopped) {
            try (Link link = new Link(this)) {
                if (checkSelfPermission(android.Manifest.permission.BLUETOOTH_CONNECT)
                        != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                    stopSelf();
                    return;
                }
                if (!adapter.isEnabled()) throw new IOException("Bluetooth off");
                BluetoothDevice device = adapter.getRemoteDevice(MAC);
                if (device.getBondState() != BluetoothDevice.BOND_BONDED)
                    throw new IOException("Waiting for LabDevice pairing. Tap Stop and Start to retry.");
                bluetooth = "Connecting to LabDevice";
                link.connect(device);
                delay = 2;
                active = link;
                bluetooth = "LabDevice connected";
                Log.i("FlipperRelay", bluetooth);
                link.closed.await();
            } catch (InterruptedException e) {
                return;
            } catch (Exception e) {
                bluetooth = e.getMessage();
                Log.w("FlipperRelay", "BLE: " + bluetooth);
            } finally {
                active = null;
            }
            if ("LabDevice connected".equals(bluetooth)) bluetooth = "Reconnecting to LabDevice";
            try { Thread.sleep(delay * 1000L); } catch (InterruptedException e) { return; }
            delay = Math.min(30, delay * 2);
        }
    }

    private void serve() {
        while (!stopped) {
            try (ServerSocket socket = new ServerSocket()) {
                server = socket;
                socket.setReuseAddress(true);
                socket.bind(new InetSocketAddress(BuildConfig.RELAY_BIND_IP, 47826), 2);
                socket.setSoTimeout(5000);
                network = "Tailscale ready";
                Log.i("FlipperRelay", network);
                while (!stopped) {
                    try (Socket client = socket.accept()) {
                        if (!client.getInetAddress().getHostAddress().equals(BuildConfig.RELAY_PEER_IP)) continue;
                        client.setSoTimeout(3000);
                        try { respond(client); }
                        catch (Exception e) { Log.w("FlipperRelay", "Request: " + e.getMessage()); }
                    } catch (SocketTimeoutException timeout) {
                        if (NetworkInterface.getByInetAddress(socket.getInetAddress()) == null) break;
                    }
                }
            } catch (IOException e) {
                if (!stopped) Log.w("FlipperRelay", "Tailscale: " + e.getMessage());
            }
            network = "Waiting for Tailscale";
            try { Thread.sleep(5000); } catch (InterruptedException e) { return; }
        }
    }

    private void respond(Socket client) throws Exception {
        StringBuilder request = new StringBuilder();
        for (int i = 0; i < 16; i++) {
            int b = client.getInputStream().read();
            if (b == '\n') break;
            if (b < 0) return;
            request.append((char)b);
        }
        String action = request.toString();
        if (!action.equals("health") && !action.equals("diagnose") && !action.equals("inventory")) return;
        Link link = active;
        JSONObject result = new JSONObject();
        if (link == null) result.put("error", bluetooth);
        else {
            try {
                result = link.query(action);
                result.put("observed_utc", Instant.now().toString());
            } catch (Exception e) {
                link.closed.countDown();
                result = new JSONObject().put("error", "Flipper read failed. Reconnecting.");
                Log.w("FlipperRelay", "Read: " + e.getMessage());
            }
        }
        client.getOutputStream().write((result.toString()+"\n").getBytes(StandardCharsets.UTF_8));
    }

    @Override public void onDestroy() {
        stopped = true;
        running = false;
        if (radio != null) radio.interrupt();
        if (listener != null) listener.interrupt();
        try { if (server != null) server.close(); } catch (IOException ignored) {}
        super.onDestroy();
    }
}
