"""Nonblocking per-lane subprocess supervision with a hard process-tree deadline."""
from datetime import datetime,timezone
import os,signal,subprocess,time


class ProcessSupervisor:
    def __init__(self):self.active={}
    def __enter__(self):return self
    def __exit__(self,*exc):self.close()

    def launch(self,lane,command,deadline,*,env=None,cwd=None):
        if lane in self.active:return False
        if deadline.tzinfo is None or deadline<=datetime.now(timezone.utc):return False
        options=dict(stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            env=env,cwd=cwd)
        if os.name=='posix':options['start_new_session']=True
        else:options['creationflags']=subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.CREATE_NO_WINDOW
        process=subprocess.Popen(command,**options)
        self.active[lane]=(process,deadline,time.monotonic()+max(0,(deadline-datetime.now(timezone.utc)).total_seconds()))
        return True

    @staticmethod
    def stop_tree(process):
        if os.name=='posix':
            try:os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError:pass
        elif process.poll()is None:
            subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],capture_output=True,timeout=5)
        try:process.wait(timeout=5)
        except subprocess.TimeoutExpired:process.kill();process.wait(timeout=2)

    def poll(self,*,at=None):
        now=at or datetime.now(timezone.utc);done={}
        for lane,(process,until,mono)in tuple(self.active.items()):
            code=process.poll()
            if code is None and (now>=until or time.monotonic()>=mono):
                self.stop_tree(process);code=process.returncode or -1
            if code is not None:
                # Reap lingering descendants even if their parent exited early.
                if os.name=='posix':self.stop_tree(process)
                done[lane]=code;del self.active[lane]
        return done

    def close(self):
        for process,_,_ in tuple(self.active.values()):self.stop_tree(process)
        self.active.clear()
