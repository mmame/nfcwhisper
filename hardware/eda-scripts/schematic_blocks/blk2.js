const lib="0819f05c4eef4c71ace90d822a990e87", o={};
const S=eda.sch_PrimitiveComponent, W=eda.sch_PrimitiveWire;
const ex=await eda.lib_Device.getByLcscIds(["C11702","C25104","C2290","C318884","C9002"]);
const L={}; for(const d of ex){ if(d) L[d.supplierId||d.lcscId]=d.uuid; }
o.L=L;
const U={rp:"88b1c95c0db24581afa4abe322d74d5d",fl:"28cf7094ac534da8bf471f29ebd34b3c",
 c100:"2eaf9ba597d94b93917d2b625402739a",c1u:"115c3169541a48b3ba9c88523dfbcdee",c15p:"5a5ba8db3efe4a4faf8328cf031b538f",
 r1k:L["C11702"],r10k:"ffb8c4ed7d7244bc918e37313d4ca373",r330:L["C25104"],led:L["C2290"],sw:L["C318884"],xt:L["C9002"]};
const X0=-1500, Y0=500;
const parts=[
 ["U3",U.rp,0,0],["U4",U.fl,600,0],["X1",U.xt,0,-300],["SW1",U.sw,150,-300],["SW2",U.sw,300,-300],
 ["D2",U.led,450,-300],["R5",U.r1k,0,-420],["R6",U.r10k,150,-420],["R7",U.r1k,300,-420],["R8",U.r10k,450,-420],["R9",U.r330,600,-420],
 ["C7",U.c15p,0,-520],["C8",U.c15p,100,-520],
];
for(let i=0;i<10;i++) parts.push(["C"+(9+i),U.c100,i*100,-620]);
parts.push(["C19",U.c1u,1000,-620],["C20",U.c1u,1100,-620],["C21",U.c100,1200,-620]);
const ids={};
for(const [des,uuid,dx,dy] of parts){
  const c=await S.create({uuid,libraryUuid:lib},X0+dx,Y0+dy);
  const id=c.getState_PrimitiveId(); ids[des]=id;
  await S.modify(id,{designator:des});
}
const map={
 U3:{"1":"+3V3","10":"+3V3","22":"+3V3","33":"+3V3","42":"+3V3","49":"+3V3","23":"+1V1","50":"+1V1","43":"+3V3","44":"+3V3","45":"+1V1","46":"RP_DM","47":"RP_DP","48":"+3V3","19":"GND","20":"XIN","21":"XOUT","24":"SWCLK","25":"SWDIO","26":"RUN","51":"QSPI_SD3","52":"QSPI_SCLK","53":"QSPI_SD0","54":"QSPI_SD2","55":"QSPI_SD1","56":"QSPI_SS","57":"GND",
  "27":"FPGA_MISO","28":"FPGA_CS","29":"FPGA_SCK","30":"FPGA_MOSI","31":"FPGA_IRQ","32":"FPGA_TCK","34":"FPGA_TMS","35":"FPGA_TDI","36":"FPGA_TDO","37":"LED_ACT","38":"FPGA_RECONFIG_N","39":"FPGA_DONE","40":"FPGA_READY"},
 U4:{"1":"QSPI_SS","2":"QSPI_SD1","3":"QSPI_SD2","4":"GND","5":"QSPI_SD0","6":"QSPI_SCLK","7":"QSPI_SD3","8":"+3V3"},
 R5:{"1":"XOUT","2":"XTAL_B"}, R6:{"1":"+3V3","2":"RUN"}, R7:{"1":"QSPI_SS","2":"BOOT_SW"}, R8:{"1":"+3V3","2":"QSPI_SS"}, R9:{"1":"LED_ACT","2":"LED_A"},
 C7:{"1":"XIN","2":"GND"}, C8:{"1":"XTAL_B","2":"GND"},
};
for(let i=0;i<6;i++) map["C"+(9+i)]={"1":"+3V3","2":"GND"};
map.C15={"1":"+1V1","2":"GND"}; map.C16={"1":"+1V1","2":"GND"};
map.C17={"1":"+3V3","2":"GND"}; map.C18={"1":"+3V3","2":"GND"};
map.C19={"1":"+3V3","2":"GND"}; map.C20={"1":"+1V1","2":"GND"}; map.C21={"1":"+3V3","2":"GND"};
// C9..C14 sind IOVDD, C15/16 DVDD; (map oben ueberschreibt C15/C16 korrekt)
const Ld=20; let n=0; const errs=[]; o.pins={};
for(const des of Object.keys(ids)){
  const pins=await S.getAllPinsByPrimitiveId(ids[des]);
  if(["X1","SW1","SW2","D2"].includes(des)) o.pins[des]=pins.map(p=>p.getState_PinNumber()+":"+p.getState_PinName()+"@"+p.getState_X()+","+p.getState_Y()+"/"+p.getState_Rotation()).join(" ");
  const m=map[des]; if(!m) continue;
  for(const p of pins){
    const net=m[p.getState_PinNumber()]; if(!net) continue;
    const x=p.getState_X(), y=p.getState_Y(), r=((p.getState_Rotation()%360)+360)%360;
    let x2=x,y2=y; if(r===180) x2=x-Ld; else if(r===0) x2=x+Ld; else if(r===90) y2=y+Ld; else y2=y-Ld;
    try{ const w=await W.create([x,y,x2,y2],net); if(w) n++; else errs.push(des+p.getState_PinNumber()); }catch(e){ errs.push(des+p.getState_PinNumber()+":"+String(e).slice(0,50)); }
  }
}
o.wires=n; o.errs=errs;
return o;
