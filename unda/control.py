"""One private connection per UGS launch. Commands expire and are never replayed."""
import base64
from pathlib import Path
from uuid import uuid4
import socket, tempfile, threading, time, subprocess
from . import core, power

AGENT=core.ROOT/'unda/unda-link.jar'

class Link:
    def __init__(self):
        self.lock=threading.Lock()
        self.status='OFF'
        self.snapshot=''
        self.pending=None
        self.received=0
        self.automatic=power.LowBattery()
        self.owner=None

    def state(self):
        with self.lock:
            if self.status in ('RUN','HELD') and time.monotonic()-self.received>1:
                return 'STALE'
            return self.status

    def request(self, action, expected):
        with self.lock:
            if (expected!=self.snapshot or time.monotonic()-self.received>1
                    or (self.status,action) not in (('RUN','PAUSE'),('HELD','PLAY'))):
                return False
            self.pending=(action,time.monotonic(),expected)
            self.status='WAIT'
            return True

    def command(self, supply):
        low=self.automatic.update(supply)
        with self.lock:
            pending,self.pending=self.pending,None
            if time.monotonic()-self.received>1:
                return 'STATE'
            if pending:
                action,created,expected=pending
                if time.monotonic()-created>0.75 or self.snapshot!=expected:
                    return 'STATE'
                if action=='PLAY' and (supply.low or (supply.ac is None and supply.percent is not None)):
                    return 'STATE'
                return action+' '+expected.split()[1]
            if self.status=='RUN' and low:
                return 'PAUSE '+self.snapshot.split()[1]
            return 'STATE'

    def start(self,binary,raw,folder,controls=True):
        tmp=tempfile.TemporaryDirectory(prefix='unda-',dir='/tmp')
        server=socket.socket(socket.AF_UNIX)
        path=tmp.name+'/ugs'
        server.bind(path)
        server.listen(1)
        server.settimeout(75)
        try:
            proc=subprocess.Popen([str(binary),'-J-javaagent:'+str(AGENT)+'='+path,str(raw)],
                cwd=binary.parent,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,start_new_session=True)
        except BaseException:
            server.close()
            tmp.cleanup()
            raise
        with self.lock:
            self.owner=proc
            self.pending=None
            self.status='START'
            self.snapshot=''
            self.automatic=power.LowBattery()
        threading.Thread(target=self.monitor,args=(proc,server,tmp,folder,controls),daemon=True).start()
        return proc

    def monitor(self,proc,server,tmp,folder,controls=True):
        previous=''
        pause=None
        try:
            with tmp,server:
                conn,_=server.accept()
                with conn,conn.makefile('rb') as stream:
                    conn.settimeout(70)
                    while self.owner is proc and proc.poll() is None:
                        supply=power.inspect()
                        cmd=self.command(supply) if controls else "STATE"
                        conn.sendall((cmd+'\n').encode())
                        answer=stream.readline(8192)
                        if not answer.endswith(b'\n'):break
                        conn.settimeout(2)
                        reply=answer.decode().strip()
                        reply,_,event=reply.partition('\t')
                        if event:
                            filename=base64.b64decode(event,validate=True).decode()
                            core.save(folder/f'fin-ugs-{uuid4().hex}.json',dict(path=filename))
                        status=reply.split()[0] if controls else 'OBSERVE'
                        # Never delay spindle stop for disk I/O. Play requires durable confirmation.
                        if status=='STOPPING' and previous!='STOPPING':
                            pause=dict(utc=time.time(),power=vars(supply))
                        if status in ('HELD','FAULT','RESUMING') and status!=previous:
                            try:
                                core.save(folder/('ugs-'+status+'.json'),dict(utc=time.time(),state=reply,
                                    power=vars(supply),pause=pause,restart_from_disk=False))
                            except (OSError,ValueError):
                                previous='SAVE_ERROR'
                                return
                        previous=status
                        with self.lock:
                            if self.owner is not proc:return
                            self.snapshot=reply
                            self.received=time.monotonic()
                            if self.pending is None:self.status=status
                        time.sleep(0.2)
        except (OSError,ValueError,IndexError):
            pass
        finally:
            with self.lock:
                if self.owner is proc:
                    self.status=('SAVE_ERROR' if previous=='SAVE_ERROR' else
                                 'LOST' if previous not in ('OFFLINE','IDLE') else 'OFF')
                    self.pending=None

link=Link()

LABELS={
    'OBSERVE':'Surveillance UGS active','OFF':'Pilotage inactif','START':'Connexion à UGS…','OFFLINE':'UGS hors connexion',
    'IDLE':'En attente de coupe','RUN':'Coupe en cours','STOPPING':'Arrêt des axes…',
    'SPINDLE':'Arrêt de la broche…','HELD':'Pause confirmée par GRBL',
    'WAIT':'Demande en cours…','RESUMING':'Reprise en cours…','STALE':'État non confirmé',
    'FAULT':'Arrêt non garanti · vérifier UGS','LOST':'Liaison perdue · vérifier UGS',
    'UNSUPPORTED':'Contrôleur incompatible','SAVE_ERROR':'Échec de sauvegarde · vérifier UGS',
}
