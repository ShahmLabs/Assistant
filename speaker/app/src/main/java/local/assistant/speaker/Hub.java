package local.assistant.speaker;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Typeface;
import android.os.Bundle;
import android.view.Gravity;
import android.widget.*;

public final class Hub extends Activity {
    private LinearLayout list;
    private TextView state;
    private final Runnable refresh = new Runnable() {
        @Override public void run() {
            String summary = LinkStatus.summary();
            state.setText(summary.isEmpty() ? "No background services active" : summary);
            state.postDelayed(this, 2000);
        }
    };

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        ScrollView scroll = new ScrollView(this);
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        list.setPadding(dp(20), dp(28), dp(20), dp(28));
        scroll.addView(list);
        setContentView(scroll);
        label("Home Link", 28, 0xffffffff).setTypeface(Typeface.DEFAULT_BOLD);
        state = label("", 15, 0xff83e7c4);
        group("Everyday");
        row("Monitor Remote", local.monitorremote.MainActivity.class);
        row("Wake Speaker", Main.class);
        group("Connections");
        row("Galaxy Reconnect", local.assistant.recovery.Main.class);
        row("Flipper Relay", local.assistant.relay.Main.class);
        row("Loop ADB", local.loopadb.MainActivity.class);
        row("Restore ADB at startup", local.loopadb.boot.BootActivity.class);
    }

    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }

    private TextView label(String text, int size, int color) {
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setPadding(dp(8), 0, dp(8), dp(6));
        list.addView(view);
        return view;
    }

    private void group(String title) {
        TextView heading = label(title, 14, 0xffb7c7c5);
        heading.setPadding(dp(8), dp(24), dp(8), dp(4));
    }

    private void row(String title, Class<?> screen) {
        Button button = new Button(this, null, android.R.attr.borderlessButtonStyle);
        button.setText(title);
        button.setTextSize(18);
        button.setAllCaps(false);
        button.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        button.setMinHeight(dp(56));
        button.setOnClickListener(v -> startActivity(new Intent(this, screen)));
        list.addView(button, LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
    }

    @Override protected void onResume() { super.onResume(); refresh.run(); }
    @Override protected void onPause() { state.removeCallbacks(refresh); super.onPause(); }
}
