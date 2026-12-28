package local.assistant.speaker;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import java.net.HttpURLConnection;
import java.net.URL;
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
        addVoiceControls();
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
        Button overlay = new Button(this);
        overlay.setText("Voice pill display permission");
        overlay.setAllCaps(false);
        overlay.setOnClickListener(v -> startActivity(new Intent(
            android.provider.Settings.ACTION_MANAGE_OVERLAY_PERMISSION,Uri.parse("package:"+getPackageName()))));
        add(overlay,16);
        Button update = new Button(this);
        update.setAllCaps(false);
        update.setText("Check for updates on PC");
        update.setOnClickListener(v -> checkUpdate(update));
        label("During playback, say “stop” or tap Silence in the notification. During replies, short voice clips go to your PC over Tailscale to check for stop commands. Audio is not saved.",14,0xffaab1ba,24);
        add(update,16);
    }

    private void addVoiceControls() {
        label("Voice match",16,0xffffffff,24);
        TextView help=label(VoiceProfile.enrolled(this) ?
                "Voice match is on for Side button requests. Anyone can say Stop." :
                "Set up three samples to filter Side button requests before upload. Only the voice profile is saved on this phone.",14,0xffbdc2c8,6);
        Button match=new Button(this);
        match.setAllCaps(false);
        match.setText(VoiceProfile.enrolled(this)?"Delete voice profile":"Set up my voice");
        add(match,8);
        match.setOnClickListener(v -> {
            if (VoiceProfile.enrolled(this)) {
                new android.app.AlertDialog.Builder(this).setTitle("Delete voice profile?")
                        .setMessage("Side button requests will accept any speaker.")
                        .setNegativeButton("Cancel",null).setPositiveButton("Delete",(dialog,which)->{
                            VoiceProfile.remove(this);
                            match.setText("Set up my voice");
                            help.setText("Profile removed. All voices can use the Side button.");
                        }).show();
            } else if (!Speaker.running) {
                help.setText("Enable the speaker first, then start voice setup.");
            } else enroll(match,help,new float[3][],0,false);
        });
    }

    private void enroll(Button button,TextView help,float[][] voices,int step,boolean retry) {
        String[] prompts={"The morning light is coming through my window.",
                "Could you tell me what time it is today?",
                "Open my calendar and check the week ahead."};
        android.app.AlertDialog prompt=new android.app.AlertDialog.Builder(this).setTitle("Voice sample "+(step+1)+" of 3")
            .setMessage((retry?"Try again in a quiet room. ":"")+"Tap Record, then say this at your usual pace.\n\n"+prompts[step])
            .setOnCancelListener(dialog -> help.setText("Voice setup cancelled. No profile saved."))
            .setNegativeButton("Cancel",(dialog,which)->dialog.cancel())
            .setPositiveButton("Record",null).show();
        prompt.getButton(android.app.AlertDialog.BUTTON_POSITIVE).setOnClickListener(view->{
                prompt.setCancelable(false);
                prompt.getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                prompt.getButton(android.app.AlertDialog.BUTTON_NEGATIVE).setVisibility(View.GONE);
                view.setVisibility(View.GONE);
                prompt.setMessage("Listening…\n\n"+prompts[step]);
                button.setEnabled(false);
                android.os.ResultReceiver receiver=new android.os.ResultReceiver(new android.os.Handler(getMainLooper())) {
                    @Override protected void onReceiveResult(int code,Bundle result) {
                        if (isFinishing() || isDestroyed()) return;
                        prompt.dismiss();
                        button.setEnabled(true);
                        voices[step]=result==null?null:result.getFloatArray("voice");
                        if (voices[step]==null) enroll(button,help,voices,step,true);
                        else if (step<2) enroll(button,help,voices,step+1,false);
                        else try {
                            VoiceProfile.save(Main.this,voices);
                            button.setText("Delete voice profile");
                            help.setText("Voice match is on for Side button requests. Anyone can say Stop.");
                        } catch (java.io.IOException error) {
                            help.setText("Could not save your voice profile. Please try again.");
                        }
                    }
                };
                startForegroundService(new Intent(this,Speaker.class).setAction("enroll")
                        .putExtra("sample",receiver).putExtra("first",voices[0]));
            });
    }

    private void checkUpdate(Button button) {
        button.setEnabled(false);
        button.setText("Checking PC…");
        new Thread(() -> {
            HttpURLConnection connection = null;
            String url = Speaker.BASE + "app.apk";
            try {
                long installed = getPackageManager().getPackageInfo(getPackageName(),0).getLongVersionCode();
                connection = (HttpURLConnection)new URL(url).openConnection();
                connection.setRequestMethod("HEAD");
                connection.setInstanceFollowRedirects(false);
                connection.setConnectTimeout(5000);
                connection.setReadTimeout(5000);
                connection.setUseCaches(false);
                if (connection.getResponseCode()!=200) throw new java.io.IOException();
                long latest = Long.parseLong(connection.getHeaderField("X-Version-Code"));
                runOnUiThread(() -> {
                    if (isFinishing() || isDestroyed()) return;
                    button.setEnabled(true);
                    button.setText("Check for updates on PC");
                    if (latest <= installed) {
                        Toast.makeText(this,"Wake Speaker is up to date",Toast.LENGTH_SHORT).show();
                        return;
                    }
                    new android.app.AlertDialog.Builder(this).setTitle("Update Wake Speaker?")
                        .setMessage("Download the APK from your PC. Confirm the update in Android, then enable the speaker again.")
                        .setNegativeButton("Later",null)
                        .setPositiveButton("Download",(d,w) -> {
                            try { startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(url))); }
                            catch (android.content.ActivityNotFoundException e) {
                                Toast.makeText(this,"No browser available",Toast.LENGTH_SHORT).show();
                            }
                        }).show();
                });
            } catch (Exception e) {
                runOnUiThread(() -> {
                    button.setEnabled(true);
                    button.setText("Check updates again");
                    Toast.makeText(this,"Check Tailscale and the PC connection",Toast.LENGTH_LONG).show();
                });
            } finally {
                if (connection!=null) connection.disconnect();
            }
        }).start();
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
            diagnostic.setText((Speaker.lastRequest+"\n"+Speaker.lastMic).trim());
            key.setEnabled(!Speaker.running);
            toggle.setText(Speaker.running?"Disable speaker":"Enable speaker");
            status.postDelayed(this,700);
        }
    };
    @Override protected void onResume() { super.onResume(); refresh.run(); }
    @Override protected void onPause() { status.removeCallbacks(refresh); super.onPause(); }
}
