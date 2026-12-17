"""Nonblocking per-lane subprocess supervision with a hard process-tree deadline."""
from datetime import datetime,timezone
import json,os,re,signal,subprocess,time
from uuid import UUID


class ProcessSupervisor:
    def __init__(self,*,systemd=False,formal=False):
        self.active={};self.systemd=systemd;self.units={};self.timed_out=set()
        self.formal=formal
    def __enter__(self):return self
    def __exit__(self,*exc):self.close()

    def launch(self,lane,command,deadline,*,env=None,cwd=None):
        if lane in self.active:return False
        if deadline.tzinfo is None or deadline<=datetime.now(timezone.utc):return False
        unit=None
        if self.systemd:
            if re.fullmatch(r'[a-z][a-z0-9-]{0,40}',lane)is None:raise ValueError('COLLECTION_UNIT_LANE')
            packet=json.loads(env['PAM_COLLECTION_RUN']);run_id=UUID(packet['run_id']).hex
            if set(packet)!={'run_id','owner','generation'}:raise ValueError('COLLECTION_UNIT_PACKET')
            unit=f'pam-{"formal-" if self.formal else ""}collection-{lane}-{run_id}.service'
            seconds=max(.001,(deadline-datetime.now(timezone.utc)).total_seconds())
            scheduler = 'pam-formal-scheduler.service' if self.formal else 'pam-scheduler.service'
            runtime = [
                '-p', 'Slice=pam-formal-collection.slice',
                '-p', 'WorkingDirectory=/home/pamtest/pam-formal-current/backend',
                '-p', 'EnvironmentFile=/home/pamtest/pam-formal/config/web.env',
                '--setenv=PAM_ENVIRONMENT=formal', '--setenv=DJANGO_SETTINGS_MODULE=pam.config.formal',
                '--setenv=PAM_FORMAL_OPERATIONS_ROOT=/home/pamtest/pam-formal/operations',
                '--setenv=PAM_FORMAL_SCHEDULER_ENABLED=1',
                '--setenv=TMPDIR=/home/pamtest/pam-formal/operations/collection-data/tmp',
            ] if self.formal else [
                '-p', 'Slice=pam-trial-collection.slice',
                '-p', 'WorkingDirectory=/home/pamtest/pam-wu040/releases/wu042-v2-a22d7575a3908f5304e69377309f65a754018800/backend',
                '-p', 'Environment=TMPDIR=/home/pamtest/pam-wu040/data/tmp',
                '-p', 'EnvironmentFile=/home/pamtest/pam-wu040/config/web.env',
            ]
            command=['systemd-run','--user','--wait','--pipe','--service-type=exec','--collect','--unit='+unit,
                '-p','Requisite='+scheduler,'-p','PartOf='+scheduler,'-p','After='+scheduler,
                '-p','KillMode=control-group','-p','KillSignal=SIGKILL',
                '-p','TimeoutStopSec=1s','-p',f'RuntimeMaxSec={seconds:.3f}s',
                '-p','NoNewPrivileges=yes','-p','UMask=0077',
                *runtime,
                '--setenv=PAM_COLLECTION_RUN='+env['PAM_COLLECTION_RUN'],'--',*command]
            if env.get('PAM_DATABASE_BACKEND') == 'postgresql':
                command.insert(command.index('--'), '--setenv=PAM_DATABASE_BACKEND=postgresql')
            from .collection_resources import limits
            # The caller supplies the exact slot below; deriving it from a
            # lifetime-clamped deadline would give the wrong activation rule.
            if 'PAM_COLLECTION_SLOT' in env:
                slot=datetime.fromisoformat(env['PAM_COLLECTION_SLOT'])
                bound=limits(lane,slot)
                if bound is not None:
                    marker=command.index('--')
                    command[marker:marker]=['-p',f"MemoryMax={bound['memory_mib']}M",
                        '-p',f"TasksMax={bound['tasks_max']}"]
        options=dict(stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            env=env,cwd=cwd)
        if os.name=='posix':options['start_new_session']=True
        else:options['creationflags']=subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.CREATE_NO_WINDOW
        process=subprocess.Popen(command,**options)
        self.timed_out.discard(lane)
        if unit:self.units[lane]=unit
        self.active[lane]=(process,deadline,time.monotonic()+max(0,(deadline-datetime.now(timezone.utc)).total_seconds()))
        return True

    @staticmethod
    def stop_tree(process):
        if os.name=='posix':
            try:os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError:pass
        elif process.poll()is None:
            subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5)
        try:process.wait(timeout=5)
        except subprocess.TimeoutExpired:process.kill();process.wait(timeout=2)

    def poll(self,*,at=None):
        now=at or datetime.now(timezone.utc);done={}
        for lane,(process,until,mono)in tuple(self.active.items()):
            code=process.poll()
            if code is None and (now>=until or time.monotonic()>=mono):
                self.timed_out.add(lane)
                self._stop_unit(lane)
                self.stop_tree(process);code=process.returncode or -1
            if code is not None:
                if code and now>=until:self.timed_out.add(lane)
                # Reap lingering descendants even if their parent exited early.
                self._stop_unit(lane)
                if os.name=='posix':self.stop_tree(process)
                done[lane]=code;del self.active[lane]
        return done

    def _stop_unit(self,lane):
        unit=self.units.get(lane)
        if unit is None:return
        result=subprocess.run(['systemctl','--user','stop',unit],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=8)
        if result.returncode:
            # A collected unit may already be absent; any still-live unit is an error.
            state=subprocess.run(['systemctl','--user','show',unit,'-p','ActiveState,LoadState'],
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,timeout=5)
            values=dict(x.split('=',1)for x in state.stdout.splitlines()if'='in x)
            if values.get('LoadState')!='not-found'and(state.returncode!=0 or values.get('ActiveState')not in('inactive','failed')):
                raise RuntimeError('COLLECTION_UNIT_NOT_STOPPED')
        del self.units[lane]

    def close(self):
        for lane,(process,_,_) in tuple(self.active.items()):
            self._stop_unit(lane);self.stop_tree(process)
        self.active.clear()
