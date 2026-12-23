"""Offline API-only budget regression checks. Run with Vibe's Python."""
import contextlib, io, json, sys, tempfile
from pathlib import Path
from unittest.mock import patch
from datetime import timedelta
sys.path.insert(0, str(Path(__file__).resolve().parent))
import status as s

now = s.NOW
good = dict(at=now.isoformat(), api_reset_at=(now+timedelta(days=1)).isoformat(),
            api_budget_usd=15, api_used_usd=4, payg=False, vibe_payg=False)
assert s.api_available(good, now)
for change in [dict(payg=True), dict(vibe_payg=True), dict(api_reset_at=now.isoformat()),
               dict(api_used_usd=14.5), dict(api_used_usd=-1), dict(api_budget_usd=None),
               dict(at=(now-timedelta(minutes=21)).isoformat())]:
    assert not s.api_available({**good, **change}, now)
async def budget():
    return dict(payg_enabled=False, vibe_payg_enabled=False), dict(vibe_budget=dict(initial_budget=150,usage_percentage=100))
with tempfile.TemporaryDirectory() as d:
    s.LOG=Path(d)/'test'
    s.budget=budget
    s.sessions=lambda t: []
    s.manage_slots=lambda **k: dict(live=0,reserved=0,available=6)
    s.reset_vibe_default_model=lambda: (None,'test')
    sys.modules['quota_policy']=None
    for raw in [None,'{','null','{}',json.dumps(good)]:
        if raw: (Path(d)/'mistral-dashboard-allowance.json').write_text(raw)
        for args in [[],['--api-only']]:
            with patch.object(sys,'argv',['status.py',*args]),contextlib.redirect_stdout(io.StringIO()) as out:
                s.main()
            assert ('Verdict: OK' if args and raw==json.dumps(good) else 'Verdict: STOP') in out.getvalue()
print('18 budget checks passed')
