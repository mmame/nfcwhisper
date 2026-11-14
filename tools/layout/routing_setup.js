// Creates the net classes and differential pairs of the RFIdSniffer PCB (run with run_on_gateway.ps1 while the PCB tab is open). Idempotence: delete the classes first if they exist.
await eda.dmt_EditorControl.openDocument("2554e83787eb222a"); await new Promise(r=>setTimeout(r,2500));
const o={};
const C=(n,nets,col)=>eda.pcb_Drc.createNetClass(n,nets,col);
o.analog=await C("ANALOG_SENSITIVE",["ANT_P","FIELD_IN","FIELD_CMP","DET_A","DET_OUT","OPA_INP","OPA_INN","OPA_OUT","VMID","VMID_D","ADC_AIN","ADC_VREF","ADC_REFTF","ADC_REFBF"],{r:255,g:128,b:0,alpha:1});
o.slow=await C("ANALOG_SLOW",["RSSI","GAIN_X0","GAIN_X1","GAIN_X2","GAIN_X3","GAIN_A","GAIN_B"],{r:255,g:200,b:0,alpha:1});
o.usb=await C("USB",["USB_DP","USB_DM","RP_DP","RP_DM"],{r:0,g:160,b:255,alpha:1});
o.adc=await C("ADC_BUS",["ADC_D0","ADC_D1","ADC_D2","ADC_D3","ADC_D4","ADC_D5","ADC_D6","ADC_D7","ADC_D8","ADC_D9","ADC_OTR","ADC_CLK"],{r:255,g:0,b:0,alpha:1});
o.spi=await C("FPGA_SPI",["FPGA_SCK","FPGA_CS","FPGA_MOSI","FPGA_MISO","FPGA_IRQ"],{r:0,g:0,b:255,alpha:1});
o.clk=await C("CLOCKS",["CLK_13M56","OSC_OUT","FIELD_CLK","XIN","XOUT","XTAL_B"],{r:160,g:0,b:200,alpha:1});
o.cfg=await C("FPGA_CONFIG",["FPGA_DCLK","FPGA_DATA0","FPGA_NCONFIG","FPGA_NSTATUS","FPGA_CONF_DONE"],{r:0,g:150,b:0,alpha:1});
o.dp1=await eda.pcb_Drc.createDifferentialPair("USB_D","USB_DP","USB_DM");
o.dp2=await eda.pcb_Drc.createDifferentialPair("USB_D_RP","RP_DP","RP_DM");
o.classes=(await eda.pcb_Drc.getAllNetClasses()).map(c=>c.name+":"+c.nets.length);
o.dps=JSON.stringify(await eda.pcb_Drc.getAllDifferentialPairs());
return o;
