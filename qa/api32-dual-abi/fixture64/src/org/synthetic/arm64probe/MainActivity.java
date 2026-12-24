package org.synthetic.arm64probe;

import android.app.Activity;
import android.os.Bundle;
import android.graphics.Color;
import android.view.Gravity;
import android.widget.TextView;
import android.util.Log;

public final class MainActivity extends Activity {
    private static native int runProbe();
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        TextView text = new TextView(this);
        text.setGravity(Gravity.CENTER);
        text.setTextSize(26);
        text.setTextColor(Color.BLACK);
        text.setBackgroundColor(Color.WHITE);
        setContentView(text);
        try {
            System.loadLibrary("syntheticarm64probe");
            int result = runProbe();
            if (result != 0x47513634) throw new IllegalStateException("unexpected native code");
            text.setText("SYNTHETIC ARM64 JNI OK");
            Log.i("SyntheticArm64Probe", "ARM64_JNI_OK token=47513634");
        } catch (Throwable ex) {
            text.setText("SYNTHETIC ARM64 JNI FAIL");
            Log.e("SyntheticArm64Probe", "ARM64_JNI_FAIL", ex);
        }
    }
}
