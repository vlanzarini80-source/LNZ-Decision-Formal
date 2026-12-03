import unittest
from copy import deepcopy
from plan import validate_plan, ready_nodes, digest

class PlanTests(unittest.TestCase):
    def setUp(self):
        self.target = "(n : Nat) : n = n"
        self.plan = {"target": self.target, "strategy": "synthetic",
                     "lemmas": [
                         {"id": "lnz_aux_1", "statement": ": True", "dependencies": []},
                         {"id": "lnz_aux_2", "statement": ": 0 = 0", "dependencies": ["lnz_aux_1"]}]}
    def evidence(self, i):
        return {"planHash": digest(self.plan), "nodeHash": digest(self.plan["lemmas"][i]), "status": "ACCEPTED"}
    def test_dependency(self):
        self.assertEqual(ready_nodes(self.plan, self.target, {})["ready"], ["lnz_aux_1"])
        self.assertEqual(ready_nodes(self.plan, self.target, {"lnz_aux_1": self.evidence(0)})["ready"], ["lnz_aux_2"])
    def test_composition(self):
        self.assertTrue(ready_nodes(self.plan, self.target, {"lnz_aux_1": self.evidence(0), "lnz_aux_2": self.evidence(1)})["compositionReady"])
    def test_unverified_dependency(self):
        self.assertFalse(ready_nodes(self.plan, self.target, {"lnz_aux_2": self.evidence(1)})["compositionReady"])
    def test_wrong_target(self):
        with self.assertRaisesRegex(ValueError, "TARGET_CHANGED"):
            validate_plan(self.plan, ": False")
    def test_cycle(self):
        p = deepcopy(self.plan)
        p["lemmas"][0]["dependencies"] = ["lnz_aux_2"]
        with self.assertRaisesRegex(ValueError, "DEPENDENCY_ORDER"):
            validate_plan(p, self.target)
    def test_target_copy(self):
        p = deepcopy(self.plan)
        p["lemmas"][0]["statement"] = self.target
        with self.assertRaisesRegex(ValueError, "TARGET_AS_LEMMA"):
            validate_plan(p, self.target)
    def test_rejected(self):
        e = self.evidence(0)
        e["status"] = "REJECTED"
        with self.assertRaisesRegex(ValueError, "EVIDENCE_MISMATCH"):
            ready_nodes(self.plan, self.target, {"lnz_aux_1": e})
    def test_changed_node(self):
        e = self.evidence(0)
        self.plan["lemmas"][0]["statement"] = ": False"
        with self.assertRaisesRegex(ValueError, "EVIDENCE_MISMATCH"):
            ready_nodes(self.plan, self.target, {"lnz_aux_1": e})

if __name__ == "__main__":
    unittest.main()
