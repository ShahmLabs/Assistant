package local.monitorremote;

import local.assistant.speaker.BuildConfig;

import android.content.Context;
import org.json.*;
import java.io.*;
import java.net.URL;
import javax.net.ssl.HttpsURLConnection;

final class Remote {
    private static HttpsURLConnection open(Context context, String path, boolean post) throws IOException {
        android.content.SharedPreferences prefs=context.getSharedPreferences("connection",Context.MODE_PRIVATE);
        String host=prefs.getString("host","");
        String key=prefs.getString("key","");
        if (!BuildConfig.ASSISTANT_HOST.equalsIgnoreCase(host) || key.isEmpty()) throw new IOException("Set up connection first");
        URL url=new URL(BuildConfig.PC_URL+"/home-link/display/"+path);
        HttpsURLConnection c=(HttpsURLConnection)url.openConnection();
        c.setInstanceFollowRedirects(false);
        c.setUseCaches(false);
        c.setConnectTimeout(4500);
        c.setReadTimeout(6500);
        c.setRequestProperty("Authorization","Bearer "+key);
        if (post) {
            c.setRequestMethod("POST");
            c.setDoOutput(true);
            c.setFixedLengthStreamingMode(0);
        }
        return c;
    }

    static final class Status {
        final long started;
        final String power, message;
        final int version;
        final JSONArray changes;
        Status(long started, String power, String message, int version, JSONArray changes) {
            this.started=started;
            this.power=power;
            this.message=message;
            this.version=version;
            this.changes=changes;
        }
        boolean connected() { return power!=null; }

        String describe(Boolean command, int code, int delay) {
            if(!connected()) {
                String prefix=command==null?"":code==200?"Command accepted · ":"Command unconfirmed · ";
                return prefix+message+"\nRetrying in "+delay+"s";
            }
            if(command==null || "unknown".equals(power)) return message;
            if(code==401 || code==403) return error(code);
            if((command?"on":"off").equals(power)) return message;
            if(code==503) return "PC connected · check monitor power and DDC/CI";
            return code==200?"PC connected · display state changed":"PC connected · command unconfirmed";
        }
    }

    static Status check(Context context) {
        long started=System.nanoTime();
        HttpsURLConnection c=null;
        try {
            c=open(context,"status",false);
            int code=c.getResponseCode();
            if (code==404) return new Status(started,"unknown","PC connected · host update required",0,null);
            if (code!=200) return new Status(started,null,error(code),0,null);
            try (BufferedReader r=new BufferedReader(new InputStreamReader(c.getInputStream(),"UTF-8"))) {
                String json=r.readLine();
                if(json==null) throw new IOException("Empty response");
                JSONObject data=new JSONObject(json);
                return new Status(started,data.getString("power"),"PC connected",data.getInt("version"),data.getJSONArray("changes"));
            }
        } catch (IOException | JSONException e) {
            return new Status(started,null,"PC unreachable · check Tailscale",0,null);
        } finally { if(c!=null) c.disconnect(); }
    }

    private static String error(int code) {
        if(code==401 || code==403) return "Access denied · check the pairing key";
        if(code==502 || code==503) return "PC host unavailable";
        return "PC returned HTTP "+code;
    }

    static int command(Context context,boolean on) {
        HttpsURLConnection c=null;
        try {
            c=open(context,on?"on":"off",true);
            c.getOutputStream().close();
            return c.getResponseCode();
        } catch(IOException e) {
            return 0;
        } finally { if(c!=null) c.disconnect(); }
    }
}
