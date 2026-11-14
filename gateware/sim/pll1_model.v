`timescale 1ns/1ps
// Behavioural model of the Supra-generated PLL (gateware/supra/pll1.v, type PLLV for the AG10KL144) for simulation: clkout0 = 6 x clkin, phase aligned to the rising
// edges of clkin, lock after 6 input clocks.
module pll1 (
    input clkin, input clkfb, input pllen, input resetn, input clkout0en, input clkout1en, input clkout2en, input clkout3en, input clkout4en,
    output reg clkout0, output clkout1, output clkout2, output clkout3, output clkout4, output clkfbout, output reg lock
);
    assign clkout1 = 1'b0, clkout2 = 1'b0, clkout3 = 1'b0, clkout4 = 1'b0, clkfbout = clkout0;
    real t_last, period;
    integer cnt;
    reg started;
    initial begin clkout0 = 0; lock = 0; period = 0.0; t_last = 0.0; cnt = 0; started = 0; end
    always @(posedge clkin) begin
        if (t_last != 0.0) period = $realtime - t_last;
        t_last = $realtime;
        cnt = cnt + 1;
        if (cnt >= 6) lock <= 1'b1;
        if (!started && period != 0.0) begin started = 1; clkout0 = 1; end
    end
    always begin
        wait (started);
        forever #(period / 12.0) clkout0 = ~clkout0;
    end
endmodule
