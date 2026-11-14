/*
generate_pll pll1 -pll_type PLLVE -input_freq 13.56 -output_freqs {{108.48}} -fb_mode EXT_FEEDBACK -output_phases {{0}} -output_duties {{50}}
*/
`timescale 1ns/1ps
module pll1(
   input clkin,
   input clkfb,
   input pfden,
   input resetn,
   input [2:0] phasecounterselect,
   input phaseupdown,
   input phasestep,
   input scanclk,
   input scanclkena,
   input scandata,
   input configupdate,
  output clkout0,
  output clkout1,
  output clkout2,
  output clkout3,
  output clkout4,
  output clkfbout,
  output lock,
  output scandataout,
  output scandone,
  output phasedone
);


alta_pllve pll1(
  .clkin(clkin),
  .clkfb(clkfb),
  .pfden(pfden),
  .resetn(resetn),
  .phasecounterselect(phasecounterselect[2:0]),
  .phaseupdown(phaseupdown),
  .phasestep(phasestep),
  .scanclk(scanclk),
  .scanclkena(scanclkena),
  .scandata(scandata),
  .configupdate(configupdate),
  .clkout0(pll1_clkout0),
  .clkout1(pll1_clkout1),
  .clkout2(pll1_clkout2),
  .clkout3(pll1_clkout3),
  .clkout4(pll1_clkout4),
  .clkfbout(pll1_clkfbout),
  .lock(pll1_lock),
  .scandataout(pll1_scandataout),
  .scandone(pll1_scandone),
  .phasedone(pll1_phasedone)
);
defparam pll1.CLKIN_BYPASS = 1'h1;
defparam pll1.CLKIN_TRIM = 1'h0;
defparam pll1.CLKIN_HIGH = 8'hFF;
defparam pll1.CLKIN_LOW = 8'hFF;
defparam pll1.CLKFB_BYPASS = 1'h0;
defparam pll1.CLKFB_HIGH = 8'h23;
defparam pll1.CLKFB_LOW = 8'h23;
defparam pll1.VCO_POST_DIV = 1'h0;
defparam pll1.CLKDIV0_EN = 1'h1;
defparam pll1.CLKOUT0_HIGH = 8'h03;
defparam pll1.CLKOUT0_LOW = 8'h04;
defparam pll1.CLKOUT0_BYPASS = 1'h0;
defparam pll1.CLKOUT0_TRIM = 1'h1;
defparam pll1.CLKOUT0_DEL = 8'h00;
defparam pll1.CLKOUT0_PHASE = 3'h0;
defparam pll1.CLKDIV1_EN = 1'h0;
defparam pll1.CLKOUT1_HIGH = 8'hFF;
defparam pll1.CLKOUT1_LOW = 8'hFF;
defparam pll1.CLKOUT1_BYPASS = 1'h0;
defparam pll1.CLKOUT1_TRIM = 1'h0;
defparam pll1.CLKOUT1_DEL = 8'h00;
defparam pll1.CLKOUT1_PHASE = 3'h0;
defparam pll1.CLKOUT1_CASCADE = 1'h0;
defparam pll1.CLKDIV2_EN = 1'h0;
defparam pll1.CLKOUT2_HIGH = 8'hFF;
defparam pll1.CLKOUT2_LOW = 8'hFF;
defparam pll1.CLKOUT2_BYPASS = 1'h0;
defparam pll1.CLKOUT2_TRIM = 1'h0;
defparam pll1.CLKOUT2_DEL = 8'h00;
defparam pll1.CLKOUT2_PHASE = 3'h0;
defparam pll1.CLKOUT2_CASCADE = 1'h0;
defparam pll1.CLKDIV3_EN = 1'h0;
defparam pll1.CLKOUT3_HIGH = 8'hFF;
defparam pll1.CLKOUT3_LOW = 8'hFF;
defparam pll1.CLKOUT3_BYPASS = 1'h0;
defparam pll1.CLKOUT3_TRIM = 1'h0;
defparam pll1.CLKOUT3_DEL = 8'h00;
defparam pll1.CLKOUT3_PHASE = 3'h0;
defparam pll1.CLKOUT3_CASCADE = 1'h0;
defparam pll1.CLKDIV4_EN = 1'h0;
defparam pll1.CLKOUT4_HIGH = 8'hFF;
defparam pll1.CLKOUT4_LOW = 8'hFF;
defparam pll1.CLKOUT4_BYPASS = 1'h0;
defparam pll1.CLKOUT4_TRIM = 1'h0;
defparam pll1.CLKOUT4_DEL = 8'h00;
defparam pll1.CLKOUT4_PHASE = 3'h0;
defparam pll1.CLKOUT4_CASCADE = 1'h0;
defparam pll1.CLKFB_TRIM = 1'h0;
defparam pll1.CLKFB_DEL = 8'h00;
defparam pll1.CLKFB_PHASE = 3'h0;
defparam pll1.FEEDBACK_MODE = 3'h4;
defparam pll1.FBDELAY_VAL = 3'h4;
defparam pll1.PLLOUTP_EN = 1'h0;
defparam pll1.PLLOUTN_EN = 1'h0;

assign clkout0 = pll1_clkout0;
assign clkout1 = pll1_clkout1;
assign clkout2 = pll1_clkout2;
assign clkout3 = pll1_clkout3;
assign clkout4 = pll1_clkout4;
assign clkfbout = pll1_clkfbout;
assign lock = pll1_lock;
assign scandataout = pll1_scandataout;
assign scandone = pll1_scandone;
assign phasedone = pll1_phasedone;

endmodule

