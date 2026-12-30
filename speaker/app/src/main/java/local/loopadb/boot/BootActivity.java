package local.loopadb.boot;

import local.assistant.speaker.R;

import android.app.Activity;
import android.os.Bundle;
import android.widget.Switch;

public final class BootActivity extends Activity {
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        setContentView(R.layout.boot);
        Switch toggle = findViewById(R.id.restore);
        toggle.setChecked(BootReceiver.enabled(this));
        toggle.setOnCheckedChangeListener((button, checked) -> {
            getSharedPreferences("boot", MODE_PRIVATE).edit().putBoolean("restore", checked).apply();
            BootReceiver.request(this, checked);
        });
    }
}
