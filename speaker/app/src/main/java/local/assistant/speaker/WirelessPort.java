package local.assistant.speaker;

import android.net.nsd.NsdManager;
import android.net.nsd.NsdServiceInfo;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import java.net.NetworkInterface;
import java.net.SocketException;
import java.util.concurrent.CompletableFuture;

@android.annotation.TargetApi(34)
final class WirelessPort implements NsdManager.ServiceInfoCallback {
    private final Speaker speaker;
    private final NsdManager manager;
    private final Handler handler=new Handler(Looper.getMainLooper());
    private final Runnable refresh=this::refresh;
    private int port;
    private boolean registered,closed;

    WirelessPort(Speaker speaker) {
        this.speaker=speaker;
        manager=speaker.getSystemService(NsdManager.class);
    }

    void refresh() {
        if (closed) return;
        handler.removeCallbacks(refresh);
        int current=port;
        CompletableFuture.supplyAsync(()->speaker.reportPort(current)).thenAccept(name->handler.post(()->{
            if (closed || current!=port) return;
            if (!registered && name!=null) {
                NsdServiceInfo service=new NsdServiceInfo();
                service.setServiceName(name);
                service.setServiceType("_adb-tls-connect._tcp");
                manager.registerServiceInfoCallback(service,speaker.getMainExecutor(),this);
                registered=true;
            }
            handler.postDelayed(refresh,name==null ? 10000 : 45000);
        }));
    }

    @Override public void onServiceUpdated(NsdServiceInfo info) {
        if (closed) return;
        try {
            for (var address:info.getHostAddresses()) {
                if (NetworkInterface.getByInetAddress(address)==null) continue;
                if (port!=info.getPort()) {
                    port=info.getPort();
                    Log.i("WakeRequest","Local Wireless debugging port resolved");
                    refresh();
                }
                return;
            }
        } catch (SocketException ignored) {}
        onServiceLost();
    }

    @Override public void onServiceLost() { port=0; }
    @Override public void onServiceInfoCallbackRegistrationFailed(int error) { registered=false; }
    @Override public void onServiceInfoCallbackUnregistered() { registered=false; }

    void close() {
        closed=true;
        handler.removeCallbacks(refresh);
        if (registered) manager.unregisterServiceInfoCallback(this);
    }
}
