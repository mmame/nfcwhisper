`timescale 1ns/1ps
module tb_sample_cap;
    reg clk = 0, arm = 0, busy = 0; reg [9:0] smp = 0; reg [6:0] len = 0; reg [10:0] ra = 0;
    wire [9:0] rd; wire done; integer errors = 0, i;
    sample_cap dut (.clk(clk), .arm(arm), .sample(smp), .tx_busy(busy), .tx_len(len), .trig_len(7'd5), .post_x8(8'd0), .ev(1'b0), .ra(ra), .rd(rd), .done(done), .wa_o(), .dbg_o());
    reg arm2 = 0, ev2 = 0; reg [10:0] ra2 = 0; wire [9:0] rd2; wire done2; wire [10:0] wa2;
    sample_cap dut2 (.clk(clk), .arm(arm2), .sample(smp), .tx_busy(1'b0), .tx_len(7'd0), .trig_len(7'd126), .post_x8(8'd0), .ev(ev2), .ra(ra2), .rd(rd2), .done(done2), .wa_o(wa2), .dbg_o());
    always #37 clk = ~clk;
    always @(posedge clk) smp <= smp + 10'd1;
    initial begin
        repeat (10) @(posedge clk); arm = 1;
        busy = 1; len = 2; repeat (20) @(posedge clk); busy = 0;           // 2 byte frame: no trigger
        repeat (50) @(posedge clk); if (done) begin errors = errors + 1; $display("FAIL: triggered by a 2 byte frame"); end
        busy = 1; len = 5; repeat (20) @(posedge clk); busy = 0;           // 5 byte frame: trigger
        repeat (2048 * 8 + 40) @(posedge clk);
        if (!done) begin errors = errors + 1; $display("FAIL: not done"); end
        ra = 0; repeat (4) @(posedge clk); $display("sample 0 = %0d, ", rd);
        begin : chk
            integer prev; prev = rd;
            for (i = 1; i < 2048; i = i + 1) begin
                ra = i; repeat (3) @(posedge clk);
                if (((rd - prev) & 10'h3FF) != 8) begin errors = errors + 1; if (errors < 5) $display("FAIL: step at %0d: %0d -> %0d", i, prev, rd); end
                prev = rd;
            end
        end
        arm = 0; repeat (3) @(posedge clk); if (done) begin errors = errors + 1; $display("FAIL: done not cleared"); end
        // history mode: free running ring, the event freezes it 64 samples later; read from wa_o on: consecutive samples, the newest is the one just after the event + 64
        arm2 = 1; repeat (3000) @(posedge clk); ev2 = 1; @(posedge clk); ev2 = 0; repeat (200) @(posedge clk);
        if (!done2) begin errors = errors + 1; $display("FAIL: history mode not done"); end
        begin : h
            integer prev2, i2;
            ra2 = wa2; repeat (3) @(posedge clk); prev2 = rd2;
            for (i2 = 1; i2 < 2048; i2 = i2 + 1) begin
                ra2 = (wa2 + i2) & 11'h7FF; repeat (3) @(posedge clk);
                if (((rd2 - prev2) & 10'h3FF) != 1) begin errors = errors + 1; if (errors < 8) $display("FAIL: history step at %0d: %0d -> %0d", i2, prev2, rd2); end
                prev2 = rd2;
            end
            $display("history: oldest %0d newest %0d (event came 64 samples before the newest)", rd2 - 2047, rd2);
        end
        $display("RESULT: %0d error(s)", errors); $finish;
    end
endmodule
