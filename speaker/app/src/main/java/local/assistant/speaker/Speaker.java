package local.assistant.speaker;

import android.app.*;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.WindowManager;
import android.widget.TextView;
import android.provider.Settings;
import android.graphics.PixelFormat;
import android.content.Intent;
import android.media.*;
import android.media.audiofx.AcousticEchoCanceler;
import android.media.audiofx.NoiseSuppressor;
import android.os.*;
import java.io.*;
import java.net.*;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;

public class Speaker extends Service {
    static final String BASE = "https://" + BuildConfig.ASSISTANT_HOST + ":9446/plugins/awac-voice/";
    static volatile String status = "Disabled";
    static volatile boolean running;
    static volatile String lastMic = "";
    static volatile String lastRequest = "";
    static volatile int sensitivity = 1;
    private volatile boolean closed;
    private volatile HttpURLConnection request;
    private volatile AudioTrack player;
    private final AtomicBoolean silent = new AtomicBoolean();
    private final AtomicBoolean checking = new AtomicBoolean();
    private Thread worker;
    private WirelessPort wireless;
    private final Semaphore reconnect = new Semaphore(0);
    private NotificationManager manager;
    private volatile Object progress;

    private int dp(int value) { return Math.round(value*getResources().getDisplayMetrics().density); }

