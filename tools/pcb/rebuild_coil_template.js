const M=39.37007874, o={}; const D=__D__; const mm=v=>v*M;
await eda.dmt_EditorControl.openDocument("2554e83787eb222a"); await new Promise(r=>setTimeout(r,2000));
const L=eda.pcb_PrimitiveLine, A=eda.pcb_PrimitiveArc, V=eda.pcb_PrimitiveVia, C=eda.pcb_PrimitiveComponent;
// alte Spirale, Via und Rueckleitung entfernen
const ls=await L.getAll(); const as=await A.getAll(); const vs=await V.getAll();
const delL=ls.filter(l=>(l.getState_Layer()===1&&!l.getState_Net())||(l.getState_Layer()===2&&l.getState_Net()==="GND"));
const delA=as.filter(a=>a.getState_Layer()===1&&!a.getState_Net());
const delV=vs.filter(v=>v.getState_Net()==="GND");
if(delL.length) await L.delete(delL.map(x=>x.getState_PrimitiveId()));
if(delA.length) await A.delete(delA.map(x=>x.getState_PrimitiveId()));
if(delV.length) await V.delete(delV.map(x=>x.getState_PrimitiveId()));
o.removed=[delL.length,delA.length,delV.length];
// neue Spirale
const w=mm(0.5); o.l=0;o.a=0;
for(const s of D.lines){ if(await L.create("",1,mm(s[0]),mm(s[1]),mm(s[2]),mm(s[3]),w,false)) o.l++; }
for(const a of D.arcs){ if(await A.create("",1,mm(a[0]),mm(a[1]),mm(a[2]),mm(a[3]),a[4],w)) o.a++; }
// Zuleitung Start -> AE1 (28.0), enges Paar mit Rueckleitung (25.0)
const st=D.start, en=D.end;
for(const [x1,y1,x2,y2] of [[st[0],st[1],84.8,27.0],[84.8,27.0,85.8,28.0],[85.8,28.0,88.0,28.0]]) await L.create("",1,mm(x1),mm(y1),mm(x2),mm(y2),w,false);
// Via am Ende und Rueckleitung auf Bottom
o.via=!!(await V.create("GND",mm(en[0]),mm(en[1]),mm(0.3),mm(0.6)));
await L.create("GND",2,mm(en[0]),mm(en[1]),mm(en[0]),mm(25.0),w,false);
await L.create("GND",2,mm(en[0]),mm(25.0),mm(88.0),mm(25.0),w,false);
// Anschlusspads
const comps=await C.getAll();
for(const [d,x,y] of [["AE1",88.0,28.0],["AE2",88.0,25.0]]){ const c=comps.find(k=>k.getState_Designator()===d); await C.modify(c.getState_PrimitiveId(),{x:mm(x),y:mm(y),rotation:0}); }
try{ o.save=await eda.pcb_Document.save(); }catch(e){}
const d=await eda.pcb_Drc.check(true,false,true);
o.drc=d.map(g=>[g.name,g.count]);
const cl=d.find(x=>x.name==="Clearance Error"); o.clear=[];
if(cl) for(const sub of cl.list) for(const e of sub.list) o.clear.push(e.errorObjType+" | "+(e.obj1&&e.obj1.typeName)+" "+(e.obj2&&e.obj2.suffix)+" "+(e.explanation&&e.explanation.param&&e.explanation.param.minDistance));
return o;
