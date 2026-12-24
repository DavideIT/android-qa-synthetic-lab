package org.synthetic.arm32probe;
import android.app.Activity;
import android.os.Bundle;
import android.opengl.GLES30;
import android.opengl.GLSurfaceView;
import android.util.Log;
import android.view.View;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import javax.microedition.khronos.egl.EGLConfig;
import javax.microedition.khronos.opengles.GL10;

/** Generic owned GLES3 geometry and two distinct ASTC LDR 6x6 void-extent blocks. */
public final class GpuHealthActivity extends Activity {
    @Override public void onCreate(Bundle bundle) {
        super.onCreate(bundle);
        getWindow().getDecorView().setSystemUiVisibility(
            View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN |
            View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN |
            View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
        GLSurfaceView surface = new GLSurfaceView(this);
        surface.setEGLContextClientVersion(3);
        surface.setEGLConfigChooser(8,8,8,8,16,0);
        surface.setRenderer(new Scene());
        surface.setRenderMode(GLSurfaceView.RENDERMODE_WHEN_DIRTY);
        setContentView(surface);
    }
    private static final class Scene implements GLSurfaceView.Renderer {
        private int program, texProgram, vbo, texture, width,height;
        private boolean initialized;
        private static final int ASTC6X6=0x93B4;
        private static final float[] FAR={-.8f,-.7f,.5f,.8f,-.7f,.5f,0,.8f,.5f};
        private static final float[] LEFT={-.75f,-.6f,-.5f,-.05f,-.6f,-.5f,-.4f,.4f,-.5f};
        private static final float[] RIGHT={.05f,-.6f,-.5f,.75f,-.6f,-.5f,.4f,.4f,-.5f};
        private static final float[] QUAD={-1,.8f,0,1,.8f,0,-1,1,0,1,1,0};
        private static void need(boolean b,String m){if(!b)throw new IllegalStateException(m);}
        private static void noError(String where){need(GLES30.glGetError()==GLES30.GL_NO_ERROR,where);}
        private static int shader(int type,String text) {
            int s=GLES30.glCreateShader(type);GLES30.glShaderSource(s,text);GLES30.glCompileShader(s);
            int[] ok={0};GLES30.glGetShaderiv(s,GLES30.GL_COMPILE_STATUS,ok,0);need(ok[0]==GLES30.GL_TRUE,"shader compile");return s;
        }
        private static int program(String vertex,String fragment){
            int p=GLES30.glCreateProgram();GLES30.glAttachShader(p,shader(GLES30.GL_VERTEX_SHADER,vertex));GLES30.glAttachShader(p,shader(GLES30.GL_FRAGMENT_SHADER,fragment));GLES30.glLinkProgram(p);
            int[] ok={0};GLES30.glGetProgramiv(p,GLES30.GL_LINK_STATUS,ok,0);need(ok[0]==GLES30.GL_TRUE,"program link");return p;
        }
        // Khronos Data Format 1.4 section 23.22: 0x1fc mode, bit9 LDR=0,
        // bits10..11 reserved=1, four 13-bit extent fields all ones. UNORM16 RGBA.
        private static void block(ByteBuffer b,int r,int g,int bl){
            b.putShort((short)0xFDFC).putShort((short)0xFFFF).putInt(-1);
            for(int c:new int[]{r,g,bl,255})b.putShort((short)(c*257));
        }
        @Override public void onSurfaceCreated(GL10 unused,EGLConfig config){
            try{
                int[] v={0};GLES30.glGetIntegerv(GLES30.GL_MAJOR_VERSION,v,0);need(v[0]>=3,"not GLES3");
                GLES30.glGetIntegerv(GLES30.GL_NUM_EXTENSIONS,v,0);boolean astc=false;
                for(int i=0;i<v[0];i++){String e=GLES30.glGetStringi(GLES30.GL_EXTENSIONS,i);if("GL_KHR_texture_compression_astc_ldr".equals(e)||"GL_KHR_texture_compression_astc_hdr".equals(e))astc=true;}
                // GLES 3.2 cores ASTC LDR; verify exact format regardless of version/extension.
                int[] minor={0},major={0};GLES30.glGetIntegerv(GLES30.GL_MAJOR_VERSION,major,0);GLES30.glGetIntegerv(GLES30.GL_MINOR_VERSION,minor,0);
                need(astc||major[0]>3||(major[0]==3&&minor[0]>=2),"ASTC LDR capability absent");
                GLES30.glGetIntegerv(GLES30.GL_NUM_COMPRESSED_TEXTURE_FORMATS,v,0);need(v[0]>0 && v[0]<4096,"compressed texture inventory");
                int[] formats=new int[v[0]];GLES30.glGetIntegerv(GLES30.GL_COMPRESSED_TEXTURE_FORMATS,formats,0);boolean fmt=false;for(int f:formats)if(f==ASTC6X6)fmt=true;need(fmt,"ASTC 6x6 format absent");
                program=program("#version 300 es\nlayout(location=0) in vec3 p;void main(){gl_Position=vec4(p,1.);}",
                    "#version 300 es\nprecision mediump float;uniform vec4 c;out vec4 outColor;void main(){outColor=c;}");
                texProgram=program("#version 300 es\nlayout(location=0) in vec3 p;out vec2 uv;void main(){gl_Position=vec4(p,1.);uv=vec2((p.x+1.)*.5,(p.y-.8)*5.);}",
                    "#version 300 es\nprecision mediump float;in vec2 uv;uniform sampler2D tex;out vec4 outColor;void main(){outColor=texture(tex,uv);}");
                GLES30.glGenBuffers(1,v,0);vbo=v[0];need(vbo!=0,"VBO absent");
                GLES30.glGenTextures(1,v,0);texture=v[0];need(texture!=0,"texture absent");
                GLES30.glBindTexture(GLES30.GL_TEXTURE_2D,texture);
                GLES30.glTexParameteri(GLES30.GL_TEXTURE_2D,GLES30.GL_TEXTURE_MIN_FILTER,GLES30.GL_NEAREST);
                GLES30.glTexParameteri(GLES30.GL_TEXTURE_2D,GLES30.GL_TEXTURE_MAG_FILTER,GLES30.GL_NEAREST);
                GLES30.glTexParameteri(GLES30.GL_TEXTURE_2D,GLES30.GL_TEXTURE_WRAP_S,GLES30.GL_CLAMP_TO_EDGE);
                GLES30.glTexParameteri(GLES30.GL_TEXTURE_2D,GLES30.GL_TEXTURE_WRAP_T,GLES30.GL_CLAMP_TO_EDGE);
                ByteBuffer data=ByteBuffer.allocateDirect(32).order(ByteOrder.LITTLE_ENDIAN);
                block(data,32,144,224);block(data,224,112,32);data.position(0);
                GLES30.glCompressedTexImage2D(GLES30.GL_TEXTURE_2D,0,ASTC6X6,12,6,0,32,data);
                noError("ASTC compressed upload");initialized=true;
            }catch(Throwable e){Log.e("SyntheticGpuHealth","GPU_HEALTH_FAIL",e);}
        }
        @Override public void onSurfaceChanged(GL10 unused,int w,int h){width=w;height=h;GLES30.glViewport(0,0,w,h);}
        private void vertices(float[] v,int mode){
            FloatBuffer f=ByteBuffer.allocateDirect(v.length*4).order(ByteOrder.nativeOrder()).asFloatBuffer();f.put(v).position(0);
            GLES30.glBindBuffer(GLES30.GL_ARRAY_BUFFER,vbo);GLES30.glBufferData(GLES30.GL_ARRAY_BUFFER,v.length*4,f,GLES30.GL_STREAM_DRAW);
            GLES30.glEnableVertexAttribArray(0);GLES30.glVertexAttribPointer(0,3,GLES30.GL_FLOAT,false,0,0);GLES30.glDrawArrays(mode,0,v.length/3);
        }
        private void triangle(float[] v,float r,float g,float b){
            GLES30.glUniform4f(GLES30.glGetUniformLocation(program,"c"),r,g,b,1);vertices(v,GLES30.GL_TRIANGLES);
        }
        private void sample(float x,float y,int r,int g,int b){
            ByteBuffer p=ByteBuffer.allocateDirect(4);GLES30.glReadPixels((int)(width*x),(int)(height*y),1,1,GLES30.GL_RGBA,GLES30.GL_UNSIGNED_BYTE,p);
            int[] expected={r,g,b,255};for(int i=0;i<4;i++)need(Math.abs((p.get(i)&255)-expected[i])<=3,"GPU pixel readback mismatch");
        }
        @Override public void onDrawFrame(GL10 unused){
            if(!initialized)return;
            try{
                GLES30.glClearColor(16/255f,32/255f,64/255f,1);GLES30.glClearDepthf(1);
                GLES30.glClear(GLES30.GL_COLOR_BUFFER_BIT|GLES30.GL_DEPTH_BUFFER_BIT);
                GLES30.glEnable(GLES30.GL_DEPTH_TEST);GLES30.glDepthFunc(GLES30.GL_LESS);GLES30.glUseProgram(program);
                triangle(LEFT,1,0,0);triangle(RIGHT,0,1,0);triangle(FAR,0,0,1);
                GLES30.glFinish();sample(.30f,.45f,255,0,0);sample(.70f,.45f,0,255,0);sample(.50f,.65f,0,0,255);sample(.05f,.85f,16,32,64);
                GLES30.glDisable(GLES30.GL_DEPTH_TEST);GLES30.glUseProgram(texProgram);
                GLES30.glActiveTexture(GLES30.GL_TEXTURE0);GLES30.glBindTexture(GLES30.GL_TEXTURE_2D,texture);
                GLES30.glUniform1i(GLES30.glGetUniformLocation(texProgram,"tex"),0);vertices(QUAD,GLES30.GL_TRIANGLE_STRIP);
                GLES30.glFinish();
                for(float y:new float[]{.925f,.975f}){sample(.25f,y,32,144,224);sample(.75f,y,224,112,32);}
                noError("GLES3 ASTC frame");Log.i("SyntheticGpuHealth","GPU_HEALTH_OK gles3=true geometry=4 depth=true astc6x6=4");
            }catch(Throwable e){Log.e("SyntheticGpuHealth","GPU_HEALTH_FAIL",e);}
        }
    }
}