    private TextView pill;
    private boolean pillDismissed;
    private void showIndicator(int phase) {
        WindowManager wm=getSystemService(WindowManager.class);
        if (phase==1) pillDismissed=false;
        if (phase==0 || pillDismissed || closed || !Settings.canDrawOverlays(this)) {
            if (pill!=null) {
                wm.removeView(pill);
                pill=null;
            }
            return;
        }
        String text=phase==1?"Listening…":phase==2?"Thinking…":
            phase==3?"Generating…":phase==4?"Working…":lastRequest.replaceFirst("^Side button · ","");
        if (pill!=null) {
            pill.setText(text);
            return;
        }
        TextView label=new TextView(this);
        label.setText(text);
        label.setTextSize(15);
        label.setTypeface(android.graphics.Typeface.create("sans-serif-medium",android.graphics.Typeface.NORMAL));
        label.setTextColor(0xfff3faf8);
        label.setGravity(Gravity.CENTER);
        label.setCompoundDrawablesWithIntrinsicBounds(R.drawable.ic_audio,0,0,0);
        label.getCompoundDrawables()[0].mutate().setTint(0xff83ebce);
        label.setCompoundDrawablePadding(dp(10));
        label.setPadding(dp(18),dp(12),dp(20),dp(12));
        GradientDrawable background=new GradientDrawable();
        background.setColor(0xff171a1b);
        background.setCornerRadius(dp(36));
        background.setStroke(dp(1),0xff383e40);
        label.setBackground(background);
        label.setElevation(dp(6));
        label.setOnClickListener(v -> {
            pillDismissed=true;
            showIndicator(0);
        });
        WindowManager.LayoutParams params=new WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT);
        params.gravity=Gravity.TOP|Gravity.CENTER_HORIZONTAL;
        params.y=dp(40);
        try {
            wm.addView(label,params);
            pill=label;
        } catch (SecurityException | WindowManager.BadTokenException denied) {
            // The notification remains available if overlay access changes.
        }
    }

    private synchronized void phase(Object indicator,int step) {
        if (indicator==null || progress!=indicator) return;
        new Handler(Looper.getMainLooper()).post(()->showIndicator(step));
        if (step==0) progress=null;
    }

    private PendingIntent action(String name) {
        return PendingIntent.getService(this,0,new Intent(this,Speaker.class).setAction(name),PendingIntent.FLAG_IMMUTABLE);
    }
    private Notification notification(boolean playing) {
        Notification.Builder b = new Notification.Builder(this,"speaker")
            .setSmallIcon(R.drawable.ic_audio)
            .setContentTitle("Wake Speaker").setContentText(status).setOnlyAlertOnce(true).setOngoing(true)
            .setContentIntent(PendingIntent.getActivity(this,0,new Intent(this,Main.class),PendingIntent.FLAG_IMMUTABLE));
        if (playing) b.addAction(new Notification.Action.Builder(null,"Silence",action("silence")).build());
        return b.addAction(new Notification.Action.Builder(null,"Disable",action("disable")).build()).build();
    }
    private synchronized void update(String text, boolean playing) {
        if (closed || status.equals(text)) return;
        status=text;
        manager.notify(1,notification(playing));
    }
    @Override public IBinder onBind(Intent intent) { return null; }
    @Override public int onStartCommand(Intent intent,int flags,int id) {
        if ("disable".equals(intent.getAction())) { stopSelf(); return START_NOT_STICKY; }
        if ("silence".equals(intent.getAction())) { silence(); return START_NOT_STICKY; }
        if (worker==null) {
            sensitivity=getSharedPreferences("private",0).getInt("sensitivity",1);
            manager=getSystemService(NotificationManager.class);
            manager.createNotificationChannel(new NotificationChannel("speaker","Wake replies",NotificationManager.IMPORTANCE_LOW));
            status="Connecting…";
            startForeground(1,notification(false));
            running=true;
            worker=new Thread(this::listen,"Wake replies");
            worker.start();
            if (Build.VERSION.SDK_INT>=34) {
                wireless=new WirelessPort(this);
                wireless.refresh();
            }
        }
        boolean enroll="enroll".equals(intent.getAction());
        if (enroll || "listen".equals(intent.getAction())) {
            ResultReceiver started=intent.getParcelableExtra("started");
            if (started!=null) started.send(0,null);
            ResultReceiver result=intent.getParcelableExtra("sample");
            if (enroll && result==null) return START_NOT_STICKY;
            if (capturing.compareAndSet(false,true)) {
                phase(progress,0);
                Object indicator=new Object();
                progress=indicator;
                reconnect.release();
                if (player!=null) silence();
                new Thread(()->capture(indicator,result,intent.getFloatArrayExtra("first")),"Side button").start();
            } else if (result!=null) result.send(0,null);
        }
        return START_NOT_STICKY;
    }

    private final AtomicBoolean capturing = new AtomicBoolean();

    private void hint(String text) {
        new Handler(Looper.getMainLooper()).post(() ->
            android.widget.Toast.makeText(this,text,android.widget.Toast.LENGTH_SHORT).show());
    }

    private void requestStatus(String message) {
        lastRequest="Side button · "+message;
        android.util.Log.i("WakeRequest",lastRequest);
    }
    private void openLauncher(String pkg, Object indicator) {
        if (pkg.length()>160 || !pkg.matches("[A-Za-z]\\w*(?:\\.\\w+)+")) return;
        if (getSystemService(KeyguardManager.class).isDeviceLocked()) {
            hint("Unlock your Galaxy to open the app");
            return;
        }
        Intent launch=new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
                .setPackage(pkg).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
        var matches=getPackageManager().queryIntentActivities(launch,0);
        for (var match:matches) {
            var activity=match.activityInfo;
            if (!pkg.equals(activity.packageName) || !activity.enabled || !activity.exported) continue;
            if (closed || progress!=indicator) return;
            try {
                startActivity(launch.setClassName(pkg,activity.name));
                requestStatus("Launch requested");
                return;
            } catch (SecurityException | android.content.ActivityNotFoundException ignored) { break; }
        }
        hint("Android could not open this app");
    }

    String reportPort(int port) {
        HttpURLConnection c=null;
        try {
            c=(HttpURLConnection)new URL(BASE+"wireless").openConnection();
            c.setConnectTimeout(5000);
            c.setReadTimeout(10000);
            c.setInstanceFollowRedirects(false);
            c.setRequestMethod("POST");
            c.setRequestProperty("Authorization","Bearer "+getSharedPreferences("private",0).getString("key",""));
            if (port!=0) c.setRequestProperty("X-Wireless-Port",Integer.toString(port));
            return c.getResponseCode()==204 ? c.getHeaderField("X-Wireless-Service") : null;
        } catch (IOException ignored) { return null; }
        finally { if (c!=null) c.disconnect(); }
    }

    private void warmListener() {
        HttpURLConnection c=null;
        try {
            c=(HttpURLConnection)new URL(BASE+"button").openConnection();
            c.setConnectTimeout(3000);
            c.setReadTimeout(3000);
            c.setInstanceFollowRedirects(false);
            c.setRequestMethod("POST");
            c.setRequestProperty("Authorization","Bearer "+getSharedPreferences("private",0).getString("key",""));
            c.setRequestProperty("X-Listen-Start","1");
            c.getResponseCode();
        } catch (IOException ignored) {
            // The audio upload can still start the recognizer.
        } finally { if (c!=null) c.disconnect(); }
    }

    private void capture(Object indicator,ResultReceiver result,float[] first) {
        HttpURLConnection c=null;
        boolean accepted=false, uploaded=false;
        Bundle sample=new Bundle();
        requestStatus("Starting microphone");
        try {
            float[] owner=result==null ? VoiceProfile.load(this) : null;
            byte[] clip=recordRequest(indicator,owner);
            if (closed) return;
            if (clip==null) { hint(lastRequest); return; }
            phase(indicator,2);
            if (result!=null) {
                sample.putFloatArray("voice",VoiceProfile.sample(this,clip,first));
                return;
            }
            byte[] audio=owner==null ? clip : VoiceMatch.select(clip,
                (offset,bytes)->VoiceProfile.score(this,owner,clip,offset,bytes));
            if (audio==null) {
                requestStatus("Voice did not match · request discarded");
                hint(lastRequest);
                return;
            }
            if (closed || progress!=indicator) return;
            requestStatus("Uploading "+audio.length/48+" ms of speech");
            update("Transcribing…",false);
            c=(HttpURLConnection)new URL(BASE+"button").openConnection();
            c.setConnectTimeout(5000);
            c.setReadTimeout(32000);
            c.setInstanceFollowRedirects(false);
            c.setRequestMethod("POST");
            c.setRequestProperty("Authorization","Bearer "+getSharedPreferences("private",0).getString("key",""));
            c.setRequestProperty("Content-Type","application/octet-stream");
            if (Settings.canDrawOverlays(this)) c.setRequestProperty("X-Galaxy-Launch","launcher-v1");
            c.setDoOutput(true);
            c.setFixedLengthStreamingMode(audio.length);
            try (OutputStream out=c.getOutputStream()) { out.write(audio); }
            uploaded=true;
            capturing.set(false);
            int code=c.getResponseCode();
            if (progress!=indicator) return;
            if (code==202) {
                String pkg=c.getHeaderField("X-Galaxy-Launch");
                if (pkg!=null) openLauncher(pkg,indicator);
                accepted=true;
                reconnect.release();
                phase(indicator,3);
                new Handler(Looper.getMainLooper()).postDelayed(()->phase(indicator,0),60000);
            }
            requestStatus(code==202?"Request accepted":code==204?"No words recognized":code==409?"Reconnect OpenClaw":"Voice unavailable ("+code+")");
            if (code!=202) hint(lastRequest);
        } catch (IOException | RuntimeException | LinkageError e) {
            if (progress!=indicator) return;
            requestStatus((c==null?"Microphone unavailable":"Upload failed")+" ("+e.getClass().getSimpleName()+")");
            hint(lastRequest);
        } finally {
            if (c!=null) c.disconnect();
            if (!accepted && result==null && !closed && Settings.canDrawOverlays(this)) {
                phase(indicator,5);
                new Handler(Looper.getMainLooper()).postDelayed(()->phase(indicator,0),3000);
            } else if (!accepted) phase(indicator,0);
            if (!uploaded) capturing.set(false);
            if (result!=null) result.send(1,sample);
            if (player==null && (!accepted || progress==null)) update("Waiting for wake replies",false);
        }
    }

    private byte[] recordRequest(Object indicator,float[] owner) throws IOException {
        if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)!=android.content.pm.PackageManager.PERMISSION_GRANTED) {
            requestStatus("Microphone permission required");
            return null;
        }
        int channel=AudioFormat.CHANNEL_IN_MONO, format=AudioFormat.ENCODING_PCM_16BIT;
        int size=AudioRecord.getMinBufferSize(24000,channel,format);
        AudioRecord mic=new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION,24000,channel,format,Math.max(size,9600));
        NoiseSuppressor suppressor=null;
        try {
            if (NoiseSuppressor.isAvailable()) {
                try {
                    suppressor=NoiseSuppressor.create(mic.getAudioSessionId());
                    if (suppressor!=null) suppressor.setEnabled(true);
                } catch (RuntimeException ignored) { /* Some input routes reject effects. */ }
            }
            mic.startRecording();
            if (owner!=null) CompletableFuture.runAsync(this::warmListener);
            update("Listening…",false);
            // Signal readiness only after Android has supplied actual microphone frames.
            short[] frame=new short[480];
            byte[] pcm=new byte[1450*960];
            int used=0, checked=0;
            VoiceMatch.Endpoint endpoint=new VoiceMatch.Endpoint();
            CompletableFuture<Float> pending=null;
            RequestDetector detector=new RequestDetector();
            int peak=0;
            boolean muted=false;
            for (int i=0;i<1450 && !closed;i++) {
                int n=mic.read(frame,0,frame.length);
                if (n<=0) throw new IOException();
                if (i%10==0) {
                    AudioRecordingConfiguration config=mic.getActiveRecordingConfiguration();
                    muted=config!=null && config.isClientSilenced();
                }
                if (i==0) phase(indicator,1);
                if (i==8 && muted) hint("Microphone busy");
                double level=detector.speechLevel(frame,n);
                for (int j=0;j<n;j++) {
                    pcm[used++]=(byte)frame[j];
                    pcm[used++]=(byte)(frame[j]>>8);
                }
                peak=Math.max(peak,(int)level);
                if (detector.update(level)) break;
                if (owner==null) continue;
                if (pending!=null && pending.isDone()) {
                    int end=endpoint.update(checked,pending.join());
                    if (end>0) {
                        used=Math.min(used,end);
                        break;
                    }
                    pending=null;
                }
                // Never block microphone reads or queue stale windows. Only the
                // completed prefix is shared with the inference thread.
                if (pending==null && used>=VoiceMatch.Endpoint.WINDOW && used-checked>=VoiceMatch.Endpoint.STEP) {
                    checked=used;
                    int offset=used-VoiceMatch.Endpoint.WINDOW;
                    pending=CompletableFuture.supplyAsync(()->{
                        try { return VoiceProfile.score(this,owner,pcm,offset,VoiceMatch.Endpoint.WINDOW); }
                        catch (IOException e) { throw new UncheckedIOException(e); }
                    });
                }
            }
            byte[] clip=detector.clip(java.util.Arrays.copyOf(pcm,used));
            if (clip==null) requestStatus(muted?"Android muted the microphone":peak==0?"No microphone signal":"No speech detected · peak "+peak);
            else requestStatus("Captured "+used/48+" ms · peak "+peak);
            return clip;
        } finally {
            if (suppressor!=null) suppressor.release();
            mic.release();
        }
    }
    private void listen() {
        String key=getSharedPreferences("private",0).getString("key","");
        int retrySeconds=5;
        while (!closed) {
            reconnect.drainPermits();
            boolean retry=false;
            try {
                HttpURLConnection c=(HttpURLConnection)new URL(BASE+"reply").openConnection();
                request=c;
                c.setConnectTimeout(9000);
                c.setReadTimeout(60000);
                c.setInstanceFollowRedirects(false);
                c.setRequestMethod("POST");
                c.setRequestProperty("Authorization","Bearer "+key);
                c.connect();
                update("Waiting for wake replies",false);
                int code=c.getResponseCode();
                if (code==403) {
                    update("Playback key rejected",false);
                    stopSelf();
                    return;
                }
                if (code!=204 && code!=200) throw new IOException();
                retrySeconds=5;
                if (code==204) continue;
                try (InputStream in=c.getInputStream()) { if (!closed) play(in,"1".equals(c.getHeaderField("X-Voice-Progress"))); }
            } catch (Exception e) {
                if (!closed && !silent.get()) {
                    update("Reconnecting · check Tailscale",false);
                    retry=true;
                }
            } finally {
                if (request!=null) request.disconnect();
                request=null;
                silent.set(false);
            }
            if (retry && !closed) {
                try {
                    retrySeconds=reconnect.tryAcquire(retrySeconds,TimeUnit.SECONDS)
                        ? 5 : Math.min(60,retrySeconds*2);
                } catch (InterruptedException ignored) { return; }
            }
        }
    }
    private void silence() {
        silent.set(true);
        AudioTrack track=player;
        if (track!=null) {
            try { track.pause(); track.flush(); } catch (IllegalStateException ignored) {}
        }
        HttpURLConnection c=request;
        if (c!=null) new Thread(c::disconnect).start();
    }
    private void play(InputStream in,boolean acknowledgement) throws Exception {
        byte[] data=new byte[4800];
        int n=in.read(data);
        if (n<=0 || closed) return;
        phase(progress,acknowledgement ? 4 : 0);
        AudioManager audio=getSystemService(AudioManager.class);
        AudioAttributes attrs=new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build();
        AudioFocusRequest focus=new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
            .setAudioAttributes(attrs).setOnAudioFocusChangeListener(change->{
                AudioTrack track=player;
                if (track==null) return;
                try {
                    if (change==AudioManager.AUDIOFOCUS_LOSS_TRANSIENT_CAN_DUCK) track.setVolume(0.45f);
                    else if (change==AudioManager.AUDIOFOCUS_GAIN) track.setVolume(1f);
                    else { silence(); return; }
                } catch (IllegalStateException ignored) {} // Playback already ended.
            }).build();
        if (audio.requestAudioFocus(focus)!=AudioManager.AUDIOFOCUS_REQUEST_GRANTED) return;
        PowerManager.WakeLock lock=getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"assistant:reply");
        lock.acquire(180000);
        Thread mic=null;
        try {
            AudioTrack track=new AudioTrack.Builder().setAudioAttributes(attrs)
                .setAudioFormat(new AudioFormat.Builder().setSampleRate(24000).setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                    .setEncoding(AudioFormat.ENCODING_PCM_16BIT).build())
                .setBufferSizeInBytes(Math.max(12000,AudioTrack.getMinBufferSize(24000,4,2))).build();
            player=track;
            lastMic = "Opening microphone…";
            update("Speaking · say stop to interrupt",true);
            mic=new Thread(()->monitor(track),"Local speech detection");
            mic.start();
            track.play();
            long bytes=0;
            while (!silent.get() && !closed && n>0) {
                if ((n&1)!=0) {
                    int extra=in.read();
                    if (extra<0) break;
                    data[n++]=(byte)extra;
                }
                int wrote=track.write(data,0,n);
                if (wrote!=n) break;
                bytes+=wrote;
                n=in.read(data);
            }
            while (!silent.get() && !closed && track.getPlaybackHeadPosition()<bytes/2) Thread.sleep(20);
        } finally {
            AudioTrack track=player;
            synchronized (this) { player=null; }
            if (track!=null) track.release();
            audio.abandonAudioFocusRequest(focus);
            if (lock.isHeld()) lock.release();
            if (mic!=null) mic.join(500);
        }
    }
    private void checkCommand(AudioTrack track, byte[] pcm) {
        if (!checking.compareAndSet(false,true)) return;
        new Thread(()->{
            HttpURLConnection c=null;
            try {
                if (closed || player!=track || silent.get()) return;
                c=(HttpURLConnection)new URL(BASE+"interrupt").openConnection();
                c.setConnectTimeout(2000);
                c.setReadTimeout(4500);
                c.setInstanceFollowRedirects(false);
                c.setRequestMethod("POST");
                c.setDoOutput(true);
                c.setFixedLengthStreamingMode(pcm.length);
                c.setRequestProperty("Content-Type","application/octet-stream");
                c.setRequestProperty("Authorization","Bearer "+getSharedPreferences("private",0).getString("key",""));
                try (OutputStream out=c.getOutputStream()) { out.write(pcm); }
                int result=c.getResponseCode();
                android.util.Log.i("WakeRequest","Stop check "+pcm.length/32+" ms · HTTP "+result);
                synchronized (this) {
                    if (closed || player!=track || silent.get()) return;
                    if (result==200) {
                        lastMic="Stop confirmed by PC";
                        silence();
                    } else if (result!=204) {
                        update("Stop check unavailable · tap Silence",true);
                    }
                }
            } catch (IOException | IllegalStateException failure) {
                if (player==track && !silent.get()) update("Stop check unavailable · tap Silence",true);
            } finally {
                if (c!=null) c.disconnect();
                checking.set(false);
            }
        },"Playback command").start();
    }
    private void monitor(AudioTrack track) {
        if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)!=android.content.pm.PackageManager.PERMISSION_GRANTED) {
            update("Microphone permission required · tap Silence",true);
            return;
        }
        AudioRecord rec=null;
        AcousticEchoCanceler echo=null;
        try {
            int size=AudioRecord.getMinBufferSize(16000,AudioFormat.CHANNEL_IN_MONO,AudioFormat.ENCODING_PCM_16BIT);
            AudioManager audio=getSystemService(AudioManager.class);
            if (audio.getMode()==AudioManager.MODE_IN_CALL || audio.getMode()==AudioManager.MODE_IN_COMMUNICATION) {
                lastMic = "Microphone reserved by a call";
                update("Call in progress · tap Silence",true);
                return;
            }
            rec=new AudioRecord.Builder().setAudioSource(MediaRecorder.AudioSource.VOICE_COMMUNICATION)
                .setPrivacySensitive(true)
                .setAudioFormat(new AudioFormat.Builder().setSampleRate(16000)
                    .setChannelMask(AudioFormat.CHANNEL_IN_MONO).setEncoding(AudioFormat.ENCODING_PCM_16BIT).build())
                .setBufferSizeInBytes(Math.max(size,3200)).build();
            if (AcousticEchoCanceler.isAvailable()) echo=AcousticEchoCanceler.create(rec.getAudioSessionId());
            if (echo!=null) echo.setEnabled(true);
            rec.startRecording();
            short[] samples=new short[320];
            double floor=90;
            int frames=0, window=0, peak=0, maxVoice=0, reads=0;
            boolean muted=false;
            // 360 ms of pre-roll catches initial consonants. Never send over 1.6 s.
            byte[] clip=new byte[51200];
            byte[] pending=null;
            int used=0, quiet=0;
            boolean candidate=false;
            lastMic = "Listening";
            while (!closed && player==track && !silent.get()) {
                int n=rec.read(samples,0,samples.length);
                if (n<=0) {
                    lastMic = "Microphone unavailable";
                    update("Microphone unavailable · tap Silence",true);
                    break;
                }
                // Android may restore this recording after the wake recognizer releases the mic.
                if (reads++ % 8==0) {
                    int mode=audio.getMode();
                    if (mode==AudioManager.MODE_IN_CALL || mode==AudioManager.MODE_IN_COMMUNICATION) {
                        lastMic="Microphone reserved by a call";
                        update("Call in progress · tap Silence",true);
                        break;
                    }
                    AudioRecordingConfiguration config=rec.getActiveRecordingConfiguration();
                    if (config!=null && config.isClientSilenced()) {
                        muted=true;
                        lastMic="Android muted the microphone";
                        update("Microphone busy · tap Silence",true);
                    } else if (muted && config!=null) {
                        muted=false;
                        frames=window=peak=maxVoice=used=quiet=0;
                        candidate=false;
                        pending=null;
                        floor=90;
                        lastMic="Listening";
                        update("Speaking · say stop to interrupt",true);
                    }
                }
                if (muted) continue;
                double sum=0;
                for (int i=0;i<n;i++) sum+=(double)samples[i]*samples[i];
                double rms=Math.sqrt(sum/n);
                peak=Math.max(peak,(int)rms);
                if (++frames<=5) continue;
                // The first playback frames can contain the speaker's own audio.
                // Avoid teaching that transient to the detector as the room floor.
                if (rms<floor) floor+=0.20*(rms-floor);
                else if (!candidate && rms<floor*1.6) floor+=0.04*(rms-floor);
                // The consonants in “stop” can split the vowel into short bursts.
                int level=sensitivity;
                double threshold=level==0 ? Math.max(420,floor*3)
                        : level==1 ? Math.max(85,floor*1.95) : Math.max(55,floor*1.65);
                window=((window<<1) | (rms>threshold ? 1 : 0)) & 0x3fff;
                int voice=Integer.bitCount(window);
                maxVoice=Math.max(maxVoice,voice);
                if (!candidate && used>11520) {
                    System.arraycopy(clip,used-11520,clip,0,11520);
                    used=11520;
                }
                for (int i=0;i<n && used+1<clip.length;i++) {
                    clip[used++]=(byte)samples[i];
                    clip[used++]=(byte)(samples[i]>>8);
                }
                if (voice>=(level==0 ? 9 : level==1 ? 3 : 2)) candidate=true;
                quiet=rms>threshold ? 0 : quiet+1;
                // Preserve a completed word while the previous check is in flight.
                if (pending!=null && !checking.get()) {
                    checkCommand(track,pending);
                    pending=null;
                }
                if (candidate && (quiet>=10 || used==clip.length)) {
                    byte[] word=java.util.Arrays.copyOf(clip,used);
                    if (!checking.get()) checkCommand(track,word);
                    else if (pending==null) pending=word;
                    // Overlap 240 ms so a boundary cannot drop the next onset.
                    int keep=Math.min(used,7680);
                    System.arraycopy(clip,used-keep,clip,0,keep);
                    used=keep;
                    candidate=false;
                    window=quiet=0;
                }
                if (frames%10==0) lastMic=peak==0 ? "No microphone signal"
                    : "Mic peak "+peak+" · longest burst "+(maxVoice*20)+" ms";
            }
        } catch (RuntimeException denied) {
            lastMic = "Microphone access failed";
            update("Tap Silence to interrupt",true);
        } finally {
            android.util.Log.i("WakeRequest","Playback · "+lastMic);
            if (echo!=null) echo.release();
            if (rec!=null) rec.release();
        }
    }
    @Override public synchronized void onDestroy() {
        phase(progress,0);
        closed=true;
        if (wireless!=null) wireless.close();
        showIndicator(0);
        running=false;
        if (!status.equals("Playback key rejected")) status="Disabled";
        silence();
        if (worker!=null) worker.interrupt();
        super.onDestroy();
    }
}
