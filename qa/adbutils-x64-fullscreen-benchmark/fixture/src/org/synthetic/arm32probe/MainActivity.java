package org.synthetic.arm32probe;

import android.app.Activity;
import android.os.Build;
import android.os.Bundle;
import android.graphics.Color;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.widget.TextView;
import android.util.Log;

/** Owned, static synthetic fixture. No clock, animations, external assets or user data. */
public final class MainActivity extends Activity {
    private static native int runProbe();
    private void fullscreen() {
        Window w = getWindow();
        w.addFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN | WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        View decor = w.getDecorView();
        // Fallback for API21-29; flags apply only to this owned application's window.
        decor.setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
        if (Build.VERSION.SDK_INT >= 30) {
            w.setDecorFitsSystemWindows(false);
            WindowInsetsController c = w.getInsetsController();
            if (c != null) {
                c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                c.hide(WindowInsets.Type.systemBars());
            }
        }
    }
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().setWindowAnimations(0);
        fullscreen();
        TextView text = new TextView(this);
        text.setGravity(Gravity.CENTER);
        text.setTextSize(26);
        text.setTextColor(Color.BLACK);
        text.setBackgroundColor(Color.WHITE);
        text.setTextIsSelectable(false);
        setContentView(text);
        try {
            System.loadLibrary("syntheticarmprobe");
            int result = runProbe();
            if (result != 0x47513731) throw new IllegalStateException("unexpected native code");
            text.setText("SYNTHETIC ARM32 JNI OK");
            Log.i("SyntheticArm32Probe", "ARM32_JNI_OK token=47513731");
        } catch (Throwable ex) {
            text.setText("SYNTHETIC ARM32 JNI FAIL");
            Log.e("SyntheticArm32Probe", "ARM32_JNI_FAIL", ex);
        }
    }
    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused) fullscreen();
    }
}
