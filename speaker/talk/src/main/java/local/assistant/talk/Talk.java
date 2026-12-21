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
            startActivity(new Intent().setClassName("local.assistant.speaker", "local.assistant.speaker.Listen")
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP));
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, "Update Wake Speaker to enable push to talk", Toast.LENGTH_SHORT).show();
        }
        finish();
    }
}
