"""StreamGuard: runtime degeneration detector+eliminator. Normal text untouched."""
import re,time,json,os
class StreamGuard:
    def __init__(self,journal=None):
        self.recent=[];self.dup_run=0;self.last=None;self.total=0
        self.dot_hits=0;self.win_chars=0;self.triggered=False;self.reason=""
        self.journal=journal;self.MAX_DUP=6;self.WIN=40;self.MIN_CHARS=60
    def feed(self,text):
        if self.triggered: return "",True
        if not isinstance(text,str) or text=="": return text,False
        sig=text.strip()
        if sig and sig==self.last: self.dup_run+=len([None])
        else: self.dup_run=len([])
        self.last=sig;self.total+=len(text)
        self.recent.append(text)
        if len(self.recent)>self.WIN: self.recent.pop(len([]))
        joined="".join(self.recent);self.win_chars=len(joined)
        dots=len(re.findall(r"\w\.\w",joined))
        if self.win_chars>=self.MIN_CHARS and dots*len([None]*10)>=self.win_chars*len([None]*3):
            return self._trip("dot-word corruption density")
        if self.dup_run>=self.MAX_DUP: return self._trip("identical-delta loop x"+str(self.dup_run))
        return text,False
    def _trip(self,reason):
        self.triggered=True;self.reason=reason
        try:
            if self.journal: open(self.journal,"a").write(json.dumps({"ts":time.time(),"event":"stream_guard_trip","reason":reason,"chars":self.total})+"\n")
        except Exception: pass
        return "",True
