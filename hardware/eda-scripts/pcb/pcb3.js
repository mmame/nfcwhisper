const M=39.37007874, o={}; const mm=(v)=>v*M;
await eda.dmt_EditorControl.openDocument("2554e83787eb222a"); await new Promise(r=>setTimeout(r,2000));
const C=eda.pcb_PrimitiveComponent;
const comps=await C.getAll();
const sw1=comps.find(c=>c.getState_Designator()==="SW1"); if(sw1){ await C.delete([sw1.getState_PrimitiveId()]); o.sw1=true; }
const get=(d)=>comps.find(c=>c.getState_Designator()===d);
for(const [d,x,y] of [["AE1",88.0,2.0],["AE2",88.0,49.3]]){
  const c=get(d); await C.modify(c.getState_PrimitiveId(),{x:mm(x),y:mm(y),rotation:0});
  const pads=await C.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
  o[d]=pads.map(p=>[p.getState_PadNumber(),p.getState_Net(),+(p.getState_X()/M).toFixed(2),+(p.getState_Y()/M).toFixed(2)]);
}
// Hinweistext auf Top-Silkscreen (Layer 3)
try{ const S=eda.pcb_PrimitiveString; 
 await S.create(3,mm(30),mm(27),"PCB COIL - NO COPPER / NO PARTS / NO PLANES (all layers)",'Arial',mm(1.2),8,5,0,false,false,false); o.txt=true; }catch(e){ o.txtErr=String(e).slice(0,100); }
o.nComp=(await C.getAll()).length;
return o;
