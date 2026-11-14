`timescale 1ns/1ps
module tb_agc_mon;
    reg clk = 0, rst = 1;
    reg [9:0]  mem [0:65535];
    reg        evm [0:65535];
    reg        expa [0:65535];
    reg [4:0]  exps [0:15];
    reg [9:0]  s = 0; reg act_ev = 0;
    wire activity, seq; wire [3:0] clip_q;
    integer n, errors, ns;
    agc_mon dut (.clk(clk), .rst(rst), .sample(s), .otr(1'b0), .act_ev(act_ev), .activity(activity), .clip_q(clip_q), .seq(seq));
    always #37 clk = ~clk;
    initial begin
        $readmemh("vec_agc_codes.hex", mem);
        $readmemh("vec_agc_events.hex", evm);
        $readmemh("vec_agc_act.hex", expa);
        $readmemh("vec_agc_snap.hex", exps);
        errors = 0; ns = 0;
        repeat (3) @(negedge clk); s = mem[0]; act_ev = evm[0]; rst = 0;
        for (n = 1; n <= `NSAMP; n = n + 1) begin
            @(negedge clk);
            if (activity !== expa[n-1]) begin errors = errors + 1; if (errors < 6) $display("activity mismatch at %0d", n-1); end
            if (((n-1) & 8191) == 8191) begin
                if ({clip_q, seq} !== exps[ns]) begin errors = errors + 1; $display("snapshot %0d: got clip %0d seq %0d, expected %h", ns, clip_q, seq, exps[ns]); end
                ns = ns + 1;
            end
            if (n < `NSAMP) begin s = mem[n]; act_ev = evm[n]; end else act_ev = 0;
        end
        $display("agc_mon: %0d cycles, %0d snapshots, errors %0d", `NSAMP, ns, errors);
        $finish;
    end
endmodule
