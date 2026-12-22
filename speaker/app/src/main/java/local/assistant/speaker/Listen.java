package local.assistant.speaker;

import android.app.Activity;
import android.app.KeyguardManager;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.ResultReceiver;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.WindowManager;
import android.widget.TextView;
import android.widget.Toast;

public class Listen extends Activity {
    private int dp(int value) { return Math.round(value*getResources().getDisplayMetrics().density); }

    private void showIndicator(int phase) {
        TextView label=new TextView(this);
        label.setText(phase==1?"Listening…":phase==2?"Thinking…":"Generating…");
        label.setTextSize(16);
        label.setTextColor(0xfff3faf8);
        label.setGravity(Gravity.CENTER);
        label.setCompoundDrawablesWithIntrinsicBounds(R.drawable.ic_audio,0,0,0);
        label.getCompoundDrawables()[0].mutate().setTint(0xff83ebce);
        label.setCompoundDrawablePadding(dp(10));
        label.setPadding(dp(18),dp(12),dp(20),dp(12));
        GradientDrawable background=new GradientDrawable();
        background.setColor(0xfa14221f);
        background.setCornerRadius(dp(36));
        background.setStroke(dp(1),0xff36534b);
        label.setBackground(background);
        setContentView(label);
        getWindow().setGravity(Gravity.TOP|Gravity.CENTER_HORIZONTAL);
        WindowManager.LayoutParams params=getWindow().getAttributes();
        params.width=params.height=WindowManager.LayoutParams.WRAP_CONTENT;
        params.y=dp(40);
        getWindow().setAttributes(params);
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (getSystemService(KeyguardManager.class).isDeviceLocked()) {
            Toast.makeText(this,"Unlock to speak",Toast.LENGTH_SHORT).show();
        } else if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED
                || getSharedPreferences("private",0).getString("key","").isEmpty()) {
            Toast.makeText(this,"Enable Wake Speaker first",Toast.LENGTH_SHORT).show();
        } else {
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE |
                WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE);
            ResultReceiver indicator=new ResultReceiver(new Handler(Looper.getMainLooper())) {
                @Override protected void onReceiveResult(int code, Bundle data) {
                    if (isFinishing() || isDestroyed()) return;
                    if (code>0) showIndicator(code);
                    else finish();
                }
            };
            startForegroundService(new Intent(this,Speaker.class).setAction("listen").putExtra("indicator",indicator));
            return;
        }
        finish();
    }
}
