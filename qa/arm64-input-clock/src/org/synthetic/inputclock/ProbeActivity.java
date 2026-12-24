package org.synthetic.inputclock;
import android.app.Activity;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.graphics.Color;
import android.util.Log;
import java.util.concurrent.CountDownLatch;
public class ProbeActivity extends Activity {
    static final CountDownLatch ready=new CountDownLatch(1);
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().setFlags(1024,1024);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        View v=new View(this);
        v.setBackgroundColor(Color.rgb(20,35,65));
        v.setSystemUiVisibility(5894);
        setContentView(v);
    }
    @Override public void onWindowFocusChanged(boolean focus) {
        super.onWindowFocusChanged(focus); if(focus) ready.countDown();
    }
    @Override public boolean dispatchTouchEvent(MotionEvent e) {
        for(int i=0;i<e.getHistorySize();i++) record(MotionEvent.ACTION_MOVE,e.getHistoricalEventTime(i),e.getHistoricalX(i),e.getHistoricalY(i),e.getDownTime());
        record(e.getActionMasked(),e.getEventTime(),e.getX(),e.getY(),e.getDownTime());
        return true;
    }
    private void record(int action,long event,float x,float y,long down) {
        Log.i("SyntheticInputClock","EVENT "+action+" "+event+" "+SystemClock.uptimeMillis()+" "+Math.round(x)+" "+Math.round(y)+" "+down);
    }
}
