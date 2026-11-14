/*
generate_pll pll1 -pll_type PLLV -input_freq 13.56 -output_freqs {{81.36}} -fb_mode EXT_FEEDBACK -output_phases {{0}} -output_duties {{50}}
*/
`timescale 1ns/1ps
module pll1(
   input clkin,
   input clkfb,
   input pllen,
   input resetn,
   input clkout0en,
   input clkout1en,
   input clkout2en,
   input clkout3en,
   input clkout4en,
  output clkout0,
  output clkout1,
  output clkout2,
  output clkout3,
  output clkout4,
  output clkfbout,
  output lock
);


alta_pllv pll1(
  .clkin(clkin),
  .clkfb(clkfb),
  .pllen(pllen),
  .resetn(resetn),
  .clkout0en(clkout0en),
  .clkout1en(clkout1en),
  .clkout2en(clkout2en),
  .clkout3en(clkout3en),
  .clkout4en(clkout4en),
  .clkout0(pll1_clkout0),
  .clkout1(pll1_clkout1),
  .clkout2(pll1_clkout2),
  .clkout3(pll1_clkout3),
  .clkout4(pll1_clkout4),
  .clkfbout(pll1_clkfbout),
  .lock(pll1_lock)
);
defparam pll1.CLKIN_DIV = 9'h000;
defparam pll1.CLKFB_DIV = 9'h041;
defparam pll1.CLKDIV0_EN = 1'h1;
defparam pll1.CLKOUT0_HIGH = 8'h04;
defparam pll1.CLKOUT0_LOW = 8'h05;
defparam pll1.CLKOUT0_BYPASS = 1'h0;
defparam pll1.CLKOUT0_TRIM = 1'h1;
defparam pll1.CLKOUT0_DEL = 8'h00;
defparam pll1.CLKOUT0_PHASE = 1'h0;
defparam pll1.CLKDIV1_EN = 1'h0;
defparam pll1.CLKOUT1_HIGH = 8'hFF;
defparam pll1.CLKOUT1_LOW = 8'hFF;
defparam pll1.CLKOUT1_BYPASS = 1'h0;
defparam pll1.CLKOUT1_TRIM = 1'h0;
defparam pll1.CLKOUT1_DEL = 8'h00;
defparam pll1.CLKOUT1_PHASE = 1'h0;
defparam pll1.CLKOUT1_CASCADE = 1'h0;
defparam pll1.CLKDIV2_EN = 1'h0;
defparam pll1.CLKOUT2_HIGH = 8'hFF;
defparam pll1.CLKOUT2_LOW = 8'hFF;
defparam pll1.CLKOUT2_BYPASS = 1'h0;
defparam pll1.CLKOUT2_TRIM = 1'h0;
defparam pll1.CLKOUT2_DEL = 8'h00;
defparam pll1.CLKOUT2_PHASE = 1'h0;
defparam pll1.CLKOUT2_CASCADE = 1'h0;
defparam pll1.CLKDIV3_EN = 1'h0;
defparam pll1.CLKOUT3_HIGH = 8'hFF;
defparam pll1.CLKOUT3_LOW = 8'hFF;
defparam pll1.CLKOUT3_BYPASS = 1'h0;
defparam pll1.CLKOUT3_TRIM = 1'h0;
defparam pll1.CLKOUT3_DEL = 8'h00;
defparam pll1.CLKOUT3_PHASE = 1'h0;
defparam pll1.CLKOUT3_CASCADE = 1'h0;
defparam pll1.CLKDIV4_EN = 1'h0;
defparam pll1.CLKOUT4_HIGH = 8'hFF;
defparam pll1.CLKOUT4_LOW = 8'hFF;
defparam pll1.CLKOUT4_BYPASS = 1'h0;
defparam pll1.CLKOUT4_TRIM = 1'h0;
defparam pll1.CLKOUT4_DEL = 8'h00;
defparam pll1.CLKOUT4_PHASE = 1'h0;
defparam pll1.CLKOUT4_CASCADE = 1'h0;
defparam pll1.CLKFB_TRIM = 1'h0;
defparam pll1.CLKFB_DEL = 8'h00;
defparam pll1.CLKFB_PHASE = 1'h0;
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

endmodule

