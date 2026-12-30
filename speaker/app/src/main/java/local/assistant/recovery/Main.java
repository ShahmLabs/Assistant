package local.assistant.recovery;

import local.assistant.speaker.R;

import android.app.Activity;
import android.content.*;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.os.Bundle;
import android.widget.*;

public class Main extends Activity {
    private TextView status;
    private Button toggle;

    private TextView label(String text, int size, int color) {
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setLineSpacing(0, 1.18f);
        view.setPadding(0, 0, 0, Math.round(20 * getResources().getDisplayMetrics().density));
        return view;
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        int gap = Math.round(26 * getResources().getDisplayMetrics().density);
        page.setPadding(gap, gap * 2, gap, gap);
        page.addView(label("Galaxy Recovery", 28, 0xffffffff));
        status = label("", 17, 0xff88ecd3);
        page.addView(status);
        page.addView(label("Restores Wireless debugging when Wi-Fi reconnects or debugging turns off while your saved VPN is connected. Android may ask you to trust a new access point. Only approve networks you know.", 16, 0xffdedede));
        page.addView(label("Pause recovery first to keep Wireless debugging off.", 15, 0xffbdbdbd));
        toggle = new Button(this);
        toggle.setAllCaps(false);
        page.addView(toggle);
        toggle.setOnClickListener(v -> {
            if (Recovery.enabled(this)) Recovery.pause(this);
            else {
                String vpn = Recovery.vpnAddress(getSystemService(ConnectivityManager.class));
                if (vpn == null) { status.setText(R.string.recovery_connect); return; }
                if (checkSelfPermission("android.permission.WRITE_SECURE_SETTINGS") != PackageManager.PERMISSION_GRANTED) {
                    status.setText(R.string.recovery_permission);
                    return;
                }
                getSharedPreferences("recovery", MODE_PRIVATE).edit().putString("vpn", vpn).putBoolean("enabled", true).apply();
                startForegroundService(new Intent(this, Recovery.class));
            }
            refresh();
        });
        ScrollView scroll = new ScrollView(this);
        scroll.addView(page);
        setContentView(scroll);
    }

    private void refresh() {
        boolean active = Recovery.enabled(this);
        status.setText(getString(R.string.recovery_status, active ? "Watching" : "Paused", Recovery.debugging(this) ? "on" : "off"));
        toggle.setText(active ? "Pause recovery" : "Enable recovery");
    }

    @Override protected void onResume() { super.onResume(); refresh(); }
}
