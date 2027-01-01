package local.assistant.speaker;

import android.app.*;
import android.content.*;
import java.util.LinkedHashMap;
import java.util.function.Consumer;

public final class LinkStatus {
    private static final int ID = 1;
    private static final String CHANNEL = "home_link";
    private static final LinkedHashMap<Service,String> active = new LinkedHashMap<>();
    private static boolean playing;
    private static String monitor;
    private static Consumer<String> observer;

    static synchronized void watch(Consumer<String> listener) {
        observer = listener;
        if (observer == null) return;
        observer.accept(summary());
        if (active.isEmpty()) return;

        // Android can dismiss the shared notification while its services remain active.
        Service service = active.keySet().iterator().next();
        NotificationManager manager = service.getSystemService(NotificationManager.class);
        for (var item : manager.getActiveNotifications()) {
            if (item.getId() == ID && item.getTag() == null) return;
        }
        manager.notify(ID, build(service));
    }

    public static synchronized void start(Service service, String text) {
        NotificationManager manager = service.getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(CHANNEL, "Home Link", NotificationManager.IMPORTANCE_LOW));
        active.put(service, text);
        try {
            service.startForeground(ID, build(service));
        } catch (RuntimeException error) {
            active.remove(service);
            throw error;
        }
        if (observer != null) observer.accept(summary());
    }

    public static synchronized void update(Service service, String text, boolean speaking) {
        if (!active.containsKey(service)) return;
        if (service instanceof Speaker) playing = speaking;
        active.put(service, text);
        refresh(service);
    }

    public static synchronized void monitor(Context context, String text) {
        if (text.equals(monitor)) return;
        monitor = text;
        refresh(context);
    }

    public static synchronized void stop(Service service) {
        if (active.remove(service) == null) return;
        if (service instanceof Speaker) playing = false;
        service.stopForeground(active.isEmpty() ? Service.STOP_FOREGROUND_REMOVE : Service.STOP_FOREGROUND_DETACH);
        refresh(service);
    }

    private static void refresh(Context context) {
        if (observer != null) observer.accept(summary());
        if (!active.isEmpty()) context.getSystemService(NotificationManager.class).notify(ID, build(context));
    }

    static synchronized String summary() {
        String services = String.join(" · ", active.values());
        if (monitor == null) return services;
        return services.isEmpty() ? monitor : services + " · " + monitor;
    }

    private static Notification build(Context context) {
        String text = summary();
        Notification.Builder b = new Notification.Builder(context, CHANNEL)
            .setSmallIcon(R.drawable.ic_audio).setContentTitle("Home Link").setContentText(text)
            .setStyle(new Notification.BigTextStyle().bigText(text)).setOnlyAlertOnce(true).setOngoing(true)
            .setContentIntent(PendingIntent.getActivity(context, 0, new Intent(context, Hub.class), PendingIntent.FLAG_IMMUTABLE));
        for (Service service : active.keySet()) {
            if (service instanceof Speaker) {
                if (playing) b.addAction(action(service, "Silence", "silence"));
                b.addAction(action(service, "Stop voice", "disable"));
            }
        }
        return b.build();
    }

    private static Notification.Action action(Service service, String label, String action) {
        Intent intent = new Intent(service, Speaker.class).setAction(action);
        return new Notification.Action.Builder(null, label, PendingIntent.getService(service, 0, intent, PendingIntent.FLAG_IMMUTABLE)).build();
    }
}
