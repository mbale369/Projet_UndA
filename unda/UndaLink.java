import java.io.*;
import java.lang.instrument.Instrumentation;
import java.net.UnixDomainSocketAddress;
import java.nio.channels.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicLong;
import java.lang.reflect.Proxy;

/** Optional startup extension. Uses UGS public interfaces only, no bytecode changes. */
public class UndaLink {
    static final String BASE="com.willwinder.universalgcodesender.";
    static Object get(Object o,String method) throws Exception {
        return o.getClass().getMethod(method).invoke(o);
    }
    static Object backend(Instrumentation vm) throws Exception {
        for(Class<?> c:vm.getAllLoadedClasses()){
            if(c.getName().equals(BASE+"model.GUIBackend")){
                ClassLoader loader=c.getClassLoader();
                Class<?> lookup=loader.loadClass(BASE+"services.LookupService");
                Class<?> api=loader.loadClass(BASE+"model.BackendAPI");
                return ((Optional<?>)lookup.getMethod("lookupOptional",Class.class)
                       .invoke(null,api)).orElse(null);
            }
        }
        return null;
    }
    public static void premain(String socket,Instrumentation vm){
        Thread worker=new Thread(()->{
            try(SocketChannel channel=SocketChannel.open(UnixDomainSocketAddress.of(socket))){
                var input=new BufferedReader(Channels.newReader(channel,"UTF-8"));
                var output=new PrintWriter(Channels.newWriter(channel,"UTF-8"),true);
                Object api=null;
                for(int i=0; i<120 && api==null; i++){
                    Thread.sleep(500);
                    api=backend(vm);
                }
                if(api==null)return;
                final UndaLink link=new UndaLink(api);
                String request;
                while((request=input.readLine())!=null){
                    if(request.length()>64)return;
                    String reply;
                    try { reply=link.tick(request); }
                    catch(Exception ex){link.stage="FAULT";reply="FAULT";}
                    String finished=link.finished.getAndSet(null);
                    output.println(finished==null ? reply : reply+"\t"+finished);
                    if(output.checkError())return;
                }
            }catch(Exception ignored){/* UndA treats closed links as unavailable. */}
        },"UndA local control");
        worker.setDaemon(true);
        worker.start();
    }

    final Object api;
    Object controller, previous, listener;
    final java.util.concurrent.atomic.AtomicReference<String> finished=new java.util.concurrent.atomic.AtomicReference<>();
    String runningFile, completedFile;
    boolean observedRun;
    final AtomicLong generation=new AtomicLong();
    long epoch, last, deadline;
    Object file, machine, work;
    String stage="IDLE";
    boolean fresh;
    UndaLink(Object api){this.api=api;}

