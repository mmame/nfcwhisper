const M=39.37007874, o={};
const pts=__PTS__;
await eda.dmt_EditorControl.openDocument("2554e83787eb222a"); await new Promise(r=>setTimeout(r,2500));
// 1) Lagen: 4 Kupferlagen
try{ o.layers=await eda.pcb_Layer.setTheNumberOfCopperLayers(4); }catch(e){ o.layersErr=String(e).slice(0,150); }
try{ o.nCu=await eda.pcb_Layer.getTheNumberOfCopperLayers(); }catch(e){}
// 2) alten Umriss entfernen
const pl=await eda.pcb_PrimitivePolyline.getAll();
const old=pl.filter(p=>p.getState_Layer()===11); if(old.length) await eda.pcb_PrimitivePolyline.delete(old.map(p=>p.getState_PrimitiveId())); o.oldOutline=old.length;
// 3) Umriss 171.2 x 54, Ecken R=3.18 (ID-1)
const L=171.2,H=54,R=3.18;
const mm=(v)=>v*M;
let poly;
try{
  poly=eda.pcb_MathPolygon.createPolygon([mm(R),0,'L',mm(L-R),0,'ARC',90,mm(L),mm(R),'L',mm(L),mm(H-R),'ARC',90,mm(L-R),mm(H),'L',mm(R),mm(H),'ARC',90,0,mm(H-R),'L',0,mm(R),'ARC',90,mm(R),0]);
  const ol=await eda.pcb_PrimitivePolyline.create("",11,poly,10,false); o.outline=!!ol;
}catch(e){ o.outlineErr=String(e).slice(0,200); }
// 4) Spirale auf Top (Layer 1), Breite 0.5 mm
const w=mm(0.5); o.segs=0;
for(let i=0;i+1<pts.length;i++){
  const a=pts[i], b=pts[i+1];
  const ln=await eda.pcb_PrimitiveLine.create("",1,mm(a[0]),mm(a[1]),mm(b[0]),mm(b[1]),w,false); if(ln) o.segs++;
}
// 5) Via am inneren Ende (Net GND) und Rueckleitung auf Bottom (Layer 2)
const end=pts[pts.length-1];
try{ const v=await eda.pcb_PrimitiveVia.create("GND",mm(end[0]),mm(end[1]),mm(0.3),mm(0.6)); o.via=!!v; }catch(e){ o.viaErr=String(e).slice(0,150); }
const rt=await eda.pcb_PrimitiveLine.create("GND",2,mm(end[0]),mm(end[1]),mm(88.0),mm(end[1]),w,false); o.ret=!!rt;
// 6) Zufuhr Spulenstart -> AE1 (Top)
const st=pts[0];
const tr=await eda.pcb_PrimitiveLine.create("",1,mm(st[0]),mm(st[1]),mm(88.0),mm(st[1]),w,false); o.start=!!tr;
return o;
