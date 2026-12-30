package local.monitorremote;

import local.assistant.speaker.BuildConfig;
import local.assistant.speaker.R;

import android.app.Activity;
import android.os.*;
import android.view.View;
import android.widget.*;
import java.util.concurrent.*;

public class MainActivity extends Activity {
    private final Handler main=new Handler(Looper.getMainLooper());
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private final Runnable poll=()->refresh(null);
    private Button on,off,refresh;
    private TextView status,power;
    private boolean visible,busy;
    private Boolean queued;
    private int failures;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        setContentView(R.layout.monitor);
        on=findViewById(R.id.on);
        off=findViewById(R.id.off);
        status=findViewById(R.id.status);
        power=findViewById(R.id.power);
        refresh=findViewById(R.id.refresh);
        status.setText(R.string.monitor_connecting);
        on.setOnClickListener(v->refresh(true));
        off.setOnClickListener(v->refresh(false));
        refresh.setOnClickListener(v->refresh(null));
        findViewById(R.id.connection).setOnClickListener(v->configure());
        if (!paired()) configure();
        else MonitorJob.schedule(this);
        if(Build.VERSION.SDK_INT>=33 && !getPreferences(MODE_PRIVATE).getBoolean("asked",false)) {
            getPreferences(MODE_PRIVATE).edit().putBoolean("asked",true).apply();
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},1);
        }
    }

    @Override protected void onResume() {
        super.onResume();
        visible=true;
        refresh(null);
    }

    @Override protected void onPause() {
        visible=false;
        queued=null;
        main.removeCallbacks(poll);
        super.onPause();
    }

    @Override protected void onDestroy() {
        io.shutdown();
        super.onDestroy();
    }

    private boolean paired() {
        android.content.SharedPreferences prefs=getSharedPreferences("connection",MODE_PRIVATE);
        return BuildConfig.ASSISTANT_HOST.equalsIgnoreCase(prefs.getString("host","")) && prefs.contains("key");
    }

    private void configure() {
        android.content.SharedPreferences prefs=getSharedPreferences("connection",MODE_PRIVATE);
        LinearLayout fields=new LinearLayout(this);
        fields.setOrientation(LinearLayout.VERTICAL);
        int pad=(int)(24*getResources().getDisplayMetrics().density);
        fields.setPadding(pad,0,pad,0);
        EditText key=new EditText(this);
        key.setHint("64-character remote key");
        key.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
        fields.addView(key);
        android.app.AlertDialog dialog=new android.app.AlertDialog.Builder(this)
            .setTitle("Connect display").setMessage(BuildConfig.ASSISTANT_HOST).setView(fields)
            .setNegativeButton("Cancel",null).setPositiveButton("Save",null).show();
        dialog.getButton(android.app.AlertDialog.BUTTON_POSITIVE).setOnClickListener(v->{
            String secret=key.getText().toString().trim();
            if(!secret.matches("[A-Za-z0-9_+/=-]{64}")){
                key.setError("Enter the server's 64-character key"); return;
            }
            prefs.edit().putString("host",BuildConfig.ASSISTANT_HOST).putString("key",secret).apply();
            dialog.dismiss();
            MonitorJob.schedule(this);
            refresh(null);
        });
    }

    private void controls(boolean enabled) {
        on.setEnabled(enabled);
        off.setEnabled(enabled);
        refresh.setEnabled(enabled);
    }

    private void refresh(Boolean command) {
        if(!visible) return;
        if(!paired()) {
            controls(false);
            power.setText("Not connected");
            status.setText("Open Connection to pair the display");
            return;
        }
        if(busy) {
            if(command!=null && on.isEnabled()) {
                queued=command;
                controls(false);
            }
            return;
        }
        busy=true;
        main.removeCallbacks(poll);
        if(command!=null) {
            controls(false);
            status.setText(command?"Turning on…":"Turning off…");
        }
        io.execute(()->{
            int code=command==null?0:Remote.command(this,command);
            Remote.Status result=Remote.check(this);
            main.post(()->{
                busy=false;
                if(isDestroyed()) return;
                Remote.Status s=MonitorJob.observe(this,result);
                controls(true);
                Boolean next=queued;
                queued=null;
                if(next!=null && visible && s.connected()) {
                    refresh(next);
                    return;
                }
                on.setEnabled(s.connected());
                off.setEnabled(s.connected());
                failures=s.connected()?0:Math.min(failures+1,4);
                int delay=failures==0?4:Math.min(30,2<<failures);
                power.setText(!s.connected()?"Offline":"on".equals(s.power)?"Display on":
                    "off".equals(s.power)?"Display off":"dim".equals(s.power)?"Display dimmed":"Power unknown");
                status.setText(s.describe(command,code,delay));
                if(visible) main.postDelayed(poll,delay*1000L);
            });
        });
    }
}
