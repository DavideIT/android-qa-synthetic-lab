package org.example.avdlab.fixture;

import android.app.Activity;
import android.os.Bundle;
import android.opengl.GLES20;
import android.opengl.GLSurfaceView;
import org.json.JSONObject;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicBoolean;
import javax.microedition.khronos.egl.EGLConfig;
import javax.microedition.khronos.opengles.GL10;

/** Synthetic, no permissions, no network, no real game data. One GL ES pixel/dirty-state probe. */
public final class MainActivity extends Activity {
    private GLSurfaceView view;
    private String nonce;
    private final AtomicBoolean finished = new AtomicBoolean(false);
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        nonce=getIntent().getStringExtra("nonce");
        if(nonce==null || !nonce.matches("[a-f0-9]{32}") || !getPackageName().matches("org\\.example\\.avdlab\\.case[1-5]")) { fail("bad_input"); return; }
        if(new File(getFilesDir(),"marker.txt").exists() || new File(getFilesDir(),"result.json").exists() || getSharedPreferences("probe",MODE_PRIVATE).contains("counter")) { fail("dirty_before_start"); return; }
        view=new GLSurfaceView(this);view.setEGLContextClientVersion(2);view.setRenderer(new Renderer());view.setRenderMode(GLSurfaceView.RENDERMODE_WHEN_DIRTY);setContentView(view);
    }
    private int shader(int type,String code) {
        int s=GLES20.glCreateShader(type);GLES20.glShaderSource(s,code);GLES20.glCompileShader(s);int[] x=new int[1];GLES20.glGetShaderiv(s,GLES20.GL_COMPILE_STATUS,x,0);if(x[0]!=GLES20.GL_TRUE) throw new IllegalStateException("shader_compile");return s;
    }
    private boolean rgba(int x,int y,int r,int g,int b) {
        ByteBuffer q=ByteBuffer.allocateDirect(4).order(ByteOrder.nativeOrder());GLES20.glReadPixels(x,y,1,1,GLES20.GL_RGBA,GLES20.GL_UNSIGNED_BYTE,q);
        return Math.abs((q.get(0)&255)-r)<=2 && Math.abs((q.get(1)&255)-g)<=2 && Math.abs((q.get(2)&255)-b)<=2 && (q.get(3)&255)>=253;
    }
    private void file(String name,String value) throws Exception {
        File f=new File(getFilesDir(),name);if(!f.createNewFile())throw new IllegalStateException("file_exists");try(FileOutputStream s=new FileOutputStream(f)){s.write(value.getBytes(StandardCharsets.UTF_8));s.getFD().sync();}
    }
    private void fail(String error) { if(!finished.compareAndSet(false,true))return; try { JSONObject o=new JSONObject();o.put("ok",false);o.put("error",error);o.put("nonce",nonce==null?"":nonce);o.put("package",getPackageName());file("result.json",o.toString()); } catch(Exception ignored){} }
    private class Renderer implements GLSurfaceView.Renderer {
        int program=0,width=0,height=0;
        final FloatBuffer verts=ByteBuffer.allocateDirect(9*4).order(ByteOrder.nativeOrder()).asFloatBuffer();
        Renderer(){verts.put(new float[]{-0.8f,-0.8f,0f,0.8f,-0.8f,0f,0f,0.8f,0f}).position(0);}
        public void onSurfaceCreated(GL10 gl,EGLConfig config) {
            try {
                int vs=shader(GLES20.GL_VERTEX_SHADER,"attribute vec3 p; void main(){gl_Position=vec4(p,1.0);}");
                int fs=shader(GLES20.GL_FRAGMENT_SHADER,"precision mediump float; void main(){gl_FragColor=vec4(1.0,0.0,0.0,1.0);}");
                program=GLES20.glCreateProgram();GLES20.glAttachShader(program,vs);GLES20.glAttachShader(program,fs);GLES20.glLinkProgram(program);int[] x=new int[1];GLES20.glGetProgramiv(program,GLES20.GL_LINK_STATUS,x,0);if(x[0]!=GLES20.GL_TRUE)throw new IllegalStateException("link");
                GLES20.glDeleteShader(vs);GLES20.glDeleteShader(fs);
            } catch(Exception x){fail("gl_setup");}
        }
        public void onSurfaceChanged(GL10 gl,int w,int h){width=w;height=h;GLES20.glViewport(0,0,w,h);}
        public void onDrawFrame(GL10 gl) {
            if(finished.get())return;
            if(program==0||width<32||height<32){fail("gl_surface");return;}
            try {
                GLES20.glDisable(GLES20.GL_DITHER);GLES20.glDisable(GLES20.GL_DEPTH_TEST);GLES20.glClearColor(0,0,1,1);GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT);GLES20.glUseProgram(program);int a=GLES20.glGetAttribLocation(program,"p");if(a<0)throw new IllegalStateException("attribute");verts.position(0);GLES20.glEnableVertexAttribArray(a);GLES20.glVertexAttribPointer(a,3,GLES20.GL_FLOAT,false,0,verts);GLES20.glDrawArrays(GLES20.GL_TRIANGLES,0,3);GLES20.glDisableVertexAttribArray(a);GLES20.glFinish();
                boolean center=rgba(width/2,height/2,255,0,0), corner=rgba(2,height-3,0,0,255);int err=GLES20.glGetError();if(!center||!corner||err!=GLES20.GL_NO_ERROR){fail("gl_pixel");return;}
                String renderer=GLES20.glGetString(GLES20.GL_RENDERER),vendor=GLES20.glGetString(GLES20.GL_VENDOR),version=GLES20.glGetString(GLES20.GL_VERSION);if(renderer==null||vendor==null||version==null){fail("gl_identity");return;}
                if(!getSharedPreferences("probe",MODE_PRIVATE).edit().putInt("counter",1).commit()){fail("preference_commit");return;}
                file("marker.txt",nonce);JSONObject o=new JSONObject();o.put("ok",true);o.put("nonce",nonce);o.put("package",getPackageName());o.put("first_run_clean",true);o.put("counter",1);o.put("center_red",center);o.put("corner_blue",corner);o.put("gl_error",err);o.put("renderer",renderer);o.put("vendor",vendor);o.put("version",version);file("result.json",o.toString());finished.set(true);
            }catch(Exception x){fail("probe_failure");}
        }
    }
    @Override protected void onPause(){super.onPause();if(view!=null)view.onPause();}
    @Override protected void onResume(){super.onResume();if(view!=null)view.onResume();}
}
