package local.azl.ad12home;
import android.content.*;
import android.widget.Toast;
public final class Result extends BroadcastReceiver {
    @Override public void onReceive(Context c,Intent i) {
        int result=i.getIntExtra("result",0);
        Toast.makeText(c,result==1?"后台应用和最近任务已清空":result==2?"部分应用或最近任务未能清理":"操作未完成，请回到桌面重试",Toast.LENGTH_SHORT).show();
    }
}
