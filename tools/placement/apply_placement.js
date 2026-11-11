const M=39.37007874, o={}; const P=__P__;
await eda.dmt_EditorControl.openDocument("2554e83787eb222a"); await new Promise(r=>setTimeout(r,1500));
const C=eda.pcb_PrimitiveComponent; const comps=await C.getAll(); let n=0; o.miss=[];
for(const c of comps){
  const d=c.getState_Designator(); const p=P[d]; if(!p){ o.miss.push(d); continue; }
  await C.modify(c.getState_PrimitiveId(),{x:p[0]*M,y:p[1]*M,rotation:p[2]}); n++;
}
o.moved=n;
try{ o.save=await eda.pcb_Document.save(); }catch(e){}
return o;
