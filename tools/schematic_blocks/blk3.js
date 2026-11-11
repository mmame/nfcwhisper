const lib="0819f05c4eef4c71ace90d822a990e87", o={};
const S=eda.sch_PrimitiveComponent, W=eda.sch_PrimitiveWire;
const ex=await eda.lib_Device.getByLcscIds(["C295517","C25900","C11702","C14709"]);
const L={}; for(const d of (ex||[])){ if(d) L[d.supplierId||d.lcscId]=d; }
const osc=L["C295517"]; o.osc=osc?osc.uuid:null;
let hdr=null;
try{ const r=await eda.lib_Device.search("PZ254V-11-06P",undefined,undefined,undefined,10,1);
  o.hdrs=(r||[]).slice(0,5).map(d=>(d.supplierId||'')+" "+d.name);
  hdr=(r||[]).find(d=>/06P/i.test(d.name||"")); }catch(e){ o.hdrErr=String(e).slice(0,100); }
const U={fp:"f91196f59f73403c919ee651e7c77b82",c100:"2eaf9ba597d94b93917d2b625402739a",c4u7:"15e034b4cdd64e4292f01bb80f418a78",
 r22:"3bf6f236add6445fbdc63ff29bb51d0e",r1k:L["C11702"].uuid,r4k7:L["C25900"].uuid,fb:L["C14709"].uuid};
const X0=200, Y0=1000;
const parts=[["U5",U.fp,0,0],["R10",U.r22,400,200],["R11",U.r1k,400,100],["R12",U.r1k,400,0],
 ["R13",U.r4k7,550,200],["R14",U.r4k7,550,100],["R15",U.r4k7,550,0],["L2",U.fb,550,-150]];
const pl=parts.map(p=>[...p,lib]);
if(osc) pl.push(["Y1",osc.uuid,400,-150,osc.libraryUuid||lib]);
if(hdr) pl.push(["J2",hdr.uuid,400,-300,hdr.libraryUuid||lib]);
for(let i=0;i<5;i++) pl.push(["C"+(22+i),U.c100,i*100,-300,lib]);   // C22..C26 je Versorgungspin, C27 -> Osc
pl.push(["C27",U.c100,500,-300,lib],["C28",U.c4u7,600,-300,lib]);
const ids={};
for(const [des,uuid,dx,dy,l] of pl){
  const c=await S.create({uuid,libraryUuid:l},X0+dx,Y0+dy);
  ids[des]=c.getState_PrimitiveId(); await S.modify(ids[des],{designator:des});
}
const map={
 U5:{"1":"+3V3","25":"+3V3","36":"+3V3","12":"+1V2_F","37":"+1V2_F","2":"GND","26":"GND","49":"GND",
  "20":"ADC_D0","13":"ADC_D1","9":"ADC_D2","10":"ADC_D3","11":"ADC_D4","34":"ADC_D5","16":"ADC_D6","17":"ADC_D7","18":"ADC_D8","23":"ADC_D9",
  "21":"ADC_CLK","32":"ADC_OTR",
  "41":"FPGA_CS","40":"FPGA_SCK","39":"FPGA_MOSI","38":"FPGA_MISO","35":"FPGA_IRQ",
  "4":"FPGA_TMS","3":"FPGA_TCK","5":"FPGA_TDI","7":"FPGA_TDO","48":"FPGA_RECONFIG_N","46":"FPGA_DONE","45":"FPGA_READY",
  "43":"MODE0","42":"MODE1","47":"CLK_13M56"},
 R10:{"1":"OSC_OUT","2":"CLK_13M56"},
 R11:{"1":"MODE0","2":"GND"}, R12:{"1":"MODE1","2":"GND"},
 R13:{"1":"+3V3","2":"FPGA_READY"}, R14:{"1":"+3V3","2":"FPGA_RECONFIG_N"}, R15:{"1":"+3V3","2":"FPGA_DONE"},
 L2:{"1":"+1V2","2":"+1V2_F"},
 J2:{"1":"+3V3","2":"FPGA_TMS","3":"FPGA_TCK","4":"FPGA_TDI","5":"FPGA_TDO","6":"GND"},
 C22:{"1":"+3V3","2":"GND"},C23:{"1":"+3V3","2":"GND"},C24:{"1":"+3V3","2":"GND"},
 C25:{"1":"+1V2_F","2":"GND"},C26:{"1":"+1V2_F","2":"GND"},
 C27:{"1":"+3V3","2":"GND"},C28:{"1":"+1V2_F","2":"GND"},
};
let n=0; const errs=[]; o.pins={};
for(const des of Object.keys(ids)){
  const pins=await S.getAllPinsByPrimitiveId(ids[des]);
  if(des==="Y1"||des==="J2") o.pins[des]=pins.map(p=>p.getState_PinNumber()+":"+p.getState_PinName()+"@"+p.getState_X()+","+p.getState_Y()+"/"+p.getState_Rotation()).join(" ");
  const m=map[des]; if(!m) continue;
  for(const p of pins){
    const net=m[p.getState_PinNumber()]; if(!net) continue;
    const x=p.getState_X(), y=p.getState_Y(), r=((p.getState_Rotation()%360)+360)%360;
    let x2=x,y2=y; if(r===180) x2=x-20; else if(r===0) x2=x+20; else if(r===90) y2=y+20; else y2=y-20;
    try{ const w=await W.create([x,y,x2,y2],net); if(w) n++; else errs.push(des+p.getState_PinNumber()); }catch(e){ errs.push(des+p.getState_PinNumber()+":"+String(e).slice(0,50)); }
  }
}
o.wires=n; o.errs=errs;
return o;
