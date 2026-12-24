import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from ov_handoff import check, digest, make_record, load_json

class CheckerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "artifact.txt"
        self.path.write_bytes(b"example\r\n")
        self.r = make_record(self.path, "demo", "v1", "review only", ["a", "b"], "review", "synthetic")

    def vote(self, reviewer, decision="confirm", **changes):
        v = {k: self.r[k] for k in ("task", "version", "scope", "mode")}
        v.update(id=reviewer, reviewer=reviewer, decision=decision, reason="checked",
                 artifact=copy.deepcopy(self.r["artifact"]) if decision=="confirm" else None)
        v.update(changes)
        self.r["reviews"].append(v)

    def state(self):
        result = check(self.r, self.path)
        self.assertFalse(result["execution_allowed"])
        self.assertFalse(result["identity_verified"])
        return result["status"]

    def test_missing(self):
        self.path.unlink()
        self.assertEqual(self.state(), "BLOCKED")

    def test_newline_mismatch(self):
        self.path.write_bytes(b"example\n")
        self.assertEqual(self.state(), "MISMATCH")

    def test_no_reviews(self):
        self.assertEqual(self.state(), "PENDING")

    def test_complete(self):
        self.vote("a"); self.vote("b")
        self.assertEqual(self.state(), "SYNTHETIC_REVIEW_COMPLETE")

    def test_observed_only_advisory(self):
        self.r["mode"]="observed"
        self.vote("a"); self.vote("b")
        self.assertEqual(self.state(), "REVIEW_RECORDS_COMPLETE")

    def test_object(self):
        self.vote("a","object"); self.vote("b")
        self.assertEqual(self.state(),"OBJECTED")

    def test_blocked(self):
        self.vote("a","blocked"); self.vote("b")
        self.assertEqual(self.state(),"PENDING")

    def test_repeat(self):
        self.vote("a"); self.vote("a"); self.vote("a",id="new")
        self.assertEqual(self.state(),"PENDING")
        self.vote("b")
        self.assertEqual(self.state(),"SYNTHETIC_REVIEW_COMPLETE")

    def test_id_collision(self):
        self.vote("a"); self.vote("b",id="a")
        self.assertEqual(self.state(),"CONFLICT")

    def test_reviewer_conflict(self):
        self.vote("a"); self.vote("a","object",id="new")
        self.assertEqual(self.state(),"CONFLICT")

    def test_wrong_version(self):
        self.vote("a",version="v2")
        self.assertEqual(self.state(),"CONFLICT")

    def test_wrong_scope(self):
        self.vote("a",scope="deploy")
        self.assertEqual(self.state(),"CONFLICT")

    def test_mixed_mode(self):
        self.vote("a",mode="observed")
        self.assertEqual(self.state(),"CONFLICT")

    def test_wrong_bytes(self):
        self.vote("a",artifact={"bytes":0,"sha256":"0"*64})
        self.assertEqual(self.state(),"CONFLICT")

    def test_unknown_reviewer(self):
        self.vote("c")
        self.assertEqual(self.state(),"CONFLICT")

    def test_bad_roster(self):
        self.r["reviewers"]=["a","a"]
        with self.assertRaises(ValueError): self.state()

    def test_duplicate_json_key(self):
        p = Path(self.tmp.name)/"record.json"
        p.write_text('{"scope":"read","scope":"write"}')
        with self.assertRaises(ValueError): load_json(p)

    def test_cli(self):
        p=Path(self.tmp.name)/"record.json"
        self.vote("a"); self.vote("b")
        p.write_text(json.dumps(self.r))
        script=Path(__file__).with_name("ov_handoff.py")
        proc=subprocess.run([sys.executable,str(script),"check",str(p),str(self.path)],capture_output=True,text=True)
        self.assertEqual(proc.returncode,0)
        self.assertEqual(json.loads(proc.stdout)["status"],"SYNTHETIC_REVIEW_COMPLETE")
        self.path.write_bytes(b"changed")
        proc=subprocess.run([sys.executable,str(script),"check",str(p),str(self.path)],capture_output=True,text=True)
        self.assertEqual(proc.returncode,1)
        self.assertEqual(json.loads(proc.stdout)["status"], "MISMATCH")
        
if __name__=="__main__":
    unittest.main()
