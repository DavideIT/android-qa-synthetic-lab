import unittest
from verify import verify
def fixture():
    lines=['START 1000']
    for i in range(14):
        t=1000+round(i*700/13)
        lines += [f'SEND {i} {t}',f'EVENT {0 if i==0 else 1 if i==13 else 2} {t} {t+3} {200+i*12} {650-i*20} 1000']
    return ['I SyntheticInputClock: '+l for l in lines]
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
    def test_no_physical_promotion(self):self.assertFalse(self.runlog(fixture())['physical_output_clock_proven'])
if __name__=='__main__':unittest.main()
