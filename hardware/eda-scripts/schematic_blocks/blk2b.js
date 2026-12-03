const lib="0819f05c4eef4c71ace90d822a990e87", o={};
const S=eda.sch_PrimitiveComponent, W=eda.sch_PrimitiveWire;
// SWD-Header suchen
let hdr=null;
for(const q of ["PZ254V-11-03P","2.54mm 1x3 male pin header"]){
  try{ const r=await eda.lib_Device.search(q,undefined,undefined,undefined,10,1); o["s:"+q]=(r||[]).slice(0,6).map(d=>(d.supplierId||'')+" "+d.name);
       const h=(r||[]).find(d=>/03P|1x3|3P/i.test(d.name||"")); if(h&&!hdr) hdr=h; }catch(e){ o["e:"+q]=String(e).slice(0,100); }
}
const X0=-1500, Y0=500;
const ids={};
if(hdr){ const c=await S.create({uuid:hdr.uuid,libraryUuid:hdr.libraryUuid||lib},X0+800,Y0-300); ids.J1=c.getState_PrimitiveId(); await S.modify(ids.J1,{designator:"J1"}); o.hdr=hdr.name+" "+(hdr.supplierId||""); }
const map={
 X1:{"1":"XIN","3":"XTAL_B","2":"GND","4":"GND"},
 SW1:{"1":"RUN","3":"RUN","2":"GND","4":"GND"},
 SW2:{"1":"BOOT_SW","3":"BOOT_SW","2":"GND","4":"GND"},
 D2:{"1":"LED_A","2":"GND"},
 J1:{"1":"GND","2":"SWCLK","3":"SWDIO"},
};
const all=await S.getAll(); let n=0; const errs=[];
for(const c of all){
  const d=c.getState_Designator(); const m=map[d]; if(!m) continue;
  const pins=await S.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
  if(d==="J1") o.j1pins=pins.map(p=>p.getState_PinNumber()+":"+p.getState_PinName()).join(" ");
  for(const p of pins){
    const net=m[p.getState_PinNumber()]; if(!net) continue;
    const x=p.getState_X(), y=p.getState_Y(), r=((p.getState_Rotation()%360)+360)%360;
    let x2=x,y2=y; if(r===180) x2=x-20; else if(r===0) x2=x+20; else if(r===90) y2=y+20; else y2=y-20;
    try{ const w=await W.create([x,y,x2,y2],net); if(w) n++; else errs.push(d+p.getState_PinNumber()); }catch(e){ errs.push(d+p.getState_PinNumber()+":"+String(e).slice(0,50)); }
  }
}
o.wires=n; o.errs=errs;
try{ o.save=await eda.sch_Document.save(); }catch(e){ o.saveErr=String(e).slice(0,100); }
return o;
