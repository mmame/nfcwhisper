`timescale 1ns/1ps
// Model: carrier 13.56 MHz + offset (large here, so that the beat is fast), clipped ADC (10 bit, mid 512, amplitude 900 counts), ADC output 8 ns after its clock edge, comparator 15 ns after the zero crossing.
module tb_fl_sampler;
    real PI = 3.14159265358979, FC = 13.56e6 * 1.003, T_F = 1000.0 / 81.36;     // ns
    reg clk_f = 0; reg [2:0] ph = 0; always #(T_F/2) clk_f = ~clk_f; always @(posedge clk_f) ph <= (ph == 3'd5) ? 3'd0 : ph + 3'd1;
    reg pause = 0; real v; reg fclk = 0; real jit = 0.0; integer seed = 7;
    always @(posedge fclk) jit = ($urandom(seed) % 3001) / 1000.0 - 1.5;    // +-1.5 ns edge jitter, new value every cycle
    always #0.2 begin
        v = 900.0 * $sin(2.0 * PI * FC * ($realtime * 1e-9) + 0.7);
        fclk <= #(15.0 + jit) (pause ? 1'b0 : (v > 0.0));       // comparator, 15 ns delay + jitter
    end
    wire adc_clk; reg [9:0] adc_d = 10'd512; integer code;
    always @(posedge adc_clk) begin
        code = 512 + $rtoi(900.0 * $sin(2.0 * PI * FC * ($realtime * 1e-9) + 0.7) * (pause ? 0.0 : 1.0));
        if (code < 0) code = 0; if (code > 1023) code = 1023;
        adc_d <= #8 code[9:0];
    end
    reg [2:0] k = 0; reg man = 0;
    wire [9:0] s_stage; wire [2:0] e_f, sel; wire active;
    fl_sampler #(.HYST(8'd16)) dut (.clk_f(clk_f), .ph(ph), .fclk(fclk), .adc_d(adc_d), .k(k), .man(man), .adc_clk_o(adc_clk), .s_stage(s_stage), .e_f(e_f), .sel(sel), .active(active));
    // flicker check: count changes of e_f that go back to the value before (A -> B -> A within 2 us)
    reg [2:0] e_prev = 0, e_prev2 = 0; realtime t_chg = 0; integer flips = 0, changes = 0;
    always @(e_f) begin changes = changes + 1; if (e_f == e_prev2 && $realtime - t_chg < 2000.0) flips = flips + 1; e_prev2 = e_prev; e_prev = e_f; t_chg = $realtime; end
    integer n, hi, tot, kk, best_hi = 0, best_k = 0, errors = 0, hi_man;
    task run(input integer cycles); begin hi = 0; tot = 0;
        for (n = 0; n < cycles; n = n + 1) begin @(posedge clk_f); if (ph == 3'd3) begin tot = tot + 1; if (s_stage > 10'd850) hi = hi + 1; end end end endtask
    initial begin
        repeat (3000) @(posedge clk_f);                       // let the edge detector settle
        if (!active) begin errors = errors + 1; $display("FAIL: field clock not seen"); end
        for (kk = 0; kk < 6; kk = kk + 1) begin
            k = kk; repeat (200) @(posedge clk_f); run(12000);          // 12000 fast clocks = 2000 samples = 147 us = about 6 beat periods at this offset
            $display("k=%0d: %0d of %0d samples above 850 (%0d %%)", kk, hi, tot, hi * 100 / tot);
            if (hi > best_hi) begin best_hi = hi; best_k = kk; end
        end
        if (best_hi * 100 / tot < 95) begin errors = errors + 1; $display("FAIL: best k only %0d %%", best_hi * 100 / tot); end
        // fixed sampling phase (not steered): the beat sweeps the sample through the carrier phase
        man = 1; k = 0; repeat (200) @(posedge clk_f); run(12000); hi_man = hi * 100 / tot;
        $display("not steered (manual phase): %0d %% of the samples above 850", hi_man);
        if (hi_man > 70) begin errors = errors + 1; $display("FAIL: reference should beat"); end
        // pause: samples fall to mid scale and come back
        man = 0; k = best_k; repeat (500) @(posedge clk_f);
        pause = 1; repeat (200) @(posedge clk_f); pause = 0; repeat (200) @(posedge clk_f);
        $display("e_f changes %0d, back-and-forth flips %0d", changes, flips);
        if (flips > 0) begin errors = errors + 1; $display("FAIL: the sample phase flickers"); end
        $display("RESULT: %0d error(s), best k = %0d", errors, best_k); $finish;
    end
endmodule
