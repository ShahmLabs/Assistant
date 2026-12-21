package local.assistant.speaker;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.InputType;
import android.view.View;
import android.widget.*;

public class Main extends Activity {
    private LinearLayout layout;
    private EditText key;
    private TextView status,diagnostic;
    private Button toggle;
    private int dp(int n) { return Math.round(n * getResources().getDisplayMetrics().density); }

    private void add(View v, int gap) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.topMargin = dp(gap);
        layout.addView(v,params);
    }
    private TextView label(String value, int size, int color, int gap) {
        TextView v = new TextView(this);
        v.setText(value);
        v.setTextColor(color);
        v.setTextSize(size);
        v.setLineSpacing(dp(3),1);
        add(v,gap);
        return v;
    }
    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(0xff101214);
        layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setPadding(dp(26),dp(64),dp(26),dp(48));
        scroll.addView(layout);
        setContentView(scroll);
        label("Wake Speaker",30,0xffffffff,0).setTypeface(Typeface.DEFAULT_BOLD);
        label("Hear OpenClaw wake replies while using other apps. Keep Tailscale connected.",16,0xffbdc2c8,12);
        status = label("",15,0xff8be3c4,24);
        key = new EditText(this);
        key.setSingleLine();
        key.setHint("Playback key from PC");
        key.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        key.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        key.setText(getSharedPreferences("private",0).getString("key",""));
        add(key,20);
        toggle = new Button(this);
        toggle.setAllCaps(false);
        toggle.setTextColor(0xff101214);
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(0xffa3edd3);
        shape.setCornerRadius(dp(22));
        toggle.setBackground(shape);
        add(toggle,20);
        toggle.setOnClickListener(v -> {
            if (Speaker.running) stopService(new Intent(this,Speaker.class));
            else begin();
        });
        label("Interruption sensitivity",16,0xffffffff,26);
        RadioGroup levels=new RadioGroup(this);
        levels.setOrientation(LinearLayout.HORIZONTAL);
        Speaker.sensitivity=getSharedPreferences("private",0).getInt("sensitivity",1);
        String[] names={"Low","Normal","High"};
        for (int i=0;i<names.length;i++) {
            RadioButton choice=new RadioButton(this);
            choice.setText(names[i]);
            choice.setId(i+1);
            levels.addView(choice,new RadioGroup.LayoutParams(0,dp(48),1f));
        }
        levels.check(Speaker.sensitivity+1);
        levels.setOnCheckedChangeListener((g,id)->{
            Speaker.sensitivity=id-1;
            getSharedPreferences("private",0).edit().putInt("sensitivity",id-1).apply();
        });
        add(levels,6);
        diagnostic=label("",14,0xff8be3c4,8);
        label("During playback, say “stop” or tap Silence in the notification. During replies, short voice clips go to your PC over Tailscale to check for stop commands. Audio is not saved.",14,0xffaab1ba,24);
    }
    private void begin() {
        String code = key.getText().toString().trim().replace(" ","").toLowerCase(java.util.Locale.ROOT);
        if (!code.matches("[a-f0-9]{20}")) { key.setError("Enter all 20 characters"); return; }
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED) {
            requestPermissions(android.os.Build.VERSION.SDK_INT>=33
                    ? new String[]{Manifest.permission.RECORD_AUDIO, Manifest.permission.POST_NOTIFICATIONS}
                    : new String[]{Manifest.permission.RECORD_AUDIO},1);
            return;
        }
        getSharedPreferences("private",0).edit().putString("key",code).apply();
        startForegroundService(new Intent(this,Speaker.class));
    }
    @Override public void onRequestPermissionsResult(int id,String[] names,int[] grants) {
        super.onRequestPermissionsResult(id,names,grants);
        if (grants.length>0 && grants[0]==PackageManager.PERMISSION_GRANTED) begin();
        else key.setError("Allow microphone access to interrupt replies");
    }
    private final Runnable refresh = new Runnable() {
        public void run() {
            status.setText(Speaker.status);
            diagnostic.setText(Speaker.lastMic);
            key.setEnabled(!Speaker.running);
            toggle.setText(Speaker.running?"Disable speaker":"Enable speaker");
            status.postDelayed(this,700);
        }
    };
    @Override protected void onResume() { super.onResume(); refresh.run(); }
    @Override protected void onPause() { status.removeCallbacks(refresh); super.onPause(); }
}
