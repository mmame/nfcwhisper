`timescale 1ns/1ps
module tb_tag_a_det;
    reg clk = 0, rst = 1;
    reg [14:0] amp_mem [0:4095];
    reg        exp_mem [0:4095];
    reg [14:0] amp; reg valid;
    wire tick, tick_valid, calibrated; wire [14:0] thr;
    integer n, idx, errors, gap;
    tag_a_det dut (.clk(clk), .rst(rst), .margin(8'd4), .amp(amp), .valid(valid),
                   .tick(tick), .tick_valid(tick_valid), .calibrated(calibrated), .thr(thr));
    always #37 clk = ~clk;
    always @(posedge clk) if (tick_valid) begin
        if (tick !== exp_mem[idx]) begin errors = errors + 1; if (errors < 5) $display("mismatch tick %0d", idx); end
        idx = idx + 1;
    end
    initial begin
        $readmemh("vec_amp.hex", amp_mem);
        $readmemh("vec_tick.hex", exp_mem);
        errors = 0; idx = 0; valid = 0; amp = 0;
        repeat (3) @(posedge clk); rst <= 0;
        for (n = 0; n < `NWIN; n = n + 1) begin
            amp <= amp_mem[n]; valid <= 1; @(posedge clk);
            valid <= 0; repeat (15) @(posedge clk);     // one window per 16 clocks
        end
        repeat (3) @(posedge clk);
        $display("ticks checked: %0d, errors: %0d, thr %0d", idx, errors, thr);
        $finish;
    end
endmodule
