package local.assistant.speaker;

import android.app.Activity;
import android.app.KeyguardManager;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.ResultReceiver;
import android.widget.Toast;

public class Listen extends Activity {
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (getSystemService(KeyguardManager.class).isDeviceLocked()) {
            Toast.makeText(this,"Unlock to speak",Toast.LENGTH_SHORT).show();
        } else if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED
                || getSharedPreferences("private",0).getString("key","").isEmpty()) {
            Toast.makeText(this,"Enable Wake Speaker first",Toast.LENGTH_SHORT).show();
        } else {
            ResultReceiver started=new ResultReceiver(new Handler(Looper.getMainLooper())) {
                @Override protected void onReceiveResult(int code, Bundle data) {
                    finish();
                }
            };
            startForegroundService(new Intent(this,Speaker.class).setAction("listen").putExtra("started",started));
            return;
        }
        finish();
    }
}
