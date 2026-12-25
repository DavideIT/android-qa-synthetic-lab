package org.synthetic.arm32probe;

import android.app.Activity;
import android.os.Bundle;
import android.graphics.Color;
import android.view.Gravity;
import android.widget.TextView;
import android.util.Log;

public final class MainActivity extends Activity {
    private static native int runProbe();
    private static native int vulkanAbsence();
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        TextView text = new TextView(this);
        text.setGravity(Gravity.CENTER);
        text.setTextSize(26);
        text.setTextColor(Color.BLACK);
        text.setBackgroundColor(Color.WHITE);
        setContentView(text);
        try {
            System.loadLibrary("syntheticarmprobe");
            int result = runProbe();
            if (result != 0x47513731) throw new IllegalStateException("unexpected native code");
            int absent=vulkanAbsence();
            if(!((absent>=1&&absent<=3)||(absent>=-5&&absent<=-1)))throw new IllegalStateException("Unknown Vulkan probe code");
            Log.i("SyntheticArm32Probe", "ARM32_VULKAN_PROBE code="+absent);
            text.setText("SYNTHETIC ARM32 JNI OK");
            Log.i("SyntheticArm32Probe", "ARM32_JNI_OK token=47513731");
        } catch (Throwable ex) {
            text.setText("SYNTHETIC ARM32 JNI FAIL");
            Log.e("SyntheticArm32Probe", "ARM32_JNI_FAIL", ex);
        }
    }
}
