`timescale 1ns/1ps
// Unit test of proto_detect against the cycle-exact Python model (model/proto_detect_model.py writes the vectors).
module tb_proto_detect;
    reg clk = 0;
    reg [20:0] stim [0:65535];
    reg [18:0] expv [0:65535];
    reg rst = 1, cal = 0, car = 1, ev_v = 0, ev_d = 0; reg [15:0] ev_t = 0;
    wire [7:0] a_gray, b_gray; wire seen_a, seen_b, last_b;
    integer n, errors;
    proto_detect dut (.clk(clk), .rst(rst), .cal(cal), .car(car), .ev_v(ev_v), .ev_d(ev_d), .ev_t(ev_t),
                      .a_gray(a_gray), .b_gray(b_gray), .seen_a(seen_a), .seen_b(seen_b), .last_b(last_b));
    always #37 clk = ~clk;
    wire [18:0] got = {seen_a, seen_b, last_b, a_gray, b_gray};
    initial begin
        $readmemh("vec_pd_stim.hex", stim);
        $readmemh("vec_pd_exp.hex", expv);
        errors = 0;
        for (n = 0; n < `NCYC; n = n + 1) begin
            @(negedge clk);
            {ev_d, rst, cal, car, ev_v, ev_t} = {stim[n][20], stim[n][19], stim[n][18], stim[n][17], stim[n][16], stim[n][15:0]};
            @(posedge clk); #1;
            if (got !== expv[n]) begin
                errors = errors + 1;
                if (errors < 10) $display("cycle %0d: got %h expected %h", n, got, expv[n]);
            end
        end
        $display("proto_detect: %0d cycles, %0d error(s)", `NCYC, errors);
        $finish;
    end
endmodule
