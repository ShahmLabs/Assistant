package local.monitorremote;

import local.assistant.speaker.R;

import android.app.*;
import android.app.job.*;
import android.content.*;
import org.json.*;

public final class MonitorJob extends JobService {
    private static final int JOB=9444;
    private JobParameters active;

    static void schedule(Context context) {
        JobScheduler jobs=context.getSystemService(JobScheduler.class);
        if(jobs.getPendingJob(JOB)==null) {
            jobs.schedule(new JobInfo.Builder(JOB,new ComponentName(context,MonitorJob.class))
                .setPersisted(true).setPeriodic(15*60*1000L).build());
        }
    }

    @Override public boolean onStartJob(JobParameters params) {
        active=params;
        new Thread(()->{
            Remote.Status status=Remote.check(this);
            new android.os.Handler(getMainLooper()).post(()->{
                if(active!=params) return;
                active=null;
                observe(this,status);
                jobFinished(params,false);
            });
        },"Monitor check").start();
        return true;
    }

    @Override public boolean onStopJob(JobParameters params) {
        active=null;
        return false;
    }

    // Both callers post to the main thread. A delayed poll must not undo a newer result.
    private static Remote.Status latest;
    static Remote.Status observe(Context c, Remote.Status status) {
        if(latest!=null && status.started-latest.started<=0) return latest;
        latest=status;
        SharedPreferences prefs=c.getSharedPreferences("monitor",MODE_PRIVATE);
        boolean online=status.connected();
        if(prefs.contains("online") && prefs.getBoolean("online",false)!=online)
            local.assistant.speaker.LinkStatus.monitor(c, online?"PC reconnected":status.message);
        SharedPreferences.Editor edit=prefs.edit().putBoolean("online",online);
        if(online && status.changes!=null) {
            long last=prefs.getLong("last",0);
            String power=prefs.getString("power","unknown");
            StringBuilder transitions=new StringBuilder();
            for(int i=0;i<status.changes.length();i++) {
                JSONObject change=status.changes.optJSONObject(i);
                if(change==null || change.optLong("time")<=last) continue;
                last=change.optLong("time");
                String next=change.optString("power");
                if(!next.equals(power) && prefs.contains("last")) {
                    if(transitions.length()>0) transitions.append(" → ");
                    transitions.append(next);
                }
                power=next;
            }
            if(transitions.length()>0) local.assistant.speaker.LinkStatus.monitor(c, "Display "+transitions);
            edit.putLong("last",last).putString("power",power);
        }
        edit.apply();
        return status;
    }
}
