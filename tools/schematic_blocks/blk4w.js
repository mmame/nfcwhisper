const o={};
const S=eda.sch_PrimitiveComponent, W=eda.sch_PrimitiveWire;
const map={
 U6:{"1":"GND","2":"+3V3","3":"ADC_D0","4":"ADC_D1","5":"ADC_D2","6":"ADC_D3","7":"ADC_D4","8":"ADC_D5","9":"ADC_D6","10":"ADC_D7","11":"ADC_D8","12":"ADC_D9",
  "13":"ADC_OTR","14":"GND","15":"ADC_CLK","16":"GND","17":"GND","18":"ADC_VREF","19":"GND","21":"VMID","22":"ADC_REFTF","23":"VMID","24":"ADC_REFBF","25":"VMID","26":"ADC_VREF","27":"ADC_AIN","28":"+3V3"},
 U7:{"8":"+3V3","4":"GND","3":"OPA_INP","2":"OPA_INN","1":"OPA_OUT","5":"VMID_D","6":"VMID","7":"VMID"},
 R16:{"1":"+3V3","2":"VMID_D"}, R17:{"1":"VMID_D","2":"GND"},
 R18:{"1":"OPA_INP","2":"VMID"}, R19:{"1":"OPA_INN","2":"VMID"}, R20:{"1":"OPA_OUT","2":"OPA_INN"}, R21:{"1":"OPA_OUT","2":"ADC_AIN"},
 C30:{"1":"DET_OUT","2":"OPA_INP"},
 C31:{"1":"+3V3","2":"GND"},C32:{"1":"+3V3","2":"GND"},C33:{"1":"+3V3","2":"GND"},
 C34:{"1":"ADC_VREF","2":"GND"},C35:{"1":"ADC_VREF","2":"GND"},
 C36:{"1":"ADC_REFTF","2":"GND"},C37:{"1":"ADC_REFBF","2":"GND"},C38:{"1":"ADC_REFTF","2":"ADC_REFBF"},C39:{"1":"ADC_REFTF","2":"ADC_REFBF"},
 C40:{"1":"VMID_D","2":"GND"},C41:{"1":"VMID","2":"GND"},C42:{"1":"+3V3","2":"GND"},
};
const all=await S.getAll(); let n=0; const errs=[];
for(const c of all){
  const d=c.getState_Designator(); const m=map[d]; if(!m) continue;
  const pins=await S.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
  for(const p of pins){
    const net=m[p.getState_PinNumber()]; if(!net) continue;
    const x=p.getState_X(), y=p.getState_Y(), r=((p.getState_Rotation()%360)+360)%360;
    let x2=x,y2=y; if(r===180) x2=x-20; else if(r===0) x2=x+20; else if(r===90) y2=y+20; else y2=y-20;
    try{ const w=await W.create([x,y,x2,y2],net); if(w) n++; else errs.push(d+p.getState_PinNumber()); }catch(e){ errs.push(d+p.getState_PinNumber()+":"+String(e).slice(0,50)); }
  }
}
o.wires=n; o.errs=errs;
try{ o.save=await eda.sch_Document.save(); }catch(e){ o.saveErr=String(e).slice(0,80); }
return o;
