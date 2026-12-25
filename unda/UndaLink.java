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
                try{
                    while((request=input.readLine())!=null){
                        if(request.length()>64)return;
                        String reply;
                        try { reply=link.tick(request); }
                        catch(Exception ex){link.stage="FAULT";reply="FAULT";}
                        String finished=link.finished.getAndSet(null);
                        output.println(reply+"\t"+(finished==null?"":finished)+"\t"+link.heightAlert());
                        if(output.checkError())return;
                    }
                }finally{
                    link.finishStop(200);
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
    String pausePosition="";
    String stage="IDLE";
    boolean fresh, controls, waitPark;
    volatile String checkpoint;
    Object parkMachine, parkWork;
    Object plannedFile;
    boolean plannedVerified;
    long parkEpoch;
    static final java.util.regex.Pattern CHECKPOINT=java.util.regex.Pattern.compile(
        "UNDA_CHECKPOINT X(-?\\d+(?:\\.\\d+)?) Y(-?\\d+(?:\\.\\d+)?) Z(-?\\d+(?:\\.\\d+)?)");
    Object armedFile;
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
                        checkpoint=null;
                        plannedFile=null;
                        plannedVerified=false;
                        waitPark=false;
                        observedRun=false;
                        break;
                    case "commandComplete":
                        if(Boolean.TRUE.equals(get(args[0],"isError"))){runningFile=null; checkpoint=null;}
                        else {
                            Object cmd=args[0];
                            String code=String.valueOf(get(cmd,"getCommandString")).replaceAll("\\s+","");
                            String comment=String.valueOf(get(cmd,"getComment"));
                            if(code.matches("M0+") && Boolean.TRUE.equals(get(cmd,"isOk")) &&
                                    CHECKPOINT.matcher(comment).find())checkpoint=comment;
                            else if(!code.isEmpty())checkpoint=null;
                        }
                        break;
                    case "streamCanceled":case "receivedAlarm":
                        runningFile=null; completedFile=null; checkpoint=null;
                        break;
                    case "streamComplete":
                        checkpoint=null;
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
    /** Read only. Height corrected twice, or an uncorrected copper file being sent. */
    String heightAlert(){
        try{
            Object path=get(api,"getGcodeFile");
            if(path==null)return "";
            String name=new File(path.toString()).getName();
            boolean apply=Boolean.TRUE.equals(get(get(get(api,"getSettings"),"getAutoLevelSettings"),"getApplyToGcode"));
            if(apply && name.matches(".*(_CONTROLE_OPERATEUR|_PAUSES_UNDA)[.]gcode"))return "TWICE";
            Object c=get(api,"getController");
            if(!apply && name.matches("0[24]_FACE_[AB]_.*RAW[.]ngc") && c!=null
                    && Boolean.TRUE.equals(get(c,"isStreaming")))return "RAW";
        }catch(Exception ignored){}
        return "";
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
    String fault(){
        // Suspend the host sender if the same controlled job is still active.
        // This is a best-effort request, not confirmation of physical stopping.
        if(controls && armedFile!=null && controller!=null){
            try{
                if(controller==get(api,"getController") && armedFile.equals(get(api,"getGcodeFile"))
                        && Boolean.TRUE.equals(get(controller,"isStreaming"))
                        && !Boolean.TRUE.equals(get(controller,"isPaused")))
                    get(controller,"pauseStreaming");
            }catch(Exception ignored){}
        }
        return stage="FAULT";
    }
    /** UndA is gone. Complete only a stop already under way: never pause, never resume. */
    void finishStop(long period){
        long limit=System.nanoTime()+12_000_000_000L;
        while((stage.equals("STOPPING") || stage.equals("SPINDLE")) && System.nanoTime()<limit){
            try{
                Thread.sleep(period);
                tick("STATE");
            }catch(Exception ex){stage="FAULT";}
        }
    }
    String tick(String request) throws Exception {
        controls=!request.equals("OBSERVE");
        Object c=get(api,"getController");
        if(c==null || !Boolean.TRUE.equals(get(api,"isConnected"))){
            synchronized(this){runningFile=null; completedFile=null;}
            if(!stage.equals("IDLE") || armedFile!=null)return fault();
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
            if(!stage.equals("IDLE") || armedFile!=null)return fault();
            previous=null;
            fresh=false;
        }
        if(changed){
            fresh=previous!=null;
            previous=s;
            last=now;
        }
        if(!fresh || now-last>1_500_000_000L || !compatible(c))
            return stage.equals("IDLE") && armedFile==null?"STALE":fault();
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
        if(!Objects.equals(path,plannedFile)){
            plannedFile=path;
            plannedVerified=verifiedPlan(path);
        }
        boolean planned=plannedVerified;
        if(stage.equals("PARKED")){
            if(!controls || !streaming || !file.equals(path) || current!=parkEpoch ||
                    !hold || !stopped || !matchesPark(m,w))return fault();
            if(request.equals("PLAY "+parkEpoch)){
                if(!verifiedPlan(path))return fault();
                checkpoint=null;
                waitPark=false;
                stage="IDLE";
                get(c,"resumeStreaming");
                return "RESUMING";
            }
            return "PARKED "+parkEpoch+" "+xyz(parkMachine)+" / "+xyz(parkWork);
        }
        if(controls && planned && streaming && stage.equals("IDLE") && hold && stopped &&
                changed && checkpoint!=null && checkpointMatches(w,checkpoint) &&
                m!=null && w!=null && valid(m) && valid(w)){
            file=path;
            armedFile=path;
            parkEpoch=current;
            parkMachine=m; parkWork=w;
            stage="PARKED";
            return "PARKED "+parkEpoch+" "+xyz(m)+" / "+xyz(w);
        }
        if(stage.equals("IDLE")){
            if(!streaming){armedFile=null;return "IDLE";}
            if(paused || !moving || !spindle || m==null || w==null)return "IDLE";
            if(controls)armedFile=path;
            if(planned && controls){
                if(request.equals("PAUSE "+current))waitPark=true;
                return (waitPark?"WAIT_PARK ":"RUN ")+current;
            }
            if(!request.equals("PAUSE "+current))return "RUN "+current;
            epoch=current;
            file=path;
            deadline=now+12_000_000_000L;
            if(!valid(m) || !valid(w))return fault();
            pausePosition=xyz(m)+" / "+xyz(w);
            stage="STOPPING";
            get(c,"pauseStreaming");
            return stage+" "+epoch+" "+pausePosition;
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
            if(!changed || !hold)return stage+" "+epoch+" "+pausePosition;
            if(!spindle || m==null || w==null)return fault();
            if(!valid(m) || !valid(w))return fault();
            machine=m;
            work=w;
            stage="SPINDLE";
            stopSpindle();
            return stage+" "+epoch+" "+xyz(machine)+" / "+xyz(work);
        }
        if(!hold || !machine.equals(m) || !work.equals(w)
                || !xyz(machine).equals(xyz(m)) || !xyz(work).equals(xyz(w)))return fault();
        if(stage.equals("SPINDLE")){
            if(now>deadline)return fault();
            if(!changed || !stopped)return stage+" "+epoch+" "+xyz(machine)+" / "+xyz(work);
            stage="HELD";
        }
        if(!stopped)return fault();
        // Standard GRBL feed hold has no verified retract. Never restart
        // a spindle which may still be embedded in the workpiece.
        return "HELD "+epoch+" "+xyz(machine)+" / "+xyz(work);
    }
    boolean verifiedPlan(Object file) {
        try {
            if(file==null || !file.toString().endsWith("_PAUSES_UNDA.gcode"))return false;
            var path=java.nio.file.Path.of(file.toString());
            var manifest=path.resolveSibling(path.getFileName().toString().replaceFirst("[.]gcode$",".json"));
            if(java.nio.file.Files.isSymbolicLink(path) || java.nio.file.Files.isSymbolicLink(manifest) ||
                    java.nio.file.Files.size(path)>8_388_608 || java.nio.file.Files.size(manifest)>1_048_576)return false;
            var match=java.util.regex.Pattern.compile("\"output_sha256\"\\s*:\\s*\"([a-f0-9]{64})\"")
                .matcher(java.nio.file.Files.readString(manifest));
            if(!match.find())return false;
            var digest=java.security.MessageDigest.getInstance("SHA-256").digest(java.nio.file.Files.readAllBytes(path));
            return java.util.HexFormat.of().formatHex(digest).equals(match.group(1));
        }catch(Exception ignored){return false;}
    }
    boolean matchesPark(Object m,Object w) throws Exception {
        return m!=null && w!=null && xyz(parkMachine).equals(xyz(m)) && xyz(parkWork).equals(xyz(w));
    }
    static boolean checkpointMatches(Object w,String marker) throws Exception {
        if(w==null || !valid(w) || !"MM".equals(get(w,"getUnits").toString()))return false;
        var match=CHECKPOINT.matcher(marker);
        if(!match.find())return false;
        double x=Double.parseDouble(match.group(1)), y=Double.parseDouble(match.group(2)), z=Double.parseDouble(match.group(3));
        return z>=10.0 && Math.abs(x-((Number)get(w,"getX")).doubleValue())<=0.002 &&
            Math.abs(y-((Number)get(w,"getY")).doubleValue())<=0.002 &&
            Math.abs(z-((Number)get(w,"getZ")).doubleValue())<=0.002;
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
