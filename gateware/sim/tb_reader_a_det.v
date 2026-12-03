`timescale 1ns/1ps
module tb_reader_a_det;
    reg clk = 0, rst = 1;
    reg [9:0] mem [0:65535];
    reg       exp_c [0:65535];
    reg       exp_w [0:4095];
    reg [9:0] sample = 0;
    wire carrier, win_pause, win_valid, calibrated;
    integer n, errc, errw, wi;
    reader_a_det dut (.clk(clk), .rst(rst), .sample(sample), .drop_on(10'd128), .drop_off(10'd64), .refr(1'b0), .track(1'b0), .frac(1'b0),
                      .carrier(carrier), .win_pause(win_pause), .win_valid(win_valid), .calibrated(calibrated));
    always #37 clk = ~clk;
    initial begin
        $readmemh("vec_codes.hex", mem);
        $readmemh("vec_after.hex", exp_c);
        $readmemh("vec_rwin.hex", exp_w);
        errc = 0; errw = 0; wi = 0;
        repeat (3) @(negedge clk); rst = 0;
        for (n = 0; n <= `NSAMP; n = n + 1) begin
            @(negedge clk);
            if (n > 0) begin                       // outputs now belong to sample n-1
                if (carrier !== exp_c[n-1]) begin errc = errc + 1; if (errc < 5) $display("carrier mismatch at %0d", n-1); end
                if (win_valid) begin
                    if (win_pause !== exp_w[wi]) begin errw = errw + 1; if (errw < 5) $display("window mismatch %0d", wi); end
                    wi = wi + 1;
                end
            end
            if (n < `NSAMP) sample = mem[n];
        end
        $display("samples %0d, carrier errors %0d, windows %0d, window errors %0d", `NSAMP, errc, wi, errw);
        $finish;
    end
endmodule
