package local.loopadb.boot;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

public final class BootReceiver extends BroadcastReceiver {
    static boolean enabled(Context context) {
        return context.getSharedPreferences("boot", Context.MODE_PRIVATE).getBoolean("restore", false);
    }

    static void request(Context context, boolean start) {
        context.startForegroundService(new Intent(start ? "local.loopadb.START" : "local.loopadb.CANCEL")
                .setClass(context, local.loopadb.GuardService.class));
    }

    @Override public void onReceive(Context context, Intent intent) {
        if (Intent.ACTION_MY_PACKAGE_REPLACED.equals(intent.getAction())) {
            context.startForegroundService(new Intent(context, local.loopadb.GuardService.class)
                    .setAction(Intent.ACTION_MY_PACKAGE_REPLACED));
        } else if (Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction()) && enabled(context)) {
            request(context, true);
        }
    }
}
