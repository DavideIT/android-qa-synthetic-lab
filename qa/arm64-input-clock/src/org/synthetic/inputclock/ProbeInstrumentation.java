package org.synthetic.inputclock;
import android.app.Activity;
import android.app.Instrumentation;
import android.app.UiAutomation;
import android.content.Intent;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.util.Log;
import java.util.concurrent.TimeUnit;
public class ProbeInstrumentation extends Instrumentation {
    private int caseId=0;
    @Override public void onCreate(Bundle b){super.onCreate(b);caseId=Integer.parseInt(b.getString("case_id","0"));start();}
    @Override public void onStart(){
        Bundle result=new Bundle();
        try {
            if(caseId<0 || caseId>3)throw new Exception("case range");
            Intent i=new Intent(getTargetContext(),ProbeActivity.class);i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivitySync(i);
            if(!ProbeActivity.ready.await(10,TimeUnit.SECONDS))throw new Exception("focus");
            UiAutomation automation=getUiAutomation();
            long down=SystemClock.uptimeMillis()+100;
            Log.i("SyntheticInputClock","CASE "+caseId);
            Log.i("SyntheticInputClock","START "+down);
            for(int index=0;index<14;index++){
                long due=down+Math.round(index*700.0/13.0);long wait=due-SystemClock.uptimeMillis();
                if(wait>0)SystemClock.sleep(wait);
                long actual=SystemClock.uptimeMillis();
                int action=index==0?MotionEvent.ACTION_DOWN:index==13?MotionEvent.ACTION_UP:MotionEvent.ACTION_MOVE;
                MotionEvent e=MotionEvent.obtain(down,actual,action,200+(caseId%2)*100+index*12,650+(caseId/2)*120-index*20,0);
                e.setSource(InputDevice.SOURCE_TOUCHSCREEN);
                Log.i("SyntheticInputClock","SEND "+index+" "+actual);
                boolean accepted=automation.injectInputEvent(e,false);e.recycle();
                if(!accepted)throw new Exception("injection rejected");
            }
            SystemClock.sleep(350);
            result.putString("result","SYNTHETIC_GESTURE_INJECTED");
            finish(Activity.RESULT_OK,result);
        } catch(Exception e) {result.putString("result","SYNTHETIC_GESTURE_FAILED");finish(Activity.RESULT_CANCELED,result);}
    }
}
