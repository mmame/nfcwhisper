`timescale 1ns/1ps
module tb_iq_corr;
    reg clk = 0, rst = 1;
    reg [9:0] mem [0:65535];
    reg [14:0] expv [0:4095];
    integer n, nwin, errors, idx;
    reg [9:0] sample;
    wire [14:0] amp; wire valid;
    iq_corr #(.W(10)) dut (.clk(clk), .rst(rst), .sample(sample), .amp(amp), .valid(valid));
    always #37 clk = ~clk;            // about 13.56 MHz
    initial begin
        $readmemh("vec_codes.hex", mem);
        $readmemh("vec_amp.hex", expv);
        errors = 0; idx = 0; nwin = 0;
        sample = 0;
        repeat (3) @(posedge clk);
        rst <= 0;
        for (n = 0; n < `NSAMP; n = n + 1) begin
            sample <= mem[n];
            @(posedge clk);
            if (valid) begin
                if (amp !== expv[idx]) begin errors = errors + 1; if (errors < 5) $display("mismatch window %0d: %0d vs %0d", idx, amp, expv[idx]); end
                idx = idx + 1;
            end
        end
        @(posedge clk);
        if (valid) begin if (amp !== expv[idx]) errors = errors + 1; idx = idx + 1; end
        $display("windows checked: %0d, errors: %0d", idx, errors);
        $finish;
    end
endmodule
