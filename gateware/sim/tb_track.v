`timescale 1ns/1ps
// reader_a_det with the tracking baseline: the level sags slowly (carrier amplitude drift) and a pause happens in the middle of the sag; the sag must not look like a pause, the pause must.
module tb_track;
    reg clk = 0, rst = 1; reg [9:0] sample = 10'd1000; reg track = 1;
    wire carrier, win_pause, win_valid, calibrated; integer n, pauses = 0, errors = 0; reg c_d = 1; integer lvl;
    reader_a_det dut (.clk(clk), .rst(rst), .sample(sample), .drop_on(10'd256), .drop_off(10'd128), .refr(1'b1), .track(track), .frac(1'b0), .carrier(carrier), .win_pause(win_pause), .win_valid(win_valid), .calibrated(calibrated));
    always #37 clk = ~clk;
    always @(posedge clk) begin c_d <= carrier; if (c_d && !carrier) pauses = pauses + 1; end
    initial begin
        repeat (3) @(negedge clk); rst = 0;
        for (n = 0; n < 600; n = n + 1) @(negedge clk);                       // calibration + idle
        pauses = 0;
        for (n = 0; n < 20000; n = n + 1) begin                              // sag from 1000 to 400 (0.03 counts / clock), pause (30 clocks to 5) at clock 10000
            @(negedge clk);
            lvl = 1000 - (n * 600) / 20000;
            sample = (n >= 10000 && n < 10030) ? 10'd5 : lvl[9:0];
        end
        if (pauses != 1) begin errors = errors + 1; $display("FAIL: %0d pauses (expected 1)", pauses); end
        if (!carrier) begin errors = errors + 1; $display("FAIL: carrier low at the end"); end
        // without tracking the same sag is taken for a pause
        rst = 1; track = 0; sample = 10'd1000; repeat (3) @(negedge clk); rst = 0; for (n = 0; n < 600; n = n + 1) @(negedge clk); pauses = 0;
        for (n = 0; n < 20000; n = n + 1) begin @(negedge clk); lvl = 1000 - (n * 600) / 20000; sample = lvl[9:0]; end
        $display("without tracking: %0d pause(s) in the sag (expected >= 1, for comparison)", pauses);
        // a pause that comes back as two dips 36 clocks apart (transient after the pause): one pause with tracking
        rst = 1; track = 1; sample = 10'd1000; repeat (3) @(negedge clk); rst = 0; for (n = 0; n < 600; n = n + 1) @(negedge clk); pauses = 0;
        for (n = 0; n < 400; n = n + 1) begin @(negedge clk); sample = (n >= 100 && n < 120) || (n >= 136 && n < 160) ? 10'd5 : 10'd1000; end
        if (pauses != 1) begin errors = errors + 1; $display("FAIL: double dip counted as %0d pauses", pauses); end
        // two real pauses 128 clocks apart are both seen
        pauses = 0;
        for (n = 0; n < 500; n = n + 1) begin @(negedge clk); sample = (n >= 100 && n < 134) || (n >= 228 && n < 262) ? 10'd5 : 10'd1000; end
        if (pauses != 2) begin errors = errors + 1; $display("FAIL: two real pauses counted as %0d", pauses); end
        // the level sags to 430 and a pause comes after it has settled lower than the baseline: the detector must release again afterwards (no stuck pause)
        rst = 1; track = 1; sample = 10'd1000; repeat (3) @(negedge clk); rst = 0; for (n = 0; n < 600; n = n + 1) @(negedge clk); pauses = 0;
        for (n = 0; n < 6000; n = n + 1) begin @(negedge clk); sample = (n < 200) ? 10'd1000 : ((n >= 200 && n < 230) ? 10'd5 : 10'd430); end   // sudden step down to 430 after a pause
        if (!carrier) begin errors = errors + 1; $display("FAIL: stuck low after the level dropped"); end
        // a single bad sample is not a pause
        rst = 1; track = 0; sample = 10'd1000; repeat (3) @(negedge clk); rst = 0; for (n = 0; n < 600; n = n + 1) @(negedge clk); pauses = 0;
        for (n = 0; n < 300; n = n + 1) begin @(negedge clk); sample = (n == 100 || n == 200) ? 10'd5 : 10'd1000; end
        if (pauses != 0) begin errors = errors + 1; $display("FAIL: single sample dips counted as %0d pauses", pauses); end
        $display("RESULT: %0d error(s)", errors); $finish;
    end
endmodule
