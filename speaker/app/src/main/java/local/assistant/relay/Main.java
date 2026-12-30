package local.assistant.relay;

import local.assistant.speaker.R;

import android.Manifest;
import android.app.Activity;
import android.bluetooth.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.os.*;
import android.view.*;
import android.widget.*;

public class Main extends Activity {
    private final Handler main = new Handler(Looper.getMainLooper());
    private TextView status;
    private Button toggle;
    static boolean allowed(Context c) {
        return c.checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) == PackageManager.PERMISSION_GRANTED;
    }

    public static class Boot extends BroadcastReceiver {
        public void onReceive(Context c, Intent intent) {
            if ((Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())
                    || Intent.ACTION_MY_PACKAGE_REPLACED.equals(intent.getAction())) && allowed(c)
                    && c.getSharedPreferences("relay", 0).getBoolean("enabled", false))
                c.startForegroundService(new Intent(c, Relay.class));
        }
    }

    private void enable(boolean on) {
        Intent service = new Intent(this, Relay.class);
        getSharedPreferences("relay", 0).edit().putBoolean("enabled", on).apply();
        if (on && checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) == PackageManager.PERMISSION_GRANTED) {
            BluetoothAdapter adapter = getSystemService(BluetoothManager.class).getAdapter();
            if (adapter.isEnabled()) {
                BluetoothDevice device = adapter.getRemoteDevice(Relay.MAC);
                if (device.getBondState() == BluetoothDevice.BOND_NONE) device.createBond();
            }
            startForegroundService(service);
        } else stopService(service);
        render();
    }

    @Override public void onRequestPermissionsResult(int code, String[] names, int[] grants) {
        super.onRequestPermissionsResult(code, names, grants);
        if (code == 1 && allowed(this)) enable(true);
    }

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setGravity(Gravity.CENTER_VERTICAL);
        int pad = (int)(28 * getResources().getDisplayMetrics().density);
        panel.setPadding(pad, pad, pad, pad);
        TextView title = new TextView(this);
        title.setTextSize(28);
        title.setText(R.string.relay_app_name);
        panel.addView(title);
        status = new TextView(this);
        status.setTextSize(18);
        status.setPadding(0, pad, 0, pad);
        panel.addView(status);
        TextView detail = new TextView(this);
        detail.setText(R.string.relay_detail);
        detail.setPadding(0, 0, 0, pad);
        panel.addView(detail);
        toggle = new Button(this);
        toggle.setOnClickListener(v -> {
            if (Relay.running) enable(false);
            else if (allowed(this)) enable(true);
            else requestPermissions(new String[]{Manifest.permission.BLUETOOTH_CONNECT}, 1);
        });
        panel.addView(toggle);
        setContentView(panel);
        if (!Relay.running && allowed(this) && getSharedPreferences("relay", 0).getBoolean("enabled", false))
            startForegroundService(new Intent(this, Relay.class));
    }

    private void render() {
        status.setText(Relay.running ? Relay.bluetooth + "\n" + Relay.network : "Stopped");
        toggle.setText(Relay.running ? "Stop relay" : "Start relay");
    }
    private final Runnable refresh = new Runnable() {
        public void run() { render(); main.postDelayed(this, 1000); }
    };
    @Override protected void onResume() { super.onResume(); refresh.run(); }
    @Override protected void onPause() { main.removeCallbacks(refresh); super.onPause(); }
}
