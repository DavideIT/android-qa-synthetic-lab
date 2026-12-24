package org.synthetic.arm32probe;

import android.app.Activity;
import android.os.Bundle;
import android.opengl.GLES20;
import android.opengl.GLSurfaceView;
import android.util.Log;
import android.view.View;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import javax.microedition.khronos.egl.EGLConfig;
import javax.microedition.khronos.opengles.GL10;

/** Deterministic generic GLES2 scene, no external assets or game content. */
public final class GpuHealthActivity extends Activity {
    @Override public void onCreate(Bundle bundle) {
        super.onCreate(bundle);
        getWindow().getDecorView().setSystemUiVisibility(
            View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN |
            View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN |
            View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
        GLSurfaceView surface = new GLSurfaceView(this);
        surface.setEGLContextClientVersion(2);
        surface.setEGLConfigChooser(8, 8, 8, 8, 16, 0);
        surface.setRenderer(new Scene());
        surface.setRenderMode(GLSurfaceView.RENDERMODE_WHEN_DIRTY);
        setContentView(surface);
    }
    private static final class Scene implements GLSurfaceView.Renderer {
        private int program, position, color, width, height;
        private boolean initialized;
        private static final float[] FAR = {-0.8f,-0.7f,0.5f, 0.8f,-0.7f,0.5f, 0.0f,0.8f,0.5f};
        private static final float[] LEFT = {-0.75f,-0.6f,-0.5f, -0.05f,-0.6f,-0.5f, -0.4f,0.4f,-0.5f};
        private static final float[] RIGHT = {0.05f,-0.6f,-0.5f, 0.75f,-0.6f,-0.5f, 0.4f,0.4f,-0.5f};
        private static int shader(int type, String src) {
            int sh=GLES20.glCreateShader(type);
            GLES20.glShaderSource(sh,src); GLES20.glCompileShader(sh);
            int[] ok={0}; GLES20.glGetShaderiv(sh,GLES20.GL_COMPILE_STATUS,ok,0);
            if(ok[0]!=GLES20.GL_TRUE) throw new IllegalStateException("shader compile failed");
            return sh;
        }
        @Override public void onSurfaceCreated(GL10 unused,EGLConfig config) {
            try {
                int vs=shader(GLES20.GL_VERTEX_SHADER,"attribute vec3 p; void main(){gl_Position=vec4(p,1.0);}");
                int fs=shader(GLES20.GL_FRAGMENT_SHADER,"precision mediump float; uniform vec4 c; void main(){gl_FragColor=c;}");
                program=GLES20.glCreateProgram(); GLES20.glAttachShader(program,vs); GLES20.glAttachShader(program,fs); GLES20.glLinkProgram(program);
                int[] ok={0}; GLES20.glGetProgramiv(program,GLES20.GL_LINK_STATUS,ok,0);
                if(ok[0]!=GLES20.GL_TRUE) throw new IllegalStateException("program link failed");
                position=GLES20.glGetAttribLocation(program,"p"); color=GLES20.glGetUniformLocation(program,"c");
                if(position<0||color<0) throw new IllegalStateException("shader locations missing");
                initialized=true;
            } catch(Throwable ex) {Log.e("SyntheticGpuHealth","GPU_HEALTH_FAIL",ex);}
        }
        @Override public void onSurfaceChanged(GL10 unused,int w,int h) {width=w;height=h;GLES20.glViewport(0,0,w,h);}
        private void triangle(float[] v,float r,float g,float b) {
            FloatBuffer f=ByteBuffer.allocateDirect(v.length*4).order(ByteOrder.nativeOrder()).asFloatBuffer(); f.put(v).position(0);
            GLES20.glUniform4f(color,r,g,b,1f); GLES20.glVertexAttribPointer(position,3,GLES20.GL_FLOAT,false,0,f);
            GLES20.glEnableVertexAttribArray(position); GLES20.glDrawArrays(GLES20.GL_TRIANGLES,0,3);
        }
        private void sample(float x,float y,int r,int g,int b) {
            ByteBuffer pixel=ByteBuffer.allocateDirect(4);
            GLES20.glReadPixels((int)(width*x),(int)(height*y),1,1,GLES20.GL_RGBA,GLES20.GL_UNSIGNED_BYTE,pixel);
            int[] ref={r,g,b}; for(int k=0;k<3;k++) if(Math.abs((pixel.get(k)&255)-ref[k])>2) throw new IllegalStateException("unexpected source geometry pixel");
        }
        @Override public void onDrawFrame(GL10 unused) {
            if(!initialized)return;
            try {
                GLES20.glClearColor(16/255f,32/255f,64/255f,1f);
                GLES20.glClearDepthf(1f); GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT|GLES20.GL_DEPTH_BUFFER_BIT);
                GLES20.glEnable(GLES20.GL_DEPTH_TEST); GLES20.glDepthFunc(GLES20.GL_LESS); GLES20.glUseProgram(program);
                // Near primitives deliberately precede the far primitive: a bad or missing depth buffer changes samples.
                triangle(LEFT,1,0,0); triangle(RIGHT,0,1,0); triangle(FAR,0,0,1);
                GLES20.glFinish();
                sample(.30f,.45f,255,0,0); sample(.70f,.45f,0,255,0); sample(.50f,.65f,0,0,255); sample(.05f,.95f,16,32,64);
                if(GLES20.glGetError()!=GLES20.GL_NO_ERROR)throw new IllegalStateException("GLES error");
                Log.i("SyntheticGpuHealth","GPU_HEALTH_OK samples=4 depth=true");
            } catch(Throwable ex){Log.e("SyntheticGpuHealth","GPU_HEALTH_FAIL",ex);}
        }
    }
}
