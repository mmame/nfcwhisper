`timescale 1ns/1ps
module tb_post;
  reg clk = 0; always #5 clk = ~clk;
  reg arm = 0, ev = 0; reg [7:0] px = 0; reg [9:0] s = 0;
  wire done; wire [9:0] rd; wire [3:0] dbg; wire [10:0] wa;
  sample_cap u (.clk(clk), .arm(arm), .sample(s), .tx_busy(1'b0), .tx_len(7'd0), .trig_len(7'd126), .post_x8(px), .ev(ev), .ra(11'd0), .rd(rd), .done(done), .dbg_o(dbg), .wa_o(wa));
  integer t0, n, err = 0;
  task run(input [7:0] v, input integer nexp);
    begin
      px = v; arm = 0; repeat (4) @(posedge clk); arm = 1; repeat (3000) @(posedge clk);
      @(negedge clk) ev = 1; @(negedge clk) ev = 0; t0 = $time;
      wait (done); n = ($time - t0) / 10;
      if (n < nexp - 3 || n > nexp + 3) begin err = err + 1; $display("post %0d: %0d clocks, nexped about %0d", v, n, nexp); end
    end
  endtask
  always @(posedge clk) s <= s + 1;
  initial begin
    run(8'd0, 64); run(8'd127, 64 + 8 * 127); run(8'd128, 64); run(8'd129, 64 + 256); run(8'd255, 64 + 256 * 127);
    $display("tb_post: %0d errors", err); $finish;
  end
endmodule
