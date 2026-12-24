import unittest
from verify import verify,assess
def fixture():
    lines=['START 1000']
    for i in range(14):
        t=1000+round(i*700/13)
        lines += [f'SEND {i} {t}',f'EVENT {0 if i==0 else 1 if i==13 else 2} {t} {t+3} {200+i*12} {650-i*20} 1000']
    return ['I SyntheticInputClock: '+l for l in lines]+['I SyntheticInputClock: MODE buffered','I SyntheticInputClock: READY 40 16','I SyntheticInputClock: CASE 0']
class Verify(unittest.TestCase):
    def runlog(self,l):return verify('\n'.join(l))
    def test_pass(self):self.assertEqual(self.runlog(fixture())['samples'],14)
    def test_missing(self):
        with self.assertRaises(ValueError):self.runlog(fixture()[:-1])
    def test_duplicate(self):
        with self.assertRaises(ValueError):self.runlog(fixture()+fixture()[-1:])
    def test_coordinates(self):
        l=fixture();l[2]=l[2].replace('200','201')
        with self.assertRaises(ValueError):self.runlog(l)
    def test_wrong_gesture_clock(self):
        l=fixture();l[2]=l[2].replace('1003','1051')
        with self.assertRaises(ValueError):self.runlog(l)
    def test_wrong_down_time(self):
        l=fixture();l[2]=l[2][:-4]+'1001'
        with self.assertRaises(ValueError):self.runlog(l)
    def test_reorder(self):
        l=fixture();l[2],l[4]=l[4],l[2]
        with self.assertRaises(ValueError):self.runlog(l)
    def test_wrong_case(self):
        with self.assertRaises(ValueError):verify('\n'.join(fixture()),1)
    def test_case_offset(self):
        l=fixture()
        for i in range(14):l[2+2*i]=l[2+2*i].replace(f' {200+i*12} {650-i*20} ',f' {300+i*12} {770-i*20} ')
        l[-1]='I SyntheticInputClock: CASE 3'
        self.assertEqual(verify('\n'.join(l),3)['case_id'],3)
    def test_failed_receiver_samples_reported(self):
        l=fixture();l[2]=l[2].replace('1003','1051')
        r=assess('\n'.join(l))
        self.assertFalse(r['strict_pass']);self.assertEqual(len(r['sample_diagnostics']),14)
        self.assertEqual(r['sample_diagnostics'][0]['receiver_delivery_lag_ms'],51)
        self.assertEqual(r['sample_diagnostics'][0]['event_schedule_lag_ms'],0)
        self.assertFalse(r['physical_output_clock_proven'])
    def test_failed_schedule_samples_reported(self):
        l=fixture();l[1]=l[1].replace('1000','1051');l[2]=l[2].replace('0 1000 1003','0 1051 1054')
        r=assess('\n'.join(l));self.assertFalse(r['strict_pass'])
        self.assertEqual(r['sample_diagnostics'][0]['event_schedule_lag_ms'],51)
        self.assertEqual(r['sample_diagnostics'][0]['receiver_delivery_lag_ms'],3)
    def test_missing_event_diagnostics_bound(self):
        l=fixture();del l[2];r=assess('\n'.join(l))
        self.assertFalse(r['strict_pass']);self.assertEqual(len(r['sample_diagnostics']),14)
        self.assertFalse(r['sample_diagnostics'][-1]['event_present'])
    def test_duplicate_diagnostics_bound(self):
        l=fixture()+fixture();r=assess('\n'.join(l));self.assertFalse(r['strict_pass'])
        self.assertEqual(r['event_count'],28);self.assertEqual(len(r['sample_diagnostics']),14)
    def test_relative_only_diagnostics(self):
        r=assess('\n'.join(fixture()));self.assertTrue(r['strict_pass'])
        self.assertEqual(r['sample_diagnostics'][0]['event_relative_ms'],0)
        self.assertEqual(r['sample_diagnostics'][0]['down_relative_ms'],0)
        self.assertNotIn('event_time',r['sample_diagnostics'][0])
    def test_receiver_mode(self):
        l=fixture();l[-3]='I SyntheticInputClock: MODE unbuffered'
        self.assertTrue(verify('\n'.join(l),0,'unbuffered')['strict_pass'])
        with self.assertRaises(ValueError):verify('\n'.join(l),0,'buffered')
    def test_foreground_ready(self):
        l=fixture();l[-2]='I SyntheticInputClock: READY 40 101'
        with self.assertRaises(ValueError):verify('\n'.join(l))
    def test_focus_loss_reject(self):
        l=fixture()+['I SyntheticInputClock: FOCUS_LOST']
        r=assess('\n'.join(l));self.assertFalse(r['strict_pass'])
        self.assertIn('foreground lost during gesture',r['failure_reasons'])
    def test_extra_resampled_event_reject_even_unbuffered(self):
        l=fixture();l[-3]='I SyntheticInputClock: MODE unbuffered'
        l.insert(7,'I SyntheticInputClock: EVENT 2 1114 1140 230 600 1000')
        r=assess('\n'.join(l),0,'unbuffered');self.assertFalse(r['strict_pass'])
        self.assertEqual(r['event_count'],15)
        self.assertEqual(len(r['receiver_sequence_diagnostics']),15)
        self.assertTrue(any(x['exact_source_indices']==[] for x in r['receiver_sequence_diagnostics']))
    def test_no_physical_promotion(self):self.assertFalse(self.runlog(fixture())['physical_output_clock_proven'])
if __name__=='__main__':unittest.main()
