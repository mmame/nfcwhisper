// Resource/timing test top: the four detector blocks on the real pins; all outputs are folded into one pin so that
// nothing is optimised away. Not the final top level (no FIFO/SPI yet).
module top_test (
    input  wire       clk,        // 13.56 MHz, pin 47
    input  wire [9:0] adc_d,
    input  wire       adc_otr,
    output wire       adc_clk,
    output reg        miso
);
    assign adc_clk = clk;
    reg [9:0] s;
    reg [3:0] rstc = 4'd0;
    wire rst = ~&rstc;
    always @(posedge clk) begin s <= adc_d; if (!&rstc) rstc <= rstc + 4'd1; end

    wire [14:0] amp; wire amp_v;
    iq_corr #(.W(10)) u_iq (.clk(clk), .rst(rst), .sample(s), .amp(amp), .valid(amp_v));
    wire tick, tick_v, cal_t; wire [14:0] thr;
    tag_a_det u_tag (.clk(clk), .rst(rst), .margin(8'd4), .amp(amp), .valid(amp_v), .tick(tick), .tick_valid(tick_v), .calibrated(cal_t), .thr(thr));
    wire car, wp, wp_v, cal_r;
    reader_a_det #(.W(10)) u_ra (.clk(clk), .rst(rst), .sample(s), .drop_on(10'd128), .drop_off(10'd64), .carrier(car), .win_pause(wp), .win_valid(wp_v), .calibrated(cal_r));
    wire ev_v, ev_d, cal_b; wire [15:0] ev_t;
    reader_b_edge #(.W(10)) u_rb (.clk(clk), .rst(rst), .sample(s), .edge_valid(ev_v), .edge_dir(ev_d), .edge_time(ev_t), .calibrated(cal_b));
    always @(posedge clk) miso <= ^{amp, amp_v, tick, tick_v, cal_t, thr, car, wp, wp_v, cal_r, ev_v, ev_d, ev_t, cal_b, adc_otr};
endmodule
