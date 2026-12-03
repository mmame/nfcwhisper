const o={};
const S=eda.sch_PrimitiveComponent, W=eda.sch_PrimitiveWire;
const map={"4":"+3V3","2":"GND","1":"+3V3","3":"OSC_OUT"};
const all=await S.getAll();
const y1=all.find(c=>c.getState_Designator()==="Y1");
const pins=await S.getAllPinsByPrimitiveId(y1.getState_PrimitiveId());
let n=0;
for(const p of pins){
  const net=map[p.getState_PinNumber()]; if(!net) continue;
  const x=p.getState_X(), y=p.getState_Y(), r=((p.getState_Rotation()%360)+360)%360;
  const x2 = r===180? x-20 : (r===0? x+20 : x); const y2 = r===90? y+20 : (r===270? y-20 : y);
  const w=await W.create([x,y,x2,y2],net); if(w) n++;
}
o.wires=n;
try{ o.save=await eda.sch_Document.save(); }catch(e){ o.err=String(e).slice(0,100); }
const ws=await W.getAll(); const nets={}; for(const w of ws){ const k=w.getState_Net(); nets[k]=(nets[k]||0)+1; }
o.nNets=Object.keys(nets).length; o.nWires=ws.length; o.nComp=(await S.getAll()).length;
return o;
