package org.synthetic.inputclock;
import android.app.Activity;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.MotionEvent;
import android.view.InputDevice;
import android.view.Choreographer;
import android.view.View;
import android.view.WindowManager;
import android.graphics.Color;
import android.util.Log;
import java.util.concurrent.CountDownLatch;
public class ProbeActivity extends Activity {
    static final CountDownLatch ready=new CountDownLatch(1);
    static volatile boolean gestureActive=false;
    static volatile long readyElapsedMs=-1,readyFrameGapMs=-1;
    private String receiverMode;
    private int focusEpoch=0;
    private long focusTime=0;
    boolean foregroundReady() {
        View decor=getWindow().getDecorView();
        return hasWindowFocus() && decor.isAttachedToWindow() && decor.isShown() && !isFinishing();
    }
    private void settleFrame(final int epoch,final int count,final long previous) {
        Choreographer.getInstance().postFrameCallback(new Choreographer.FrameCallback() {
            @Override public void doFrame(long frameTime) {
            if(epoch!=focusEpoch || !foregroundReady())return;
            long gap=previous==0?0:(frameTime-previous)/1000000;
            int next=previous==0 || gap>0&&gap<=100?count+1:1;
            if(next>=3) {
                readyElapsedMs=SystemClock.uptimeMillis()-focusTime;
                readyFrameGapMs=gap;
                ready.countDown();
            } else settleFrame(epoch,next,frameTime);
            }
        });
    }
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        receiverMode=getIntent().getStringExtra("receiver_mode");
        if(!"unbuffered".equals(receiverMode) && !"buffered".equals(receiverMode))throw new IllegalArgumentException("receiver mode");
        getWindow().setFlags(1024,1024);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        View v=new View(this);
        v.setBackgroundColor(Color.rgb(20,35,65));
        v.setSystemUiVisibility(5894);
        setContentView(v);
    }
    @Override public void onWindowFocusChanged(boolean focus) {
        super.onWindowFocusChanged(focus);
        focusEpoch++;
        if(!focus) { if(gestureActive)Log.i("SyntheticInputClock","FOCUS_LOST"); return; }
        if(!foregroundReady())return;
        if("unbuffered".equals(receiverMode))
            getWindow().getDecorView().requestUnbufferedDispatch(InputDevice.SOURCE_CLASS_POINTER);
        focusTime=SystemClock.uptimeMillis();
        settleFrame(focusEpoch,0,0);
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
