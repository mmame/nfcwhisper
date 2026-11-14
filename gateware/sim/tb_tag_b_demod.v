`timescale 1ns/1ps
module tb_tag_b_demod;
    reg clk = 0, rst = 1;
    reg [9:0]  mem [0:65535];
    reg [23:0] expv [0:1023];
    reg [9:0]  s = 0;
    wire [14:0] amp; wire amp_v; wire signed [14:0] wi, wq;
    wire tick, tick_v, cal; wire [14:0] thr;
    wire sof_ev, bit_ev, bit_val, end_ev; wire [8:0] sof_win; wire [3:0] end_nb; wire [7:0] end_acc;
    integer n, ne, errors;
    iq_corr #(.W(10)) u_iq (.clk(clk), .rst(rst), .sample(s), .amp(amp), .valid(amp_v), .i_out(wi), .q_out(wq));
    tag_a_det u_tag (.clk(clk), .rst(rst), .margin(8'd4), .amp(amp), .valid(amp_v), .tick(tick), .tick_valid(tick_v), .calibrated(cal), .thr(thr));
    tag_b_demod dut (.clk(clk), .rst(rst), .win_valid(amp_v), .wi(wi), .wq(wq), .tick_valid(tick_v), .tick(tick), .hold(1'b0),
                     .sof_ev(sof_ev), .sof_win(sof_win), .bit_ev(bit_ev), .bit_val(bit_val), .end_ev(end_ev), .end_nb(end_nb), .end_acc(end_acc));
    always #37 clk = ~clk;
    task check(input [23:0] got);
        begin
            if (got !== expv[ne]) begin errors = errors + 1; if (errors < 8) $display("event %0d: got %h expected %h", ne, got, expv[ne]); end
            ne = ne + 1;
        end
    endtask
    initial begin
        $readmemh("vec_bt_codes.hex", mem);
        $readmemh("vec_bt_events.hex", expv);
        ne = 0; errors = 0;
        repeat (3) @(negedge clk); s = mem[0]; rst = 0;
        for (n = 1; n < `NSAMP + 64; n = n + 1) begin
            @(negedge clk);
            if (sof_ev) check({15'd0, sof_win});
            if (bit_ev) check({4'd1, 19'd0, bit_val});
            if (end_ev) check({4'd2, 8'd0, end_nb, end_acc});
            s = (n < `NSAMP) ? mem[n] : mem[`NSAMP-1];
        end
        $display("events checked %0d (expected %0d), errors %0d", ne, `NEXP, errors);
        $finish;
    end
endmodule
