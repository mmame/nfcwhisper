`timescale 1ns/1ps
// 2x oversampling (ctrl bit 7): adc_clk must run at 27.12 MHz (two rising edges per detector clock), the ADC model (rising edge of adc_clk, output delay 9 ns) delivers a counter,
// the detector sample `s` must then advance by exactly 2 per clk (rounded average of two consecutive counts, no sample lost or repeated); with the bit cleared adc_clk = clk again.
module tb_os2;
    reg clk = 0; reg [9:0] adc_d = 10'd0;
    reg cs_n = 1, sck = 0, mosi = 0;
    wire miso, irq, adc_clk, load_mod, detune_sw;
    integer errors = 0; reg [15:0] rx;
    top_sniffer dut (.clk(clk), .adc_d(adc_d), .adc_otr(1'b0), .adc_clk(adc_clk), .spi_cs_n(cs_n), .spi_sck(sck), .spi_mosi(mosi), .spi_miso(miso), .irq(irq), .load_mod(load_mod), .detune_sw(detune_sw));
    always #36.873 clk = ~clk;                              // 13.560 MHz
    reg [9:0] cnt = 10'd100;
    always @(posedge adc_clk) begin cnt <= cnt + 10'd1; #9 adc_d <= cnt; end   // ADC model: new code 9 ns after the clock edge (pipeline latency ignored)
    task xfer(input [15:0] tx, output [15:0] r);
        integer b; begin r = 0; for (b = 15; b >= 0; b = b - 1) begin mosi = tx[b]; #46; sck = 1; r[b] = miso; #46; sck = 0; end end
    endtask
    task wreg(input [5:0] a, input [7:0] v);
        begin cs_n = 0; repeat (6) @(posedge clk); xfer({2'b10, a, v}, rx); repeat (6) @(posedge clk); cs_n = 1; repeat (12) @(posedge clk); end
    endtask
    integer ne; reg [9:0] last; integer d, bad;
    initial begin
        repeat (40) @(posedge clk);
        wreg(6'd0, 8'h82);                                  // run + os2
        repeat (30) @(posedge clk);
        ne = 0; fork begin repeat (100) @(posedge clk); end begin forever @(posedge adc_clk) ne = ne + 1; end join_any
        disable fork;
        if (ne < 198 || ne > 202) begin errors = errors + 1; $display("FAIL adc_clk edges per 100 clk = %0d (expected 200)", ne); end else $display("ok   adc_clk edges per 100 clk = %0d", ne);
        // s must advance by 2 per clk
        @(posedge clk); last = dut.s; bad = 0;
        repeat (200) begin @(posedge clk); d = (dut.s - last) & 10'h3FF; if (d != 2) begin bad = bad + 1; $display("  step %0d at %0t (s = %0d)", d, $time, dut.s); end last = dut.s; end
        $display("s step check: bad = %0d", bad);
        if (bad != 0) errors = errors + 1;
        wreg(6'd0, 8'h02);                                  // os2 off again
        repeat (20) @(posedge clk);
        ne = 0; fork begin repeat (100) @(posedge clk); end begin forever @(posedge adc_clk) ne = ne + 1; end join_any
        disable fork;
        if (ne < 99 || ne > 101) begin errors = errors + 1; $display("FAIL after clearing: edges per 100 clk = %0d", ne); end else $display("ok   after clearing: adc_clk edges per 100 clk = %0d", ne);
        // x3: register 14 bit 0 with os2
        wreg(6'd14, 8'h01); wreg(6'd0, 8'h82); wreg(6'd0, 8'h8A); repeat (30) @(posedge clk);
        ne = 0; fork begin repeat (100) @(posedge clk); end begin forever @(posedge adc_clk) ne = ne + 1; end join_any
        disable fork;
        if (ne < 297 || ne > 303) begin errors = errors + 1; $display("FAIL x3: adc_clk edges per 100 clk = %0d (expected 300)", ne); end else $display("ok   x3: adc_clk edges per 100 clk = %0d", ne);
        @(posedge clk); last = dut.s; bad = 0;
        repeat (150) begin @(posedge clk); d = (dut.s - last) & 10'h3FF; if (d != 3 && last < 1010 && dut.s > 6) begin bad = bad + 1; $display("  x3 step %0d at %0t (s = %0d)", d, $time, dut.s); end last = dut.s; end
        $display("x3 s step check: bad = %0d", bad);
        if (bad != 0) errors = errors + 1;
        wreg(6'd0, 8'h02); wreg(6'd14, 8'h00);
        $display("RESULT: %0d error(s)", errors);
        $finish;
    end
endmodule
