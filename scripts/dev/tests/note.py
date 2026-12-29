"""Disposable tests of checkpoint, rule, question, conflict and concurrent recovery."""
import concurrent.futures
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tracking_fixture import fixture

with tempfile.TemporaryDirectory() as temporary:
    temp = fixture(Path(temporary))
    guides = [temp/'AGENTS.md', temp/'docs/decisions.md']
    assert not any(p.exists() for p in guides)
    def run(payload, apply=True, ok=True):
        cmd=[sys.executable,'-IB','../scripts/dev/tracking/note.py']+(['--apply'] if apply else [])
        p=subprocess.run(cmd,cwd=temp,input=json.dumps(payload),text=True,capture_output=True,timeout=20)
        assert bool(p.returncode)!=ok,(p.stdout,p.stderr)
        return p.stdout
    state=temp/'docs/state.md'
    index=temp/'docs/follow-up.md'
    case=dict(date="2031-01-01",heading="Overnight progress",evidence="Observation",checkpoint="Latest.")
    before=state.read_bytes()
    assert 'Preview' in run(case,False) and state.read_bytes()==before
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        out=list(pool.map(run,[case]*4))
        assert sum('Already recorded' in s for s in out)==3
    assert state.read_bytes().count(b'Latest checkpoint')==1
    run(dict(case,evidence="Conflict"),ok=False)
    run(dict(case,heading="../invalid"),ok=False)
    run(dict(case,heading="Rule",id="EXAMPLENOTE-12",rule="Use a real check."))
    run(dict(case,heading="Question",id="EXAMPLENOTE-13",open="Check the missing view."))
    run(dict(case,heading="Existing",id="EXAMPLENOTE-13",rule="Do not overwrite."),ok=False)
    assert index.read_text().count("EXAMPLENOTE-13")==2
    assert state.read_bytes().count(b'Latest checkpoint')==1
    assert not any(p.exists() for p in guides)
    assert index.read_text().count("Use a real check.") == 1
    # Simulate termination just after the evidence write. A fresh interpreter recovers the rest.
    import runpy
    module = runpy.run_path(str(temp.parent / "scripts/dev/tracking/note.py"))
    lib = module["c"]
    original = lib.publish
    def interrupt(path, data):
        original(path, data)
        if path.parent.name == "evidence":
            raise KeyboardInterrupt
    lib.publish = interrupt
    interrupted = dict(case, heading="Cut", id="CUT-99", rule="Recorded once")
    try:
        module["save"](interrupted, True)
    except KeyboardInterrupt:
        pass
    finally:
        lib.publish = original
    run(case, ok=False)
    assert "Recovered" in run(interrupted) and "Already" in run(interrupted)
    assert index.read_text().count("CUT-99") == 1
    # Leave an abandoned pre-rename stage as a killed process would.
    import os
    from unittest.mock import patch
    original_replace = os.replace

    def before_rename(source, target):
        if target.parent.name == "evidence":
            assert source.parent == temp / "state/continuity"
            source.with_name(".stage-unfinished").write_bytes(source.read_bytes())
            raise KeyboardInterrupt
        original_replace(source, target)

    again = dict(case, heading="Before rename", id="CUT-98", rule="Retry once")
    with patch.object(os, "replace", before_rename):
        try:
            module["save"](again, True)
        except KeyboardInterrupt:
            pass
    assert "Recovered" in run(again) and index.read_text().count("CUT-98") == 1
    state.write_bytes(state.read_bytes()+b'Drift')
    run(dict(case,heading="Unknown"),ok=False)
    print("PASS preview, parallel replay, collision, path, standing rule, open item, repeat ID, checkpoint and drift")
