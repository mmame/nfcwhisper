`timescale 1ns/1ps
// Pin detune_sw (switched tuning capacitor): low after reset, high with ctrl bit 6, high while the card emulation is enabled (register 16 bit 0), low again afterwards.
module tb_detune;
    reg clk = 0; reg [9:0] adc_d = 10'd512;
    reg cs_n = 1, sck = 0, mosi = 0;
    wire miso, irq, adc_clk, load_mod, detune_sw; reg ga = 0, gb = 0;
    integer errors = 0; reg [15:0] rx;
    top_sniffer dut (.clk(clk), .adc_d(adc_d), .adc_otr(1'b0), .adc_clk(adc_clk), .spi_cs_n(cs_n), .spi_sck(sck), .spi_mosi(mosi), .spi_miso(miso), .irq(irq), .load_mod(load_mod), .gain_a(ga), .gain_b(gb), .detune_sw(detune_sw));
    always #37 clk = ~clk;
    task xfer(input [15:0] tx, output [15:0] r);
        integer b; begin r = 0; for (b = 15; b >= 0; b = b - 1) begin mosi = tx[b]; #46; sck = 1; r[b] = miso; #46; sck = 0; end end
    endtask
    task wreg(input [5:0] a, input [7:0] v);
        begin cs_n = 0; repeat (6) @(posedge clk); xfer({2'b10, a, v}, rx); repeat (6) @(posedge clk); cs_n = 1; repeat (12) @(posedge clk); end
    endtask
    task rreg15(input [1:0] exp);
        reg [15:0] a, b;
        begin cs_n = 0; repeat (6) @(posedge clk); xfer({2'b01, 6'd15, 8'h00}, a); xfer(16'h0000, b); repeat (6) @(posedge clk); cs_n = 1; repeat (12) @(posedge clk);
              if (b[1:0] !== exp) begin errors = errors + 1; $display("FAIL register 15 = %b, expected %b", b[1:0], exp); end else $display("ok   register 15 (gain lines) = %b", b[1:0]); end
    endtask
    task check(input exp, input [255:0] what);
        begin repeat (40) @(posedge dut.clk_f); if (detune_sw !== exp) begin errors = errors + 1; $display("FAIL %0s: detune_sw = %b, expected %b", what, detune_sw, exp); end else $display("ok   %0s: detune_sw = %b", what, detune_sw); end
    endtask
    initial begin
        repeat (40) @(posedge clk);
        check(1'b0, "after reset");
        wreg(6'd0, 8'h02); check(1'b0, "run only");
        wreg(6'd0, 8'h42); check(1'b1, "ctrl bit 6");
        wreg(6'd0, 8'h02); check(1'b0, "ctrl bit 6 cleared");
        wreg(6'd16, 8'h01); check(1'b1, "emulation enabled");
        wreg(6'd16, 8'h00); check(1'b0, "emulation disabled");
        ga = 1; gb = 0; repeat (20) @(posedge clk); rreg15(2'b01);
        ga = 0; gb = 1; repeat (20) @(posedge clk); rreg15(2'b10);
        ga = 1; gb = 1; repeat (20) @(posedge clk); rreg15(2'b11);
        ga = 0; gb = 0; repeat (20) @(posedge clk); rreg15(2'b00);
        $display("RESULT: %0d error(s)", errors);
        $finish;
    end
endmodule
