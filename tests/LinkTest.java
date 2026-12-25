/** Offline. UGS parses synthetic reports. No communicator or device. */
public class LinkTest {
    public volatile Object status;
    public volatile int pauses, stops, resumes;
    public boolean paused;
    public String file="A.ngc";
    public int z=3;
    public LinkTest getController(){return this;}
    public boolean isConnected(){return true;}
    public boolean isPaused(){return paused;}
    public boolean isStreaming(){return streaming;}
    public Object getControllerStatus(){return status;}
    public String getGcodeFile(){return file;}
    public boolean apply, streaming=true;
    public LinkTest getSettings(){return this;}
    public LinkTest getAutoLevelSettings(){return this;}
    public boolean getApplyToGcode(){return apply;}
    public void pauseStreaming(){pauses++;paused=true;}
    public void resumeStreaming(){resumes++;paused=false;}
    final UndaLink link=new UndaLink(this){
        boolean compatible(Object c){return true;}
        void bind(Object c){controller=c;}
        void stopSpindle(){stops++;}
        boolean verifiedPlan(Object path){return path!=null && path.toString().endsWith("_PAUSES_UNDA.gcode");}
    };
    String report(String state,boolean on,String command,int x) throws Exception{
        set(state,on,x);
        return link.tick(command);
    }
    void set(String state,boolean on,int x) throws Exception{
        String raw="<"+state+"|MPos:"+x+".000,2.000,"+z+".000|FS:0,"+(on?"1000":"0")+
            "|WCO:0.000,0.000,0.000|Ov:100,100,100"+(on?"|A:S":"")+">";
        Class<?> u=Class.forName(UndaLink.BASE+"model.UnitUtils$Units");
        status=Class.forName(UndaLink.BASE+"GrblUtils").getMethod("getStatusFromStatusStringV1",
            Class.forName(UndaLink.BASE+"listeners.ControllerStatus"),String.class,u)
            .invoke(null,status,raw,u.getField("MM").get(null));
    }
    void held() throws Exception{
        report("Run",true,"STATE",1);
        assert report("Run",true,"STATE",1).equals("RUN 0");
        assert report("Run",true,"PAUSE 0",1).startsWith("STOPPING ");
        assert report("Hold:1",true,"PAUSE 0",2).startsWith("STOPPING ");
        assert pauses==1 && stops==0;
        assert report("Hold:0",true,"STATE",3).startsWith("SPINDLE ");
        assert report("Hold:0",true,"STATE",3).startsWith("SPINDLE ");
        assert stops==1;
        assert report("Hold:0",false,"STATE",3).startsWith("HELD ");
    }
    public static void main(String[] args)throws Exception{
        LinkTest t=new LinkTest();
        t.held();
        assert t.report("Hold:0",false,"PLAY 0",3).startsWith("HELD ");
        assert t.resumes==0;
        for(int i=0;i<4;i++){
            t=new LinkTest(); t.held();
            if(i==0)t.file="B.ngc";
            if(i==1)t.link.generation.incrementAndGet();
            assert t.report("Hold:0",i==2,"PLAY 0",i==3?4:3).equals("FAULT");
            assert t.resumes==0;
        }
        t=new LinkTest();
        t.report("Run",true,"STATE",1);
        assert t.report("Run",true,"STATE",1).equals("RUN 0");
        t.link.last=System.nanoTime()-2_000_000_000L;
        assert t.report("Run",true,"STATE",1).equals("FAULT");
        assert t.pauses==1 && t.resumes==0;
        t=new LinkTest();
        t.report("Run",true,"OBSERVE",1);
        t.report("Run",true,"OBSERVE",1);
        t.link.last=System.nanoTime()-2_000_000_000L;
        assert t.report("Run",true,"OBSERVE",1).equals("STALE");
        assert t.pauses==0;
        t=new LinkTest();t.file="A_PAUSES_UNDA.gcode";t.z=10;
        t.report("Run",true,"STATE",1);
        assert t.report("Run",true,"PAUSE 0",1).equals("WAIT_PARK 0");
        assert t.pauses==0;
        t.link.checkpoint="UNDA_CHECKPOINT X1.00000 Y2.00000 Z10.00000";
        assert t.report("Hold:0",false,"STATE",1).startsWith("PARKED ");
        assert t.report("Hold:0",false,"PLAY 0",1).equals("RESUMING");
        assert t.resumes==1;
        t=new LinkTest();t.file="A_PAUSES_UNDA.gcode";t.z=10;
        t.report("Run",true,"STATE",1);t.report("Run",true,"STATE",1);
        t.link.checkpoint="UNDA_CHECKPOINT X1.00000 Y2.00000 Z10.00000";
        assert t.report("Hold:0",false,"STATE",2).equals("IDLE");
        assert t.resumes==0;
        // A 5 mm park is no longer accepted.
        t=new LinkTest();t.file="A_PAUSES_UNDA.gcode";t.z=5;
        t.report("Run",true,"STATE",1);t.report("Run",true,"STATE",1);
        t.link.checkpoint="UNDA_CHECKPOINT X1.00000 Y2.00000 Z5.00000";
        assert t.report("Hold:0",false,"STATE",1).equals("IDLE");
        // UndA dies between axis hold and spindle stop: the link finishes alone.
        for(boolean stopping:new boolean[]{true,false}){
            t=new LinkTest();
            t.report("Run",true,"STATE",1);t.report("Run",true,"STATE",1);
            t.report("Run",true,"PAUSE 0",1);
            if(!stopping)t.report("Hold:0",true,"STATE",3);
            assert t.stops==(stopping?0:1);
            LinkTest dead=t;
            Thread machine=new Thread(()->{try{
                Thread.sleep(60);dead.set("Hold:0",true,3);
                while(dead.stops==0)Thread.sleep(5);
                Thread.sleep(40);dead.set("Hold:0",false,3);
            }catch(Exception e){throw new RuntimeException(e);}});
            machine.start();t.link.finishStop(10);machine.join();
            assert t.link.stage.equals("HELD") : t.link.stage;
            assert t.stops==1 && t.pauses==1 && t.resumes==0;
        }
        // Nothing under way: losing UndA must not touch the job.
        t=new LinkTest();
        t.report("Run",true,"STATE",1);t.report("Run",true,"STATE",1);
        t.link.finishStop(10);
        assert t.pauses==0 && t.stops==0 && t.resumes==0;
        // Height alerts: read only, whatever the job state.
        t=new LinkTest();
        t.file="/x/UndA-7e_V2_CONTROLE_OPERATEUR.gcode";
        assert t.link.heightAlert().equals("");
        t.apply=true;assert t.link.heightAlert().equals("TWICE");
        t.file="/x/UndA-7e_Z10_PAUSES_UNDA.gcode";assert t.link.heightAlert().equals("TWICE");
        t.file="/x/04_FACE_B_BCU_RAW.ngc";assert t.link.heightAlert().equals("");
        t.apply=false;assert t.link.heightAlert().equals("RAW");
        t.streaming=false;assert t.link.heightAlert().equals("");
        t.streaming=true;t.file="/x/06_PERCAGE_PTH_1P0_READY.ngc";assert t.link.heightAlert().equals("");
        t.file=null;assert t.link.heightAlert().equals("");
        assert t.pauses==0 && t.stops==0 && t.resumes==0;
        // The option read above exists in the real UGS 2.1.27 classes.
        Class<?> settings=Class.forName(UndaLink.BASE+"model.BackendAPI").getMethod("getSettings").getReturnType();
        assert settings.getMethod("getAutoLevelSettings").getReturnType().getMethod("getApplyToGcode").getReturnType()==boolean.class;
        System.out.println("UGS parser, hold sequence, single toggle, blocked resume, 4 interlocks, UndA loss, Z10 park OK");
    }
}
