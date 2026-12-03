// Top level (work in progress): ADC input, detector blocks, event packer, FIFO, SPI slave with a small register file.
// Two clock domains: the detectors and the packer run on the 13.56 MHz clock `clk` (also the ADC clock); the FIFO, the SPI slave and the register file run on the
// 81.36 MHz PLL clock `clk_f` (6 x clk) so that the SPI clock can be up to about 13 MHz (SCK is oversampled; the old 13.56 MHz design was limited to 2 MHz).
// Crossings: packer words -> FIFO: toggle on write + data held for 6 fast clocks; control bits (run, mode, margin, thresholds): 2 flip-flop synchronisers (quasi static);
// re-arm: toggle; status bits (activity, clip count): 2 flip-flop synchronisers.
// Card emulation (type A tag): emu_core drives `load_mod` (load modulation switch). Registers 16..31, see below. Not yet included: field clock input, timestamps for type A, type B tag phase tracking.
// Registers (SPI): 0 ctrl {bit7 os2 (ADC clock 27.12 MHz, or 40.68 MHz with register 14 bit 0, two or three samples averaged per detector sample, 3 dB less ADC noise; re-arm after changing it), bit6 detune (pin `detune_sw` high: the switched tuning capacitor C76 is connected, emulation tuning; also high while the card emulation is enabled), bit5 auto (dual mode: the tag side of the protocol that is not on the air is switched off, see proto_detect.v state), bit4 dual (type A and B words in one stream, see stream_mux.v), bit3 re-arm (self clearing, restarts the detectors), bit2 flush (self clearing), bit1 run, bit0 mode: 0 = A, 1 = B (ignored in dual mode)}   1 margin (default 4)
//   2 FIFO level [7:0]   3 {overflow, 6'b0, level[8]}   4 id = 0xA5   5 drop_on (x4 -> 10 bit, default 32)
//   6 drop_off (x4, default 16)   7 irq level (fixed 32 words, reads 32)   8 gateware version
//   9 {dual queue overflow, seq, activity}   10 clip count (0..15) of the last 8192-sample interval (inputs for the gain control in the RP2040)
//   11 protocol detection {2'b0, state[1:0] (0 unknown, 1 A, 2 B: type of the last reader frame), valid, last, seen B, seen A} (last: 1 = latest evidence was type B)   12 type A evidence count (saturates at 255)   13 type B evidence count (saturates at 255)
//      (detection only, see rtl/proto_detect.v; the counters are cleared by a re-arm)
//   16 emulation control {bit2 monitor (forward layer 3 frames too), bit1 7 byte UID, bit0 enable; with enable the sniffer packer is off, the FIFO carries emulation words}
//   17 ATQA low   18 ATQA high   19 SAK   20..26 UID bytes 0..6   27 frame delay adjust (signed, clocks, default 0)
//   28 (write) push one byte into the answer buffer   29 (write) {bit2 clear buffer / cancel, bit1 append CRC_A, bit0 go}
//   30 (read) emulation status {rx active, frame error, rx overflow, answer pending, tx busy, state[2:0]}   31 (write) {bit2 clear sticky, bit1 state idle, bit0 state halt}
//   Several register writes may follow each other inside one chip select (the SPI slave takes the next word as a new command after a write).
//   FIFO words in emulation mode: {4'hE, flags, 1'b0, nbytes} header of a received frame (flags: bit0 short frame, bit1 parity error, bit2 CRC ok, bit3 handled in hardware),
//   then the frame bytes two per word {byte 2k+1, byte 2k}.
module top_sniffer (
    input  wire       clk,         // 13.56 MHz, clock pin CLK2 = pin 24 (also the ADC clock source)
    input  wire [9:0] adc_d,
    input  wire       adc_otr,
    output wire       adc_clk,
    input  wire       field_clk,     // carrier comparator (LMV7219), used for the field-locked ADC sampling (fl_sampler.v)
    input  wire       spi_cs_n,
    input  wire       spi_sck,
    input  wire       spi_mosi,
    output wire       spi_miso,
    output wire       irq,
    output wire       load_mod,    // card emulation: load modulation switch (high = load on)
    input  wire       gain_a,      // gain select lines of the 74HC4052 (driven by the RP2040), read only: register 15 (pins 49 / 50 through 1k, nets GAIN_A_F / GAIN_B_F)
    input  wire       gain_b,
    output wire       detune_sw    // switched tuning capacitor of the antenna (high = connected); low while the FPGA is unconfigured (pull-down on the board)
);
    localparam VERSION = 8'h0A;

    // ---------------------------------------------------------------- clocks and resets
    reg [3:0] rstc = 4'd0;
    always @(posedge clk) if (~&rstc) rstc <= rstc + 4'd1;
    wire rst_p = ~&rstc;                                     // power-on reset of the 13.56 MHz domain

    wire clk_f, pll_lock, pll_fb;
    pll1 u_pll (.clkin(clk), .clkfb(pll_fb), .pllen(1'b1), .resetn(1'b1), .clkout0en(1'b1), .clkout1en(1'b0), .clkout2en(1'b0), .clkout3en(1'b0), .clkout4en(1'b0),
                .clkout0(clk_f), .clkout1(), .clkout2(), .clkout3(), .clkout4(), .clkfbout(pll_fb), .lock(pll_lock));
    reg [1:0] rsf = 2'b11;
    always @(posedge clk_f) rsf <= {rsf[0], rst_p | ~pll_lock};
    wire rst_f = rsf[1];                                     // reset of the fast domain


    // ---------------------------------------------------------------- fast domain: register file, FIFO, SPI
    reg [7:0] r_ctrl = 8'h00, r_margin = 8'd4, r_on = 8'd32, r_off = 8'd16;
    reg [1:0] gain_s1 = 2'b00, gain_s2 = 2'b00;                 // synchroniser of the gain select inputs
    always @(posedge clk_f) begin gain_s1 <= {gain_b, gain_a}; gain_s2 <= gain_s1; end
    reg r_os3 = 1'b0;                                 // register 14 bit 0: with os2, three samples at 40.68 MS/s instead of two at 27.12 MS/s
    reg [9:0] cap_rd_f1, cap_rd_f2; reg cap_done_f1, cap_done_f2;
    wire [2:0] fl_e, fl_sel; wire fl_act;
    reg [2:0] r_evsel = 3'd0; reg [7:0] r_post = 8'd0;
    reg [3:0] cap_dbg_f1, cap_dbg_f2; reg [39:0] em_cnt_f1, em_cnt_f2; reg [10:0] cap_wa_f1, cap_wa_f2;      // declared early: the register read mux uses them
    reg r_cap = 1'b0; reg [6:0] r_cap_len = 7'd5; reg [10:0] r_capa = 11'd0;     // debug sample capture (registers 32..37)
    reg r_fl = 1'b0, r_man = 1'b0, r_frac = 1'b0; reg [2:0] r_k = 3'd0;      // field-locked sampling (register 39): bit5 relative pause thresholds (sniffer, see reader_a_det frac), bit3 enable, bit4 manual phase, bits 2:0 offset k (or the phase)
    reg [3:0] r_em = 4'd0; reg [7:0] r_atqa0 = 8'h04, r_atqa1 = 8'h00, r_sak = 8'h20, r_adj = 8'd0;
    reg [55:0] r_uid = 56'h0000_0000_0000_00; reg [7:0] em_st_f1, em_st_f2;
    reg txw_t = 1'b0, txc_t = 1'b0, cmd_t = 1'b0; reg [7:0] txw_d, txc_d, cmd_d;     // pulses to the slow domain: toggle plus data held
    wire [9:0]  level; wire f_empty, f_ovf;
    wire        rg_wr; wire [5:0] rg_wa, rg_ra; wire [7:0] rg_wd;
    reg  [7:0]  rg_rd;
    wire        mon_act, mon_seq; wire [3:0] mon_clip;       // slow domain status
    wire        mx_ovf; reg [1:0] mxo_f;                     // dual mode: stream_mux queue overflow (sticky), synchronised
    wire [7:0]  pd_ag, pd_bg; wire pd_sa, pd_sb, pd_lb; wire [1:0] pd_st;      // protocol detector (slow domain): Gray counters and flags
    wire [7:0]  em_status;
    reg [1:0]   act_f, seq_f; reg [3:0] clip_f1, clip_f2;     // synchronised copies
    reg [7:0]   pag1, pag2, pbg1, pbg2; reg [2:0] pfl1, pfl2; reg [1:0] pst1, pst2;   // protocol detector: Gray counters and {last, seen B, seen A} (two flip-flop synchronisers; one bit changes per count)
    function [7:0] g2b(input [7:0] g);                       // Gray code to binary
        begin g2b[7] = g[7]; g2b[6] = g[7]^g[6]; g2b[5] = g[7]^g[6]^g[5]; g2b[4] = g[7]^g[6]^g[5]^g[4]; g2b[3] = g[7]^g[6]^g[5]^g[4]^g[3];
              g2b[2] = g[7]^g[6]^g[5]^g[4]^g[3]^g[2]; g2b[1] = g[7]^g[6]^g[5]^g[4]^g[3]^g[2]^g[1]; g2b[0] = ^g; end
    endfunction
    always @(posedge clk_f) begin
        mxo_f <= {mxo_f[0], mx_ovf}; act_f <= {act_f[0], mon_act}; seq_f <= {seq_f[0], mon_seq}; clip_f1 <= mon_clip; clip_f2 <= clip_f1;
        em_st_f1 <= em_status; em_st_f2 <= em_st_f1;
        pag1 <= pd_ag; pag2 <= pag1; pbg1 <= pd_bg; pbg2 <= pbg1; pfl1 <= {pd_lb, pd_sb, pd_sa}; pfl2 <= pfl1; pst1 <= pd_st; pst2 <= pst1;
    end
    always @(*) case (rg_ra)
        6'd0: rg_rd = {r_ctrl[7:4], 2'b0, r_ctrl[1:0]};
        6'd1: rg_rd = r_margin;
        6'd2: rg_rd = level[7:0];
        6'd3: rg_rd = {f_ovf, 5'b0, level[9:8]};
        6'd4: rg_rd = 8'hA5;
        6'd5: rg_rd = r_on;
        6'd6: rg_rd = r_off;
        6'd7: rg_rd = 8'd32;                                 // IRQ level, fixed (reads 32)
        6'd8: rg_rd = VERSION;
        6'd9: rg_rd = {5'b0, mxo_f[1], seq_f[1], act_f[1]};
        6'd10: rg_rd = {4'b0, clip_f2};
        6'd11: rg_rd = {2'b0, pst2, |pfl2[1:0], pfl2[2], pfl2[1], pfl2[0]};
        6'd12: rg_rd = g2b(pag2);
        6'd13: rg_rd = g2b(pbg2);
        6'd14: rg_rd = {7'b0, r_os3};
        6'd15: rg_rd = {6'b0, gain_s2[1], gain_s2[0]};          // levels of the gain select lines (bit0 GAIN_A, bit1 GAIN_B)
        6'd16: rg_rd = {4'b0, r_em};
        6'd17: rg_rd = r_atqa0;
        6'd18: rg_rd = r_atqa1;
        6'd19: rg_rd = r_sak;
        6'd20: rg_rd = r_uid[7:0];
        6'd21: rg_rd = r_uid[15:8];
        6'd22: rg_rd = r_uid[23:16];
        6'd23: rg_rd = r_uid[31:24];
        6'd24: rg_rd = r_uid[39:32];
        6'd25: rg_rd = r_uid[47:40];
        6'd26: rg_rd = r_uid[55:48];
        6'd27: rg_rd = r_adj;
        6'd30: rg_rd = em_st_f2;
        6'd32: rg_rd = {4'b0, cap_dbg_f2[3], cap_dbg_f2[1:0], cap_done_f2};
        6'd35: rg_rd = cap_rd_f2[7:0];
        6'd36: rg_rd = {6'b0, cap_rd_f2[9:8]};
        6'd37: rg_rd = {1'b0, r_cap_len};
        6'd38: rg_rd = {fl_act, 1'b0, fl_sel, fl_e};
        6'd43: rg_rd = em_cnt_f2[7:0];
        6'd44: rg_rd = em_cnt_f2[15:8];
        6'd45: rg_rd = em_cnt_f2[23:16];
        6'd46: rg_rd = em_cnt_f2[31:24];
        6'd47: rg_rd = em_cnt_f2[39:32];
        6'd40: rg_rd = cap_wa_f2[7:0];
        6'd41: rg_rd = {5'b0, cap_wa_f2[10:8]};
        6'd39: rg_rd = {2'b0, r_frac, r_man, r_fl, r_k};
        default: rg_rd = 8'h00;
    endcase
    reg rearm_t = 1'b0;                                      // toggles at every re-arm request
    always @(posedge clk_f) begin
        r_ctrl[2] <= 1'b0;                                   // flush is a pulse
        r_ctrl[3] <= 1'b0;                                   // re-arm is a pulse (seen by the slow domain through rearm_t)
        if (rg_wr) case (rg_wa)
            6'd0: begin r_ctrl <= rg_wd; if (rg_wd[3]) rearm_t <= ~rearm_t; end
            6'd1: r_margin <= rg_wd;
            6'd5: r_on <= rg_wd;
            6'd6: r_off <= rg_wd;
            6'd14: r_os3 <= rg_wd[0];
            6'd16: r_em <= rg_wd[3:0];
            6'd17: r_atqa0 <= rg_wd;
            6'd18: r_atqa1 <= rg_wd;
            6'd19: r_sak <= rg_wd;
            6'd20: r_uid[7:0] <= rg_wd;
            6'd21: r_uid[15:8] <= rg_wd;
            6'd22: r_uid[23:16] <= rg_wd;
            6'd23: r_uid[31:24] <= rg_wd;
            6'd24: r_uid[39:32] <= rg_wd;
            6'd25: r_uid[47:40] <= rg_wd;
            6'd26: r_uid[55:48] <= rg_wd;
            6'd27: r_adj <= rg_wd;
            6'd28: begin txw_d <= rg_wd; txw_t <= ~txw_t; end
            6'd29: begin txc_d <= rg_wd; txc_t <= ~txc_t; end
            6'd32: r_cap <= rg_wd[0];
            6'd33: r_capa[7:0] <= rg_wd;
            6'd34: r_capa[10:8] <= rg_wd[2:0];
            6'd37: r_cap_len <= rg_wd[6:0];
            6'd42: r_evsel <= rg_wd[2:0];
            6'd43: r_post <= rg_wd;              // capture: samples after the trigger = 64 + 8 * value
            6'd39: begin r_k <= rg_wd[2:0]; r_fl <= rg_wd[3]; r_man <= rg_wd[4]; r_frac <= rg_wd[5]; end
            6'd31: begin cmd_d <= rg_wd; cmd_t <= ~cmd_t; end
            default: ;
        endcase
    end
    wire run_f = r_ctrl[1];
    assign detune_sw = r_ctrl[6] | r_em[0];                  // static output, no synchroniser needed

    // packer -> FIFO crossing (slow -> fast): toggle plus data that stays stable for 6 fast clocks
    wire wr_en; wire [15:0] wr_data;
    reg wt = 1'b0; reg [15:0] wd_h;                          // data holding register: valid from the toggle until the next write (at least one slow clock)
    always @(posedge clk) if (wr_en) begin wt <= ~wt; wd_h <= wr_data; end
    reg [2:0] wt_f = 3'b000;
    always @(posedge clk_f) wt_f <= {wt_f[1:0], wt};
    wire wr_pulse = wt_f[2] ^ wt_f[1];

    wire f_rd; wire [15:0] f_dout;
    fifo16 #(.AW(9)) u_fifo (.clk(clk_f), .rst(rst_f), .clear(~run_f | r_ctrl[2]), .wr_en(wr_pulse), .wr_data(wd_h), .rd_en(f_rd),
                             .rd_data(f_dout), .level(level), .empty(f_empty), .overflow(f_ovf));
    spi_slave u_spi (.clk(clk_f), .rst(rst_f), .cs_n_i(spi_cs_n), .sck_i(spi_sck), .mosi_i(spi_mosi), .miso(spi_miso),
                     .fifo_rd(f_rd), .fifo_dout(f_dout), .fifo_empty(f_empty),
                     .reg_wr(rg_wr), .reg_waddr(rg_wa), .reg_wdata(rg_wd), .reg_raddr(rg_ra), .reg_rdata(rg_rd));
    assign irq = |level[9:5];                                // FIFO holds at least 32 words

    // ADC clock and sample path. Normal: adc_clk = clk (13.56 MHz), one sample per detector clock. Oversampling (ctrl bit 7, `os2`): adc_clk = 27.12 MHz (clk_f / 3, rising edges at phase 0 and 3 of a
    // 6 phase counter, high for one fast clock = 12 ns, low for two = 25 ns, the MS9280 needs at least 10 ns each), two samples are averaged to one sample per detector clock (model: model/os2x_test.py).
    // The phase counter is aligned to clk once (a fixed phase for the whole run, the PLL keeps the 6:1 relation), each sample is taken two fast clocks (25 ns) after the edge that launched it
    // (the ADC output delay is below that), the average changes at a fast clock edge 2 or 4 clocks away from the clk edge that takes it over. Switch the bit and then re-arm (the clock mux may glitch once).
    // x3 (experimental, register 14 bit 0 with ctrl bit 7): adc_clk = 40.68 MHz (clk_f / 2, 50 %, 12.3 ns each phase; 16 % above the 35 MS/s of the datasheet, ENOB at that rate unknown), launch edges at phase 0, 2, 4,
    // three samples are summed and scaled by 683/2048 (about 1/3).
    reg  [2:0] ph = 3'd0, cq = 3'b000; reg ph_sync = 1'b0, clk27 = 1'b0, clk40 = 1'b0;
    reg  [9:0] cap_a, cap_b; reg [11:0] av;
    // Card emulation: the ADC clock is not locked to the reader carrier (the 13.56 MHz oscillator is a few ppm off, so a single sample per carrier cycle beats through the carrier phase: the code sweeps
    // rail to rail in about 10 ms and a pause can no longer be told from the carrier). With the three samples per cycle of the 40.68 MHz mode (120 degrees apart) the spread max - min is nearly
    // independent of the phase (1.5 .. 1.73 x the amplitude, rail to rail when the signal clips) and drops to the noise floor in a pause: that is what the pause detector gets while emulating.
    // Version 2: 20.34 MHz ADC clock (clk_f / 4, within the 35 MS/s of the ADC; 1.5 samples per carrier cycle, so three consecutive samples are 0, 120 and 240 degrees apart in carrier phase, in some order).
    // The 40.68 MHz variant showed a residual twice-per-beat dip (the ADC does not deliver three independent samples at that rate).
    reg  [1:0] q4 = 2'd0; reg clk20 = 1'b0; reg [9:0] w0, w1, e20, e20s;
    wire [9:0] mx_ab = (adc_d > w0) ? adc_d : w0, mn_ab = (adc_d > w0) ? w0 : adc_d;
    wire [9:0] mx_3 = (mx_ab > w1) ? mx_ab : w1, mn_3 = (mn_ab < w1) ? mn_ab : w1;
    always @(posedge clk_f) begin
        cq <= {cq[1:0], clk};
        if (!ph_sync && cq[1] && !cq[2]) begin ph <= 3'd0; ph_sync <= 1'b1; end
        else ph <= (ph == 3'd5) ? 3'd0 : ph + 3'd1;
        clk27 <= (ph == 3'd5) || (ph == 3'd2);
        clk40 <= ph[0];
        if (ph == 3'd1) cap_a <= adc_d;
        if (ph == 3'd3) cap_b <= adc_d;
        if (ph == 3'd4 && !r_os3) av <= {2'b0, cap_a} + {2'b0, adc_d};
        if (ph == 3'd5 &&  r_os3) av <= {2'b0, cap_a} + {2'b0, cap_b} + {2'b0, adc_d};
        q4 <= q4 + 2'd1;
        clk20 <= (q4 == 2'd1) || (q4 == 2'd2);                 // high while q4 = 2, 3: rising edge at the entry of q4 = 2
        if (q4 == 2'd3) begin w0 <= adc_d; w1 <= w0; e20 <= mx_3 - mn_3; end   // sample taken two fast clocks (25 ns) after its launch edge
        if (ph == 3'd2) e20s <= e20;                           // second stage: changes 2..4 fast clocks away from the clk edge that takes it over
    end
    wire fl_clk; wire [9:0] fl_s;
    fl_sampler u_fl (.clk_f(clk_f), .ph(ph), .fclk(field_clk), .adc_d(adc_d), .k(r_k), .man(r_man), .adc_clk_o(fl_clk), .s_stage(fl_s), .e_f(fl_e), .sel(fl_sel), .active(fl_act));
    wire emu_f = r_em[3];                                    // experimental: envelope mode (20.34 MHz ADC clock, phase independent spread of three samples, tracking baseline in the pause detector); off by default
    wire os2_f = r_ctrl[7];
    assign adc_clk = r_fl ? fl_clk : (emu_f ? clk20 : (os2_f ? (r_os3 ? clk40 : clk27) : clk));
    reg [1:0] os2_s = 2'b00, os3_s = 2'b00, emv_s = 2'b00, fls_s = 2'b00, frc_s = 2'b00;
    always @(posedge clk) begin os2_s <= {os2_s[0], os2_f}; os3_s <= {os3_s[0], r_os3}; emv_s <= {emv_s[0], emu_f}; fls_s <= {fls_s[0], r_fl}; frc_s <= {frc_s[0], r_frac}; end
    wire [11:0] av_r = av + 12'd1;                           // rounded average of two samples
    wire [20:0] av3  = av * 10'd683 + 21'd1024;               // sum of three samples / 3, rounded (3069 * 683 + 1024 < 2^21)
    reg [9:0] s;
    always @(posedge clk) s <= fls_s[1] ? fl_s : emv_s[1] ? e20s : (os2_s[1] ? (os3_s[1] ? av3[20:11] : av_r[10:1]) : adc_d);

    // ---------------------------------------------------------------- slow domain: synchronised controls and the detectors
    reg [1:0] run_s = 2'b00, mode_s = 2'b00, dual_s = 2'b00, auto_s = 2'b00; reg [2:0] rearm_s = 3'b000;
    reg [7:0] mg2, on2, off2;                                // quasi-static values: one register stage in the slow domain (they are written long before they are used)
    always @(posedge clk) begin
        run_s <= {run_s[0], run_f}; mode_s <= {mode_s[0], r_ctrl[0]}; dual_s <= {dual_s[0], r_ctrl[4]}; auto_s <= {auto_s[0], r_ctrl[5]}; rearm_s <= {rearm_s[1:0], rearm_t};
        mg2 <= r_margin; on2 <= r_on; off2 <= r_off;
    end
    wire rearm_p = rearm_s[2] ^ rearm_s[1];
    wire mode  = mode_s[1];
    wire dual  = dual_s[1];
    wire auto  = auto_s[1] & dual_s[1];           // automatic choice of the tag side, dual mode only
    wire rst_d = rst_p | ~run_s[1] | rearm_p;                // re-arm restarts the detectors (new idle calibration) without clearing the FIFO

    wire [14:0] amp; wire amp_v; wire signed [14:0] wi, wq;
    iq_corr #(.W(10)) u_iq (.clk(clk), .rst(rst_d), .sample(s), .amp(amp), .valid(amp_v), .i_out(wi), .q_out(wq));
    wire tick, tick_v, cal_t; wire [14:0] thr;
    tag_a_det u_tag (.clk(clk), .rst(rst_d), .margin(mg2), .amp(amp), .valid(amp_v), .tick(tick), .tick_valid(tick_v), .calibrated(cal_t), .thr(thr));
    wire car, wp, wp_v, cal_r;
    reader_a_det #(.W(10)) u_ra (.clk(clk), .rst(rst_d), .sample(s), .drop_on({on2, 2'b00}), .drop_off({off2, 2'b00}), .refr(fls_s[1] | emv_s[1]), .track(emv_s[1] | (frc_s[1] & fls_s[1])), .frac(frc_s[1] & fls_s[1]), .carrier(car), .win_pause(wp), .win_valid(wp_v), .calibrated(cal_r));
    // debug capture trigger 4: end of a reader frame seen by the sniffer's type A detector (320 clocks without a pause after a pause: the longest gap inside a type A frame is 256)
    // 5: only if the frame had 6 or more pauses (REQA is 7), 6: 14 or more (long frames; the 151 us window then holds their end)
    // (on the board triggers 5 and 6 never fired, 2026-12-03, cause not found; trigger 4 with a host side filter works)
    reg car_q = 1'b1, gact = 1'b0, sn_eof = 1'b0, sn_eof6 = 1'b0, sn_eof14 = 1'b0; reg [8:0] gcnt = 9'd0; reg [4:0] pcnt = 5'd0;
    always @(posedge clk) begin
        car_q <= car; sn_eof <= 1'b0; sn_eof6 <= 1'b0; sn_eof14 <= 1'b0;
        if (car_q & ~car) begin gcnt <= 9'd0; gact <= 1'b1; if (pcnt != 5'd31) pcnt <= pcnt + 5'd1; end
        else if (gact) begin
            gcnt <= gcnt + 9'd1;
            if (gcnt == 9'd320) begin gact <= 1'b0; sn_eof <= 1'b1; sn_eof6 <= (pcnt >= 5'd6); sn_eof14 <= (pcnt >= 5'd14); pcnt <= 5'd0; end
        end
    end
    wire ev_v, ev_d, cal_b; wire [15:0] ev_t; wire pd_ap;
    reader_b_edge #(.W(10)) u_rb (.clk(clk), .rst(rst_d), .sample(s), .unlock(pd_ap), .edge_valid(ev_v), .edge_dir(ev_d), .edge_time(ev_t), .calibrated(cal_b));
    reg [6:0] hold_cnt;                           // 56 windows (about 7 etu = the minimum TR0 guard time) after every reader edge

    always @(posedge clk) begin
        if (rst_d) hold_cnt <= 7'd0;
        else if (ev_v) hold_cnt <= 7'd56;
        else if (amp_v && hold_cnt != 7'd0) hold_cnt <= hold_cnt - 7'd1;
    end
    wire t_sof, t_bit, t_bitv, t_end; wire [8:0] t_sofw; wire [3:0] t_endnb; wire [7:0] t_endacc;
    tag_b_demod u_tb (.clk(clk), .rst(rst_d), .win_valid(amp_v), .wi(wi), .wq(wq), .tick_valid(tick_v), .tick(tick), .hold(hold_cnt != 7'd0),
                      .sof_ev(t_sof), .sof_win(t_sofw), .bit_ev(t_bit), .bit_val(t_bitv), .end_ev(t_end), .end_nb(t_endnb), .end_acc(t_endacc));

    proto_detect u_pd (.clk(clk), .rst(rst_d), .cal(cal_r & cal_b), .car(car), .ev_v(ev_v), .ev_d(ev_d), .ev_t(ev_t),
                       .a_gray(pd_ag), .b_gray(pd_bg), .seen_a(pd_sa), .seen_b(pd_sb), .last_b(pd_lb), .st(pd_st), .a_pulse(pd_ap));

    agc_mon u_mon (.clk(clk), .rst(rst_d), .sample(s), .otr(adc_otr), .act_ev((wp_v & wp) | (tick_v & tick) | ev_v),
                   .activity(mon_act), .clip_q(mon_clip), .seq(mon_seq));

    // two packers run side by side (each keeps its own word format, constant `mode` removes the logic of the other one); single mode sends the words of one of them,
    // dual mode merges both through stream_mux, which puts a marker word (16'hF000 = type A, 16'hF001 = type B) in front of every change of the stream
    wire pka_en, pkb_en; wire [15:0] pka_d, pkb_d;
    // automatic choice of the tag side: while the last reader frame was type B the type A tag detector is muted, while it was type A the type B tag demodulator is muted
    // (the answer of a card always follows the reader frame, whose evidence is complete before the answer starts; the reader side is never gated)
    wire gate_a = auto & (pd_st == 2'd2);
    wire gate_b = auto & (pd_st == 2'd1);
    event_pack u_pka (.clk(clk), .rst(rst_d), .mode(1'b0), .win_valid(wp_v), .win_pause(wp), .tick_valid(tick_v), .tick(tick & ~gate_a),
                      .ev_valid(ev_v), .ev_dir(ev_d), .ev_time(ev_t),
                      .sof_ev(t_sof), .sof_win(t_sofw), .bit_ev(t_bit), .bit_val(t_bitv), .end_ev(t_end), .end_nb(t_endnb), .end_acc(t_endacc), .wr_en(pka_en), .wr_data(pka_d));
    event_pack u_pkb (.clk(clk), .rst(rst_d), .mode(1'b1), .win_valid(wp_v), .win_pause(wp), .tick_valid(tick_v), .tick(tick),
                      .ev_valid(ev_v), .ev_dir(ev_d), .ev_time(ev_t),
                      .sof_ev(t_sof & ~gate_b), .sof_win(t_sofw), .bit_ev(t_bit & ~gate_b), .bit_val(t_bitv), .end_ev(t_end & ~gate_b), .end_nb(t_endnb), .end_acc(t_endacc), .wr_en(pkb_en), .wr_data(pkb_d));
    wire mx_en; wire [15:0] mx_d;
    stream_mux u_mx (.clk(clk), .rst(rst_d | ~dual), .a_en(pka_en), .a_data(pka_d), .b_en(pkb_en), .b_data(pkb_d), .wr_en(mx_en), .wr_data(mx_d), .ovf(mx_ovf));
    wire        pk_wr_en   = dual ? mx_en : (mode ? pkb_en : pka_en);
    wire [15:0] pk_wr_data = dual ? mx_d  : (mode ? pkb_d  : pka_d);

    // ---------------------------------------------------------------- card emulation (type A tag)
    reg [1:0] em_en_s = 2'b00, em_mon_s = 2'b00, em_u7_s = 2'b00; reg [2:0] txw_s = 3'b000, txc_s = 3'b000, cmd_s = 3'b000;
    reg [15:0] e_atqa; reg [7:0] e_sak, e_adj; reg [55:0] e_uid;                // quasi-static values: one register stage
    always @(posedge clk) begin
        em_en_s <= {em_en_s[0], r_em[0]}; em_u7_s <= {em_u7_s[0], r_em[1]}; em_mon_s <= {em_mon_s[0], r_em[2]};
        txw_s <= {txw_s[1:0], txw_t}; txc_s <= {txc_s[1:0], txc_t}; cmd_s <= {cmd_s[1:0], cmd_t};
        e_atqa <= {r_atqa1, r_atqa0}; e_sak <= r_sak; e_adj <= r_adj; e_uid <= r_uid;
    end
    // debug sample capture: control values slow -> fast through two flip-flops (quasi static), result back through two flip-flops (read after the data is stable)
    reg [1:0] cap_arm_s = 2'b00; reg [10:0] capa_s1, capa_s2; reg [6:0] caplen_s1, caplen_s2; wire [9:0] cap_rd; wire cap_done;
    always @(posedge clk) begin cap_arm_s <= {cap_arm_s[0], r_cap}; capa_s1 <= r_capa; capa_s2 <= capa_s1; caplen_s1 <= r_cap_len; caplen_s2 <= caplen_s1; end
    wire [3:0] cap_dbg;
    wire [39:0] em_cnt; always @(posedge clk) begin em_cnt_f1 <= em_cnt; em_cnt_f2 <= em_cnt_f1; end
    wire [6:0] em_txlen; wire [3:0] em_dbg_ev; reg [2:0] evsel_s1, evsel_s2; wire [10:0] cap_wa;
    sample_cap u_cap (.clk(clk), .arm(cap_arm_s[1]), .sample(s), .tx_busy(em_status[3]), .tx_len(em_txlen), .trig_len(caplen_s2), .post_x8(r_post), .ev(evsel_s2[2] ? (evsel_s2[1:0] == 2'd0 ? sn_eof : (evsel_s2[1:0] == 2'd1 ? sn_eof6 : sn_eof14)) : em_dbg_ev[evsel_s2[1:0]]), .ra(capa_s2), .rd(cap_rd), .done(cap_done), .wa_o(cap_wa), .dbg_o(cap_dbg));
    always @(posedge clk_f) begin cap_rd_f1 <= cap_rd; cap_rd_f2 <= cap_rd_f1; cap_done_f1 <= cap_done; cap_done_f2 <= cap_done_f1; cap_wa_f1 <= cap_wa; cap_wa_f2 <= cap_wa_f1; cap_dbg_f1 <= cap_dbg; cap_dbg_f2 <= cap_dbg_f1; end
    always @(posedge clk) begin evsel_s1 <= r_evsel; evsel_s2 <= evsel_s1; end
    wire em_en = em_en_s[1] & run_s[1];
    wire em_wr_en; wire [15:0] em_wr_data;
    emu_core u_em (.clk(clk), .rst(rst_p), .en(em_en), .mon(em_mon_s[1]), .uid7(em_u7_s[1]), .atqa(e_atqa), .sak(e_sak), .uid(e_uid), .fdt_adj(e_adj), .carrier(car),
                   .fw_wr(txw_s[2] ^ txw_s[1]), .fw_wdata(txw_d), .fw_ctl(txc_s[2] ^ txc_s[1]), .fw_cdata(txc_d), .fw_cmd(cmd_s[2] ^ cmd_s[1]), .fw_cmddata(cmd_d),
                   .mod(load_mod), .dbg_txlen(em_txlen), .dbg_cnt(em_cnt), .dbg_ev(em_dbg_ev), .wr_en(em_wr_en), .wr_data(em_wr_data), .status(em_status));
    assign wr_en   = em_en ? em_wr_en : pk_wr_en;
    assign wr_data = em_en ? em_wr_data : pk_wr_data;
endmodule
