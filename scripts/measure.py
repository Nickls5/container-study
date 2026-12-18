import subprocess as sp,time,os
def run(*args):
 return sp.check_output(args,text=True,timeout=90).strip()
eng=['docker','podman']
for e in eng:
 print(e,run(e,'--version'),run(e,'image','inspect','python:3.13-alpine','--format','{{.Id}}'))
 print('ns',e,run(e,'run','--rm','--pull=never','alpine:3.22','sh','-c','echo $$; readlink /proc/self/ns/pid; readlink /proc/self/ns/user; cat /proc/self/uid_map'))
 print('warm',run(e,'run','--rm','--pull=never','alpine:3.22','true'))
print('host',os.readlink('/proc/self/ns/pid'),os.readlink('/proc/self/ns/user'))
for i in range(20):
 for e in eng[::(-1)**i]:
  t=time.monotonic_ns()
  run(e,'run','--rm','--pull=never','alpine:3.22','true')
  print('start',e,i,(time.monotonic_ns()-t)/1e6)
 if i>=10:continue
 for q in ['0.25','0.5','1','2'][i%4:]+['0.25','0.5','1','2'][:i%4]:
  for e in eng[::(-1)**i]:
   print('cpu',e,i,q,run(e,'run','--rm','--pull=never','--cpus='+q,'--memory=128m','python:3.13-alpine','python','-c',"""
import os,time,hashlib
def mem():return int(open('/sys/fs/cgroup/memory.current').read())
a=mem()
b=bytearray(32*1024**2)
m=mem()
t=time.monotonic_ns()
p=os.fork()
for _ in range(5):hashlib.sha256(b).digest()
if not p:os._exit(0)
assert os.waitpid(p,0)[1]==0
print((time.monotonic_ns()-t)/1e6,a,m,open('/sys/fs/cgroup/cpu.max').read().strip())
"""))
for e in eng:
 cid=run(e,'create','--pull=never','--memory=64m','--memory-swap=64m','python:3.13-alpine','python','-c','a=bytearray(96*1024**2)')
 print('oom',e,cid,sp.call([e,'start','-a',cid]),run(e,'inspect','--format','{{.State.ExitCode}} {{.State.OOMKilled}}',cid))
 run(e,'rm',cid)
print('DONE')
