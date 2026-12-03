`timescale 1ns/1ps
// reader_a_det with relative thresholds (frac): the sampled carrier level drifts (900 -> 600 over 1600 clocks as in the raw capture of the sniffer), steps down by 25 % with a phase step, and the
// pauses go to 0. Drift and step are not pauses, the pauses are (also when they come right after the step), a real pause is not seen twice.
module tb_frac;
    reg clk = 0, rst = 1; reg [9:0] sample = 10'd900;
    wire carrier, win_pause, win_valid, calibrated; integer n, pauses = 0, errors = 0; reg c_d = 1; integer lvl;
    reader_a_det dut (.clk(clk), .rst(rst), .sample(sample), .drop_on(10'd64), .drop_off(10'd32), .refr(1'b1), .track(1'b1), .frac(1'b1), .carrier(carrier), .win_pause(win_pause), .win_valid(win_valid), .calibrated(calibrated));
    always #37 clk = ~clk;
    always @(posedge clk) begin c_d <= carrier; if (c_d && !carrier) pauses = pauses + 1; end
    initial begin
        repeat (3) @(negedge clk); rst = 0;
        for (n = 0; n < 600; n = n + 1) @(negedge clk);
        pauses = 0;
        for (n = 0; n < 4000; n = n + 1) begin                               // drift 900 -> 600 (0.19 counts / clock)
            @(negedge clk); lvl = 900 - (n * 300) / 1600; if (lvl < 600) lvl = 600; sample = lvl[9:0];
        end
        if (pauses != 0 || !carrier) begin errors = errors + 1; $display("FAIL: drift gave %0d pauses", pauses); end
        for (n = 0; n < 3000; n = n + 1) begin @(negedge clk); sample = (n < 100) ? 10'd600 : 10'd450; end    // step down by 25 %
        if (pauses != 0 || !carrier) begin errors = errors + 1; $display("FAIL: step gave %0d pauses", pauses); end
        for (n = 0; n < 600; n = n + 1) begin @(negedge clk); sample = (n >= 100 && n < 134) || (n >= 228 && n < 262) || (n >= 420 && n < 450) ? 10'd0 : 10'd450; end
        if (pauses != 3) begin errors = errors + 1; $display("FAIL: %0d pauses (expected 3)", pauses); end
        if (!carrier) begin errors = errors + 1; $display("FAIL: stuck low"); end
        // a pause right after a step down and a pause at the high level after the carrier came back
        pauses = 0;
        for (n = 0; n < 800; n = n + 1) begin @(negedge clk); sample = (n < 200) ? 10'd450 : (n >= 300 && n < 334) ? 10'd0 : 10'd900; end
        if (pauses != 1) begin errors = errors + 1; $display("FAIL: pause at the higher level counted %0d", pauses); end
        // card load modulation: subcarrier dips (8 samples at 300, 8 samples at 900) during half bits (64 clocks) must not be pauses
        pauses = 0;
        for (n = 0; n < 2048; n = n + 1) begin @(negedge clk); sample = (n[6] == 1'b0 && n[3] == 1'b1 && n > 200) ? ((n % 8) < 2 ? 10'd450 : 10'd200) : 10'd900; end
        if (pauses != 0) begin errors = errors + 1; $display("FAIL: card modulation gave %0d pauses", pauses); end
        for (n = 0; n < 400; n = n + 1) begin @(negedge clk); sample = (n >= 100 && n < 127) ? 10'd0 : 10'd900; end     // shortest reader pause, 2 us
        if (pauses != 1) begin errors = errors + 1; $display("FAIL: 2 us pause counted %0d", pauses); end
        $display("RESULT: %0d error(s)", errors); $finish;
    end
endmodule
