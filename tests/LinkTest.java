/** Offline. UGS parses synthetic reports. No communicator or device. */
public class LinkTest {
    public Object status;
    public int pauses, stops, resumes;
    public boolean paused;
    public String file="A.ngc";
    public LinkTest getController(){return this;}
    public boolean isConnected(){return true;}
    public boolean isPaused(){return paused;}
    public boolean isStreaming(){return true;}
    public Object getControllerStatus(){return status;}
    public String getGcodeFile(){return file;}
    public void pauseStreaming(){pauses++;paused=true;}
    public void resumeStreaming(){resumes++;paused=false;}
    final UndaLink link=new UndaLink(this){
        boolean compatible(Object c){return true;}
        void bind(Object c){controller=c;}
        void stopSpindle(){stops++;}
    };
    String report(String state,boolean on,String command,int x) throws Exception{
        String raw="<"+state+"|MPos:"+x+".000,2.000,3.000|FS:0,"+(on?"1000":"0")+
            "|WCO:0.000,0.000,0.000|Ov:100,100,100"+(on?"|A:S":"")+">";
        Class<?> u=Class.forName(UndaLink.BASE+"model.UnitUtils$Units");
        status=Class.forName(UndaLink.BASE+"GrblUtils").getMethod("getStatusFromStatusStringV1",
            Class.forName(UndaLink.BASE+"listeners.ControllerStatus"),String.class,u)
            .invoke(null,status,raw,u.getField("MM").get(null));
        return link.tick(command);
    }
    void held() throws Exception{
        report("Run",true,"STATE",1);
        assert report("Run",true,"STATE",1).equals("RUN 0");
        assert report("Run",true,"PAUSE 0",1).equals("STOPPING");
        assert report("Hold:1",true,"PAUSE 0",2).equals("STOPPING");
        assert pauses==1 && stops==0;
        assert report("Hold:0",true,"STATE",3).equals("SPINDLE");
        assert report("Hold:0",true,"STATE",3).equals("SPINDLE");
        assert stops==1;
        assert report("Hold:0",false,"STATE",3).startsWith("HELD ");
    }
    public static void main(String[] args)throws Exception{
        LinkTest t=new LinkTest();
        t.held();
        assert t.report("Hold:0",false,"PLAY 0",3).equals("RESUMING");
        t.report("Run",true,"PLAY 0",4);
        assert t.resumes==1;
        for(int i=0;i<4;i++){
            t=new LinkTest(); t.held();
            if(i==0)t.file="B.ngc";
            if(i==1)t.link.generation.incrementAndGet();
            assert t.report("Hold:0",i==2,"PLAY 0",i==3?4:3).equals("FAULT");
            assert t.resumes==0;
        }
        System.out.println("UGS parser, hold sequence, single toggle, resume, 4 interlocks OK");
    }
}
