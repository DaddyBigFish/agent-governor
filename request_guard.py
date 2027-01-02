"""RequestGuard: autonomous mid-stream loop breaker. Collapses repetitive noop
tool-call history (breaks invariant context), injects circuit-breaker, boosts sampling."""
import json,time,re
class RequestGuard:
    def __init__(self,journal=None):
        self.journal=journal;self.THRESH=4;self.events=[]
    def _sig(self,m):
        tc=m.get("tool_calls") or []
        if tc: return json.dumps([{"n":t.get("function",{}).get("name"),"a":t.get("function",{}).get("arguments")} for t in tc],sort_keys=True)
        return (m.get("content") or "").strip()[:80]
    def detect(self,msgs):
        run=0;last=None;start=None
        for i,m in enumerate(msgs):
            if m.get("role")!="assistant": continue
            s=self._sig(m)
            if s and s==last: run+=1;start=start if start is not None else i-1
            else: run=0;last=s;start=None
            if run>=self.THRESH: return start,i,run
        return None
    def intervene(self,payload):
        msgs=payload.get("messages",[])
        hit=self.detect(msgs)
        if not hit: return payload,False
        a,b,n=hit
        summary={"role":"assistant","content":"[RequestGuard] %d repetitive turns collapsed. Proceed with next distinct action; if done respond text-only."%n}
        payload["messages"]=msgs[:a]+[summary]+msgs[b+1:]
        cb="[AUTONOMOUS CIRCUIT-BREAKER] Repetition loop detected and context collapsed. Break pattern now: take one new distinct action or finish with concise text. Do not restate prior loops."
        sysm=next((m for m in payload["messages"] if m.get("role")=="system"),None)
        if sysm: sysm["content"]=cb+"\n\n"+sysm.get("content","")
        else: payload["messages"].insert(0,{"role":"system","content":cb})
        payload["frequency_penalty"]=0.8;payload["presence_penalty"]=0.6;payload["temperature"]=1.2
        ev={"ts":time.time(),"event":"request_guard_break","collapsed":n}
        self.events.append(ev)
        try:
            if self.journal: open(self.journal,"a").write(json.dumps(ev)+"\n")
        except Exception:pass
        return payload,True
