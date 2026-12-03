const o={};
const S=eda.sch_PrimitiveComponent, W=eda.sch_PrimitiveWire;
const map={
 USB1:{"A1B12":"GND","B1A12":"GND","A4B9":"VBUS_RAW","B4A9":"VBUS_RAW","A5":"CC1","B5":"CC2","A6":"USB_DP","B6":"USB_DP","A7":"USB_DM","B7":"USB_DM","13":"GND","14":"GND"},
 D1:{"1":"USB_DP","6":"USB_DP","3":"USB_DM","4":"USB_DM","2":"GND","5":"VBUS"},
 R1:{"1":"CC1","2":"GND"}, R2:{"1":"CC2","2":"GND"},
 R3:{"1":"USB_DP","2":"RP_DP"}, R4:{"1":"USB_DM","2":"RP_DM"},
 F1:{"1":"VBUS_RAW","2":"F1_OUT"}, L1:{"1":"F1_OUT","2":"VBUS"},
 U1:{"1":"GND","3":"VBUS","2":"+3V3","4":"+3V3"},
 U2:{"1":"GND","3":"+3V3","2":"+1V2","4":"+1V2"},
 C1:{"1":"VBUS","2":"GND"}, C4:{"1":"VBUS","2":"GND"},
 C2:{"1":"+3V3","2":"GND"}, C5:{"1":"+3V3","2":"GND"},
 C3:{"1":"+1V2","2":"GND"}, C6:{"1":"+1V2","2":"GND"},
};
const all=await S.getAll();
o.des=all.map(c=>c.getState_Designator()).join(",");
const L=20; let n=0; const errs=[];
for(const c of all){
  const d=c.getState_Designator(); const m=map[d]; if(!m) continue;
  const pins=await S.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
  for(const p of pins){
    const net=m[p.getState_PinNumber()]; if(!net) continue;
    const x=p.getState_X(), y=p.getState_Y(), r=((p.getState_Rotation()%360)+360)%360;
    let x2=x,y2=y;
    if(r===180) x2=x-L; else if(r===0) x2=x+L; else if(r===90) y2=y+L; else y2=y-L;
    try{ const w=await W.create([x,y,x2,y2],net); if(w) n++; else errs.push(d+p.getState_PinNumber()); }catch(e){ errs.push(d+p.getState_PinNumber()+":"+String(e).slice(0,50)); }
  }
}
o.wires=n; o.errs=errs;
return o;
