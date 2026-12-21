package local.assistant.talk;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.os.Bundle;
import android.widget.Toast;

public class Talk extends Activity {
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        try {
            startActivity(new Intent(Intent.ACTION_ASSIST).setPackage("ai.openclaw.app")
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP));
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, "OpenClaw voice assistant unavailable", Toast.LENGTH_SHORT).show();
        }
        finish();
    }
}
