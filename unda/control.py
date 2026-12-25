"""One private connection per UGS launch. Commands expire and are never replayed."""
import base64
from pathlib import Path
from uuid import uuid4
import queue, socket, tempfile, threading, time, subprocess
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
        self.saved=True  # Latest record: None pending, False failed.
        self.alert=''    # Height correction problem seen in UGS.

    def state(self):
        with self.lock:
            # Faults and motion stay visible. A failed record only hides rest states.
            if self.saved is False and self.status in ('OBSERVE','IDLE','OFFLINE','HELD','PARKED','LOST','OFF'):
                return 'SAVE_ERROR'
            if self.status in ('RUN','HELD','PARKED','WAIT_PARK') and time.monotonic()-self.received>1:
                return 'STALE'
            if self.status=='PARKED' and self.saved is not True:
                return 'WAIT'
            return self.status

    def request(self, action, expected):
        with self.lock:
            if (expected!=self.snapshot or time.monotonic()-self.received>1
                    or (self.status,action) not in (('RUN','PAUSE'),('PARKED','PLAY'))
                    or (action=='PLAY' and self.saved is not True)):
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
            self.alert=''
            self.saved=True
            self.automatic=power.LowBattery()
        threading.Thread(target=self.monitor,args=(proc,server,tmp,folder,controls),daemon=True).start()
        return proc

    def write(self,proc,records):
        """Only disk access of the link. A full or slow disk never blocks the dialogue."""
        while (files:=records.get()) is not None:
            try:
                for path,data in files:
                    core.save(path,data)
                saved=True
            except (OSError,ValueError):
                saved=False
            with self.lock:
                # A newer pending record decides. Its own result will follow.
                if self.owner is proc and (not saved or records.empty()):
                    self.saved=saved

    def record(self,proc,records,*files):
        with self.lock:
            if self.owner is proc:self.saved=None
            records.put(files)

    def monitor(self,proc,server,tmp,folder,controls=True):
        previous=''
        pause=None
        records=queue.SimpleQueue()
        writer=threading.Thread(target=self.write,args=(proc,records),daemon=True)
        writer.start()
        try:
            with tmp,server:
                conn,_=server.accept()
                with conn,conn.makefile('rb') as stream:
                    conn.settimeout(70)
                    while self.owner is proc and proc.poll() is None:
                        supply=power.inspect()
                        cmd=self.command(supply) if controls else "OBSERVE"
                        conn.sendall((cmd+'\n').encode())
                        answer=stream.readline(8192)
                        if not answer.endswith(b'\n'):break
                        conn.settimeout(2)
                        reply=answer.decode().strip()
                        reply,event,alert=(reply.split('\t')+['',''])[:3]
                        alert=alert if alert in ALERTS else ''
                        if event:
                            filename=base64.b64decode(event,validate=True).decode()
                            self.record(proc,records,(folder/f'fin-ugs-{uuid4().hex}.json',dict(path=filename)))
                        status=reply.split()[0] if controls else 'OBSERVE'
                        # Never delay spindle stop for disk I/O. Play waits for the durable record.
                        if status in ('STOPPING','WAIT_PARK') and previous!=status:
                            pause=dict(utc=time.time(),power=vars(supply),request_position=reply)
                        if status in ('STOPPING','SPINDLE','HELD','PARKED','WAIT_PARK','FAULT','RESUMING') and status!=previous:
                            record=dict(utc=time.time(),state=reply,power=vars(supply),pause=pause,
                                        restart_from_disk=False,resume_permitted=status=='PARKED')
                            files=[(folder/('ugs-'+status+'.json'),record)]
                            if status=='PARKED':
                                files.append((folder/('ugs-PARKED-'+uuid4().hex+'.json'),record))
                            self.record(proc,records,*files)
                        previous=status
                        if alert and alert!=self.alert:
                            self.record(proc,records,(folder/f'ugs-ALERTE-{alert}.json',dict(utc=time.time(),state=reply)))
                        with self.lock:
                            if self.owner is not proc:return
                            self.alert=alert
                            self.snapshot=reply
                            self.received=time.monotonic()
                            if self.pending is None:self.status=status
                        time.sleep(0.2)
        except (OSError,ValueError,IndexError):
            pass
        finally:
            lost=dict(utc=time.time(),state=self.snapshot,pause=pause,
                      restart_from_disk=False,resume_permitted=False)
            with self.lock:
                if self.owner is proc:
                    self.status='LOST' if previous not in ('OFFLINE','IDLE','OBSERVE','UNSUPPORTED') else 'OFF'
                    self.pending=None
                    self.alert=''
            if controls and previous not in ('','OFFLINE','IDLE','UNSUPPORTED'):
                self.record(proc,records,(folder/'ugs-LOST.json',lost))
            records.put(None)
            writer.join()

link=Link()

ALERTS={
    'TWICE':'Hauteur corrigée deux fois : le fichier est déjà corrigé et Apply est coché dans UGS. Arrêter la gravure, décocher Apply, puis rouvrir le fichier.',
    'RAW':'Fichier brut envoyé sans correction de hauteur. Arrêter la gravure et ouvrir le fichier corrigé par UndA.',
}

LABELS={
    'OBSERVE':'Surveillance UGS active','OFF':'Pilotage inactif','START':'Connexion à UGS…','OFFLINE':'UGS hors connexion',
    'IDLE':'En attente de coupe','RUN':'Coupe en cours','STOPPING':'Arrêt des axes…',
    'SPINDLE':'Arrêt de la broche…','HELD':'Pause · fraise non dégagée · reprise bloquée',
    'PARKED':'Pause programmée · contrôler le dégagement','WAIT_PARK':'Pause demandée · prochain point','WAIT':'Demande en cours…','RESUMING':'Reprise en cours…','STALE':'État non confirmé',
    'FAULT':'Arrêt non garanti · vérifier UGS','LOST':'Liaison perdue · vérifier UGS',
    'UNSUPPORTED':'Contrôleur incompatible','SAVE_ERROR':'Échec de sauvegarde · vérifier UGS',
}
