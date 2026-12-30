package local.loopadb;

import local.assistant.speaker.R;
import local.assistant.speaker.BuildConfig;

import android.app.Activity;
import android.app.NotificationManager;
import android.os.Build;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Bundle;
import android.provider.Settings;
import android.util.Log;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.TextView;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends Activity {
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private TextView status, detail, address;
    private Button toggle, authorize, copy;
    private boolean busy, enabled;
    private final Runnable refreshGuard = new Runnable() {
        @Override public void run() {
            if (!GuardService.running) {
                if (!busy) update(null, false);
                return;
            }
            boolean active = GuardService.watching;
            status.setText(active ? R.string.loop_ready : R.string.loop_working);
            detail.setText(active ? getString(R.string.loop_guarded, BuildConfig.TRUSTED_PC)
                    : getString(R.string.loop_starting));
            toggle.setEnabled(true);
            toggle.setText(active ? R.string.loop_disable : R.string.loop_cancel);
            authorize.setVisibility(View.GONE);
            status.postDelayed(this, 1000);
        }
    };

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        setContentView(R.layout.loop);
        findViewById(R.id.page).setOnApplyWindowInsetsListener((v, insets) -> {
            var area = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            v.setPadding(area.left, area.top, area.right, area.bottom);
            return WindowInsets.CONSUMED;
        });
        status = findViewById(R.id.status);
        detail = findViewById(R.id.detail);
        address = findViewById(R.id.address);
        toggle = findViewById(R.id.toggle);
        authorize = findViewById(R.id.authorize);
        copy = findViewById(R.id.copy);
        findViewById(R.id.settings).setOnClickListener(v ->
                startActivity(new Intent(Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS)));
        copy.setOnClickListener(v -> getSystemService(ClipboardManager.class)
                .setPrimaryClip(ClipData.newPlainText("ADB", address.getText())));
        toggle.setOnClickListener(v -> {
            if (GuardService.running) {
                startService(new Intent(this, GuardService.class).setAction(GuardService.STOP));
                toggle.setEnabled(false);
            } else {
                update(!enabled, false);
            }
        });
        authorize.setOnClickListener(v -> update(null, true));
        if (Build.VERSION.SDK_INT >= 33 && !getSystemService(NotificationManager.class).areNotificationsEnabled()) {
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 1);
        }
    }

    @Override protected void onResume() {
        super.onResume();
        if (!busy) refreshGuard.run();
        ConnectivityManager manager = getSystemService(ConnectivityManager.class);
        Network network = manager.getActiveNetwork();
        NetworkCapabilities caps = manager.getNetworkCapabilities(network);
        LinkProperties links = manager.getLinkProperties(network);
        if (caps != null && caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN) && links != null) {
            for (LinkAddress link : links.getLinkAddresses()) {
                byte[] ip = link.getAddress().getAddress();
                if (ip.length == 4 && ip[0] == 100 && (ip[1] & 192) == 64) {
                    address.setText(getString(R.string.loop_connect, link.getAddress().getHostAddress()));
                    copy.setVisibility(View.VISIBLE);
                    return;
                }
            }
        }
        address.setText(R.string.loop_no_vpn);
        copy.setVisibility(View.GONE);
    }

    private void update(Boolean target, boolean prompt) {
        busy = true;
        toggle.setEnabled(false);
        toggle.setText(target == null ? R.string.loop_working : R.string.loop_switching);
        authorize.setVisibility(View.GONE);
        worker.execute(() -> {
            try {
                if (target != null) LocalAdb.setEnabled(this, target, false);
                boolean active = LocalAdb.listening();
                boolean approved = active && LocalAdb.authorized(this, prompt);
                runOnUiThread(() -> render(active, approved, target));
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            } catch (Exception e) {
                Log.w("LoopADB", "ADB restart", e);
                boolean active = LocalAdb.listening();
                runOnUiThread(() -> render(active, false, target));
            }
        });
    }

    private void render(boolean active, boolean approved, Boolean target) {
        busy = false;
        enabled = active;
        if (active && approved) {
            startForegroundService(new Intent(this, GuardService.class).setAction(GuardService.WATCH));
            status.removeCallbacks(refreshGuard);
            status.postDelayed(refreshGuard, 500);
        }
        status.setText(active ? R.string.loop_ready : R.string.loop_inactive);
        detail.setText(active ? R.string.loop_active_help : R.string.loop_inactive_help);
        if (active && !approved) detail.setText(R.string.loop_auth_help);
        if (target != null && active != target) {
            detail.setText(active ? R.string.loop_failed_stop : R.string.loop_failed_start);
        }
        toggle.setText(active ? R.string.loop_disable : R.string.loop_enable);
        toggle.setEnabled(true);
        authorize.setVisibility(active && !approved ? View.VISIBLE : View.GONE);
    }

    @Override protected void onPause() {
        status.removeCallbacks(refreshGuard);
        super.onPause();
    }

    @Override protected void onDestroy() {
        status.removeCallbacks(refreshGuard);
        worker.shutdownNow();
        super.onDestroy();
    }
}
