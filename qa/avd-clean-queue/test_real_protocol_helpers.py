import unittest,dataclasses
from state_machine import Host,Stop
from runner import Real
H=Host(123,456,'lab_warm_0123456789ab');TAG='clean_'+'a'*32
class SimConsole(Real):
 def __init__(self,mode='ok'):
  self.mode=mode;self.identity=H;self.events=[];self.calls=[];self.saved=False;self.ready_count=0
 def host(self):return self.identity
 def cmd(self,h,*args,**kw):
  if h!=self.identity:raise Stop('wrong live host')
  self.calls.append(args)
  if args==('emu','avd','snapshot','list'):
   if self.mode=='duplicate':return 0,f'{TAG}\n{TAG}\nOK\n'
   if self.mode=='stale':return 0,f'{TAG}\nOK\n'
   if self.mode=='missing_after_save':return 0,'No snapshots\nOK\n'
   return 0,(f'1 {TAG}\nOK\n' if self.saved else 'No snapshots\nOK\n')
  if args==('emu','avd','snapshot','save',TAG):
   if self.mode=='save_failed':return 0,'KO: failed\n'
   self.saved=True;return 0,'OK\n'
  if args==('emu','avd','snapshot','load',TAG):
   if self.mode=='load_failed':return 0,'KO: failed\n'
   if self.mode=='pid_changed':self.identity=dataclasses.replace(H,pid=124)
   return 0,'OK\n'
  raise Stop('unexpected simulated local command')
 def ready(self,h,phase,limit):
  self.ready_count+=1
  if self.host()!=h or self.mode=='ready_failed':raise Stop('snapshot readiness failed')
class Tests(unittest.TestCase):
 def test_exact_save_command_and_unique_readback(self):
  s=SimConsole();s.snapshot_save(H,TAG);self.assertEqual(s.calls,[('emu','avd','snapshot','list'),('emu','avd','snapshot','save',TAG),('emu','avd','snapshot','list')]);self.assertEqual(s.events[0]['attempts'],1)
 def test_no_save_stale_or_duplicate(self):
  for mode in ('stale','duplicate'):
   s=SimConsole(mode);self.assertRaises(Stop,s.snapshot_save,H,TAG);self.assertEqual(len(s.calls),1)
 def test_save_failed_no_repeat(self):
  s=SimConsole('save_failed');self.assertRaises(Stop,s.snapshot_save,H,TAG);self.assertEqual(len([x for x in s.calls if 'save' in x]),1)
 def test_missing_after_save_no_repeat(self):
  s=SimConsole('missing_after_save');self.assertRaises(Stop,s.snapshot_save,H,TAG);self.assertEqual(len([x for x in s.calls if 'save' in x]),1)
 def test_exact_load_and_ready(self):
  s=SimConsole();s.saved=True;s.snapshot_load(H,TAG);self.assertEqual(s.calls,[('emu','avd','snapshot','list'),('emu','avd','snapshot','load',TAG)]);self.assertEqual(s.ready_count,1)
 def test_missing_or_duplicate_no_load(self):
  for mode in ('ok','duplicate'):
   s=SimConsole(mode);self.assertRaises(Stop,s.snapshot_load,H,TAG);self.assertEqual(len(s.calls),1)
 def test_failed_load_pid_and_readiness_no_repeat(self):
  for mode in ('load_failed','pid_changed','ready_failed'):
   s=SimConsole(mode);s.saved=True;self.assertRaises(Stop,s.snapshot_load,H,TAG);self.assertEqual(len([x for x in s.calls if 'load' in x]),1)
if __name__=='__main__':unittest.main(verbosity=2)