    void bind(Object c) throws Exception {
        Class<?> type=c.getClass().getClassLoader().loadClass(BASE+"listeners.ControllerListener");
        listener=Proxy.newProxyInstance(type.getClassLoader(),new Class[]{type},(proxy,m,args)->{
            synchronized(this){
                switch(m.getName()){
                    case "streamStarted":
                        Object selected=get(api,"getGcodeFile");
                        runningFile=selected==null?null:selected.toString();
                        completedFile=null;
                        observedRun=false;
                        break;
                    case "commandComplete":
                        if(Boolean.TRUE.equals(get(args[0],"isError")))runningFile=null;
                        break;
                    case "streamCanceled":case "receivedAlarm":
                        runningFile=null; completedFile=null;
                        break;
                    case "streamComplete":
                        completedFile=observedRun?runningFile:null;
                        runningFile=null;
                        break;
                    case "statusStringListener":
                        String state=get(args[0],"getState").toString();
                        if("RUN".equals(state) && runningFile!=null)observedRun=true;
                        if("ALARM".equals(state) || "DISCONNECTED".equals(state)){
                            runningFile=null; completedFile=null;
                        }
                        if("IDLE".equals(state) && completedFile!=null){
                            if(completedFile.equals(String.valueOf(get(api,"getGcodeFile"))))
                                finished.set(Base64.getEncoder().encodeToString(
                                    completedFile.getBytes(java.nio.charset.StandardCharsets.UTF_8)));
                            completedFile=null;
                        }
                }
            }
            switch(m.getName()){
                case "equals":return proxy==args[0];
                case "hashCode":return System.identityHashCode(proxy);
                case "toString":return "UndA observer";
                case "streamStarted":case "streamCanceled":case "streamComplete":
                case "receivedAlarm":case "streamResumed":case "probeCoordinates":
                    generation.incrementAndGet();
            }
            return null;
        });
        c.getClass().getMethod("addListener",type).invoke(c,listener);
        controller=c;
        synchronized(this){runningFile=null; completedFile=null;}
        previous=null;
        fresh=false;
    }
    void stopSpindle() throws Exception {
        Object manager=get(controller,"getOverrideManager");
        Class<?> cmd=controller.getClass().getClassLoader().loadClass(BASE+"model.Overrides");
        manager.getClass().getMethod("sendOverrideCommand",cmd)
            .invoke(manager,cmd.getField("CMD_TOGGLE_SPINDLE").get(null));
    }
    boolean compatible(Object c) throws Exception {
        return c.getClass().getName().equals(BASE+"GrblController")
            && get(c,"getFirmwareVersion").toString().matches("GRBL 1[.]1[a-z]?")
            && Boolean.TRUE.equals(get(c,"getStatusUpdatesEnabled"))
            && Boolean.TRUE.equals(get(get(c,"getCapabilities"),"hasOverrides"))
            && c.getClass().getMethod("getCapabilities").invoke(c).getClass()
                .getMethod("hasCapability",String.class).invoke(get(c,"getCapabilities"),"REAL_TIME").equals(true);
    }
    String fault(){return stage="FAULT";}
    String tick(String request) throws Exception {
        Object c=get(api,"getController");
        if(c==null || !Boolean.TRUE.equals(get(api,"isConnected"))){
            synchronized(this){runningFile=null; completedFile=null;}
            if(!stage.equals("IDLE"))return fault();
            return "OFFLINE";
        }
        if(stage.equals("FAULT"))return stage;
        if(c!=controller){
            if(!stage.equals("IDLE"))return fault();
            if(!compatible(c))return "UNSUPPORTED";
            bind(c);
        }
        long now=System.nanoTime();
        Object s=get(c,"getControllerStatus");
        boolean changed=s!=previous;
        if(previous!=null && now-last>1_500_000_000L){
            if(!stage.equals("IDLE"))return fault();
            previous=null;
            fresh=false;
        }
        if(changed){
            fresh=previous!=null;
            previous=s;
            last=now;
        }
        if(!fresh || now-last>1_500_000_000L || !compatible(c))
            return stage.equals("IDLE")?"STALE":fault();
        Object path=get(api,"getGcodeFile");
        boolean streaming=Boolean.TRUE.equals(get(c,"isStreaming")) && path!=null;
        boolean paused=Boolean.TRUE.equals(get(c,"isPaused"));
        String state=get(s,"getState").toString();
        boolean moving="RUN".equals(state);
        boolean hold="HOLD".equals(state) && "0".equals(get(s,"getSubState"))
            && ((Number)get(s,"getFeedSpeed")).doubleValue()==0;
        // 2.1.27 marks EMPTY_ACCESSORY_STATE as spindleCW=true. Identity matters.
        Object accessories=get(s,"getAccessoryStates");
        boolean empty=accessories==accessories.getClass().getField("EMPTY_ACCESSORY_STATE").get(null);
        double rpm=((Number)get(s,"getSpindleSpeed")).doubleValue();
        boolean spindle=!empty && Boolean.TRUE.equals(get(accessories,"spindleCW")) && rpm>0;
        boolean stopped=rpm==0 && (empty || !Boolean.TRUE.equals(get(accessories,"spindleCW")));
        Object m=get(s,"getMachineCoord"), w=get(s,"getWorkCoord");
        long current=generation.get();
        if(stage.equals("IDLE")){
            if(!streaming || paused || !moving || !spindle || m==null || w==null)return "IDLE";
            if(!request.equals("PAUSE "+current))return "RUN "+current;
            epoch=current;
            file=path;
            deadline=now+12_000_000_000L;
            stage="STOPPING";
            get(c,"pauseStreaming");
            return stage;
        }
        if(!streaming || !file.equals(path))return fault();
        if(stage.equals("RESUMING")){
            if(now>deadline || paused || !(moving || hold))return fault();
            if(changed && moving && spindle)stage="IDLE";
            return stage;
        }
        if(!paused || current!=epoch || !(moving || "HOLD".equals(state)))return fault();
        if(stage.equals("STOPPING")){
            if(now>deadline)return fault();
            if(!changed || !hold)return stage;
            if(!spindle || m==null || w==null)return fault();
            if(!valid(m) || !valid(w))return fault();
            machine=m;
            work=w;
            stage="SPINDLE";
            stopSpindle();
            return stage;
        }
        if(!hold || !machine.equals(m) || !work.equals(w)
                || !xyz(machine).equals(xyz(m)) || !xyz(work).equals(xyz(w)))return fault();
        if(stage.equals("SPINDLE")){
            if(now>deadline)return fault();
            if(!changed || !stopped)return stage;
            stage="HELD";
        }
        if(!stopped)return fault();
        if(request.equals("PLAY "+epoch)){
            stage="RESUMING";
            deadline=now+15_000_000_000L;
            get(c,"resumeStreaming");
            return stage;
        }
        return "HELD "+epoch+" "+xyz(machine)+" / "+xyz(work);
    }
    static boolean valid(Object p) throws Exception {
        for(String axis:List.of("getX","getY","getZ"))
            if(!Double.isFinite(((Number)get(p,axis)).doubleValue()))return false;
        return true;
    }
    static String xyz(Object p) throws Exception {
        return get(p,"getUnits")+" "+get(p,"getX")+" "+get(p,"getY")+" "+get(p,"getZ");
    }
}
