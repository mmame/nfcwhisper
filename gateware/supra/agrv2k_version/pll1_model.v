`timescale 1ns/1ps
// Behavioural model of the Supra-generated PLL (gateware/supra/pll1.v) for simulation: clkout0 = 8 x clkin, phase aligned to the rising edges of clkin, lock after 6 input clocks.
module pll1 (
    input clkin, input clkfb, input pfden, input resetn, input [2:0] phasecounterselect, input phaseupdown, input phasestep,
    input scanclk, input scanclkena, input scandata, input configupdate,
    output reg clkout0, output clkout1, output clkout2, output clkout3, output clkout4, output clkfbout, output reg lock,
    output scandataout, output scandone, output phasedone
);
    assign clkout1 = 1'b0, clkout2 = 1'b0, clkout3 = 1'b0, clkout4 = 1'b0, clkfbout = clkout0, scandataout = 1'b0, scandone = 1'b0, phasedone = 1'b0;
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
        forever #(period / 16.0) clkout0 = ~clkout0;
    end
endmodule
