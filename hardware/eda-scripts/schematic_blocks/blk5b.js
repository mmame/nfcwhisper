const o={};
const S=eda.sch_PrimitiveComponent, W=eda.sch_PrimitiveWire;
const all=await S.getAll();
const j3=all.find(c=>c.getState_Designator()==="J3");
const pins=await S.getAllPinsByPrimitiveId(j3.getState_PrimitiveId());
const m={"1":"GND","2":"UFL_SIG","3":"GND"}; let n=0;
for(const p of pins){
  const x=p.getState_X(), y=p.getState_Y(), r=((p.getState_Rotation()%360)+360)%360;
  let x2=x,y2=y; if(r===180) x2=x-20; else if(r===0) x2=x+20; else if(r===90) y2=y+20; else y2=y-20;
  const w=await W.create([x,y,x2,y2],m[p.getState_PinNumber()]); if(w) n++;
}
o.wires=n;
try{ o.save=await eda.sch_Document.save(); }catch(e){ o.err=String(e).slice(0,100); }
o.nComp=(await S.getAll()).length; o.nWires=(await W.getAll()).length;
return o;
