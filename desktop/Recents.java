// Only run by the root-owned desktop service on the Android 13 image.
public final class Recents {
    public static void main(String[] args) throws Exception {
        Class<?> atm=Class.forName("android.app.ActivityTaskManager");
        Object service=atm.getMethod("getService").invoke(null);
        java.lang.reflect.Method clear=Class.forName("android.app.IActivityTaskManager")
                .getMethod("removeAllVisibleRecentTasks");
        if(args.length==1 && args[0].equals("clear"))clear.invoke(service);
        System.out.println("recents OK");
    }
}
