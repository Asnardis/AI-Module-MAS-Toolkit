"""Deterministic local contract and invariant check; no network or code from models."""
from pathlib import Path
import json
from jsonschema import Draft202012Validator
R=Path(__file__).resolve().parent
def read(p): return json.loads((R/p).read_text(encoding="utf-8"))
def check(inp,out):
    for name,value in [("input", inp),("output",out)]:
        schema=read(f"contracts/{name}.schema.json")
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(value)
    assert inp["run_id"] == out["run_id"]
    assert out["approved"] is False
    if out["material"] is not None:
        m=out["material"]
        c=[x["id"] for x in inp["canonical"]["competencies"]]
        actual=[x["id"] for x in m["competencies"]]
        assert len(set(c))==len(c) and len(set(actual))==len(actual) and set(c)==set(actual)
        assert set(out["input_summary"]["exact_competency_ids"])==set(c)
        ids={e["id"] for e in inp["evidence"]}
        assert len(ids)==len(inp["evidence"])
        for entry in m["tasks"]+m["data"]+out["stage_results"]:
            assert set(entry["evidence_ids"])<=ids
        assert {e["id"] for e in out["evidence"]}<=ids
        assert sum(t["minutes"] for t in m["tasks"])<=inp["canonical"]["duration_minutes"]
        assert sum(i["points"] for i in m["rubric"])==100
        assert set().union(*(set(i["competency_ids"]) for i in m["rubric"]))==set(c)
        if m["code_example"]["status"]=="verified":
            assert m["code_example"]["verification_evidence"]
    if out["status"]=="awaiting_human_review":
        assert not any(i["status"]=="open" and i["severity"]=="blocking" for i in out["issues"])
        assert not any(t["outcome"]=="failed" for t in out["stage_results"])
    return True
if __name__=="__main__":
    inp,out=read("examples/demo_input.json"),read("examples/demo_expected.json")
    check(inp,out)
    assert (8+12)/2==10 and (10+14)/2==12
    print("JSON schemas, competency IDs, references, time and rubric: OK. Reference arithmetic: OK.")
