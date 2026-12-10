import unittest
from semantic import rank, choose, outcome, POOL
class Test(unittest.TestCase):
 def test_arithmetic(self):
  s=dict(heads=['Nat','HAdd.hAdd'],target='Eq',hypHeads=['Eq']);self.assertEqual(choose(s,[]),'omega')
 def test_logic(self):
  s=dict(heads=[],target='And',hypHeads=[]);self.assertEqual(choose(s,[]),'constructor');self.assertEqual(set(rank(s)),set(POOL))
 def test_retry(self):
  s=dict(heads=[],target='Eq',hypHeads=[]);self.assertEqual(choose(s,['rfl']),'simp')
 def test_warnings(self):
  self.assertEqual(outcome({'env':1,'messages':[{'severity':'warning'}]}),'warning_only');self.assertEqual(outcome({'env':1,'sorries':[{}]}),'sorry');self.assertEqual(outcome({'env':1,'messages':[{'severity':'error'}]}),'error')
if __name__=='__main__':unittest.main()
