// Top level (work in progress): ADC input, detector blocks, event packer, FIFO, SPI slave with a small register file.
// Not yet included: field clock input, timestamps for type A, type B tag phase tracking.
// Registers (SPI): 0 ctrl {bit3 re-arm (self clearing, restarts the detectors), bit2 flush (self clearing), bit1 run, bit0 mode: 0 = A, 1 = B}   1 margin (default 4)
//   2 FIFO level [7:0]   3 {overflow, 6'b0, level[8]}   4 id = 0xA5   5 drop_on (x4 -> 10 bit, default 32)
//   6 drop_off (x4, default 16)   7 irq level in words (default 32)   8 gateware version
//   9 {seq, activity}   10 clip count (0..15) of the last 8192-sample interval (inputs for the gain control in the RP2040)
module top_sniffer (
    input  wire       clk,         // 13.56 MHz, pin 47 (also the ADC clock source)
    input  wire [9:0] adc_d,
    input  wire       adc_otr,
    output wire       adc_clk,
    input  wire       spi_cs_n,
    input  wire       spi_sck,
    input  wire       spi_mosi,
    output wire       spi_miso,
    output wire       irq
);
    localparam VERSION = 8'h02;
    assign adc_clk = clk;

    reg [3:0] rstc = 4'd0;
    always @(posedge clk) if (~&rstc) rstc <= rstc + 4'd1;
    wire rst_p = ~&rstc;

    reg [9:0] s;
    always @(posedge clk) s <= adc_d;

    // register file
    reg [7:0] r_ctrl = 8'h00, r_margin = 8'd4, r_on = 8'd32, r_off = 8'd16, r_irq = 8'd32;
    wire        mode = r_ctrl[0];
    wire        run  = r_ctrl[1];
    wire        rst_d = rst_p | ~run | r_ctrl[3];      // bit 3 = re-arm: restarts the detectors (new idle calibration) without clearing the FIFO
    wire [9:0]  level; wire f_empty, f_ovf;
    wire        rg_wr; wire [5:0] rg_wa, rg_ra; wire [7:0] rg_wd;
    reg  [7:0]  rg_rd;
    wire        mon_act, mon_seq; wire [3:0] mon_clip;
    always @(*) case (rg_ra)
        6'd0: rg_rd = {5'b0, r_ctrl[2:0]} & 8'h03;
        6'd1: rg_rd = r_margin;
        6'd2: rg_rd = level[7:0];
        6'd3: rg_rd = {f_ovf, 5'b0, level[9:8]};
        6'd4: rg_rd = 8'hA5;
        6'd5: rg_rd = r_on;
        6'd6: rg_rd = r_off;
        6'd7: rg_rd = r_irq;
        6'd8: rg_rd = VERSION;
        6'd9: rg_rd = {6'b0, mon_seq, mon_act};
        6'd10: rg_rd = {4'b0, mon_clip};
        default: rg_rd = 8'h00;
    endcase
    always @(posedge clk) begin
        r_ctrl[2] <= 1'b0;                       // flush is a pulse
        r_ctrl[3] <= 1'b0;                       // re-arm is a pulse
        if (rg_wr) case (rg_wa)
            6'd0: r_ctrl <= rg_wd;
            6'd1: r_margin <= rg_wd;
            6'd5: r_on <= rg_wd;
            6'd6: r_off <= rg_wd;
            6'd7: r_irq <= rg_wd;
            default: ;
        endcase
    end

    // detector blocks
    wire [14:0] amp; wire amp_v; wire signed [14:0] wi, wq;
    iq_corr #(.W(10)) u_iq (.clk(clk), .rst(rst_d), .sample(s), .amp(amp), .valid(amp_v), .i_out(wi), .q_out(wq));
    wire tick, tick_v, cal_t; wire [14:0] thr;
    tag_a_det u_tag (.clk(clk), .rst(rst_d), .margin(r_margin), .amp(amp), .valid(amp_v), .tick(tick), .tick_valid(tick_v), .calibrated(cal_t), .thr(thr));
    wire car, wp, wp_v, cal_r;
    reader_a_det #(.W(10)) u_ra (.clk(clk), .rst(rst_d), .sample(s), .drop_on({r_on, 2'b00}), .drop_off({r_off, 2'b00}), .carrier(car), .win_pause(wp), .win_valid(wp_v), .calibrated(cal_r));
    wire ev_v, ev_d, cal_b; wire [15:0] ev_t;
    reader_b_edge #(.W(10)) u_rb (.clk(clk), .rst(rst_d), .sample(s), .edge_valid(ev_v), .edge_dir(ev_d), .edge_time(ev_t), .calibrated(cal_b));

    reg [6:0] hold_cnt;                           // 56 windows (about 7 etu = the minimum TR0 guard time) after every reader edge
    always @(posedge clk) begin
        if (rst_d) hold_cnt <= 7'd0;
        else if (ev_v) hold_cnt <= 7'd56;
        else if (amp_v && hold_cnt != 7'd0) hold_cnt <= hold_cnt - 7'd1;
    end
    wire t_sof, t_bit, t_bitv, t_end; wire [8:0] t_sofw; wire [3:0] t_endnb; wire [7:0] t_endacc;
    tag_b_demod u_tb (.clk(clk), .rst(rst_d), .win_valid(amp_v), .wi(wi), .wq(wq), .tick_valid(tick_v), .tick(tick), .hold(hold_cnt != 7'd0),
                      .sof_ev(t_sof), .sof_win(t_sofw), .bit_ev(t_bit), .bit_val(t_bitv), .end_ev(t_end), .end_nb(t_endnb), .end_acc(t_endacc));

    agc_mon u_mon (.clk(clk), .rst(rst_d), .sample(s), .otr(adc_otr), .act_ev((wp_v & wp) | (tick_v & tick) | ev_v),
                   .activity(mon_act), .clip_q(mon_clip), .seq(mon_seq));

    // packer -> FIFO -> SPI
    wire wr_en; wire [15:0] wr_data;
    event_pack u_pk (.clk(clk), .rst(rst_d), .mode(mode), .win_valid(wp_v), .win_pause(wp), .tick_valid(tick_v), .tick(tick),
                     .ev_valid(ev_v), .ev_dir(ev_d), .ev_time(ev_t),
                     .sof_ev(t_sof), .sof_win(t_sofw), .bit_ev(t_bit), .bit_val(t_bitv), .end_ev(t_end), .end_nb(t_endnb), .end_acc(t_endacc), .wr_en(wr_en), .wr_data(wr_data));
    wire f_rd; wire [15:0] f_dout;
    fifo16 #(.AW(9)) u_fifo (.clk(clk), .rst(rst_p), .clear(~run | r_ctrl[2]), .wr_en(wr_en), .wr_data(wr_data), .rd_en(f_rd),
                             .rd_data(f_dout), .level(level), .empty(f_empty), .overflow(f_ovf));
    spi_slave u_spi (.clk(clk), .rst(rst_p), .cs_n_i(spi_cs_n), .sck_i(spi_sck), .mosi_i(spi_mosi), .miso(spi_miso),
                     .fifo_rd(f_rd), .fifo_dout(f_dout), .fifo_empty(f_empty),
                     .reg_wr(rg_wr), .reg_waddr(rg_wa), .reg_wdata(rg_wd), .reg_raddr(rg_ra), .reg_rdata(rg_rd));
    assign irq = (level >= {2'b0, r_irq}) && (r_irq != 8'd0);
endmodule
