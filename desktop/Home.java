package local.azl.ad12home;

import android.app.Activity;
import android.content.Intent;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.Toast;
import java.io.FileOutputStream;
import java.io.IOException;

public final class Home extends Activity {
    private int dp(int n) { return Math.round(getResources().getDisplayMetrics().density*n); }
    private GradientDrawable shape(int color, int border) {
        GradientDrawable d=new GradientDrawable();
        d.setColor(color); d.setCornerRadius(dp(7)); d.setStroke(dp(1),border);
        return d;
    }
    private void button(FrameLayout frame,String label,int x,int y,int color,View.OnClickListener click) {
        boolean main=y==0;
        Button b=new Button(this);
        b.setText(label); b.setTextColor(color); b.setTextSize(main?19:15);
        b.setGravity(Gravity.CENTER); b.setStateListAnimator(null);
        b.setFilterTouchesWhenObscured(true); b.setPadding(0,0,0,0);
        int border=main?0xff91def8:0xff30516d;
        StateListDrawable bg=new StateListDrawable();
        for(int state:new int[]{android.R.attr.state_pressed,android.R.attr.state_focused})
            bg.addState(new int[]{state},shape(main?0xff57bee7:0xff294968,border));
        bg.addState(new int[0],shape(main?0xff91def8:0xff142a42,border));
        b.setBackground(bg); b.setOnClickListener(click);
        b.setTranslationX(x*dp(155)/2f); b.setTranslationY(dp(y-31));
        frame.addView(b,new FrameLayout.LayoutParams(dp(main?300:145),dp(main?60:50),Gravity.CENTER));
    }
    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        FrameLayout f=new FrameLayout(this); f.setBackgroundColor(0xff0b192b);
        button(f,"打开碧蓝航线",0,0,0xff071f32,v->launch("com.bilibili.azurlane","未找到碧蓝航线，请检查安装状态"));
        button(f,"打开设置",1,68,0xffd2ebfb,v->open(new Intent("android.settings.SETTINGS").setPackage("com.android.settings").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),"无法打开系统设置"));
        button(f,"全部清除",-1,68,0xffffcb9b,v->request(2,"正在关闭包括碧蓝航线在内的所有后台应用"));
        setContentView(f);
    }
    private void launch(String pkg,String msg) { open(getPackageManager().getLaunchIntentForPackage(pkg),msg); }
    private void open(Intent i,String msg) {
        try { if(i!=null){startActivity(i);return;} } catch(RuntimeException ignored){}
        Toast.makeText(this,msg,Toast.LENGTH_SHORT).show();
    }
    private void request(int code,String msg) {
        try(FileOutputStream out=openFileOutput("azl-action",MODE_PRIVATE)){out.write(code);}
        catch(IOException e){msg="请求失败，请重试";}
        Toast.makeText(this,msg,Toast.LENGTH_SHORT).show();
    }
}
