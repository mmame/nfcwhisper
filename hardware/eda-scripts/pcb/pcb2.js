const M=39.37007874, o={}; const D=__D__; const mm=(v)=>v*M;
await eda.dmt_EditorControl.openDocument("2554e83787eb222a"); await new Promise(r=>setTimeout(r,2000));
const L=eda.pcb_PrimitiveLine, A=eda.pcb_PrimitiveArc;
o.arcFns=Object.getOwnPropertyNames(Object.getPrototypeOf(A)).join(",");
// alte netzlose Top-Leiterbahnen der Spirale entfernen
const all=await L.getAll();
const old=all.filter(l=>l.getState_Layer()===1 && !l.getState_Net());
if(old.length) await L.delete(old.map(l=>l.getState_PrimitiveId())); o.removed=old.length;
const w=mm(0.5); o.l=0; o.a=0; o.errs=[];
for(const s of D.lines){ const r=await L.create("",1,mm(s[0]),mm(s[1]),mm(s[2]),mm(s[3]),w,false); if(r) o.l++; }
for(const a of D.arcs){ try{ const r=await A.create("",1,mm(a[0]),mm(a[1]),mm(a[2]),mm(a[3]),__SIGN__*a[4],w); if(r) o.a++; }catch(e){ o.errs.push(String(e).slice(0,100)); } }
// Zufuehrung Start -> AE1 (Top)
const st=await L.create("",1,mm(83.3),mm(2.0),mm(88.0),mm(2.0),w,false); o.tail=!!st;
return o;
