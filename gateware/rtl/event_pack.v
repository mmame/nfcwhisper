// Packs detector outputs into 16-bit FIFO words. Own design.
// Mode A (mode=0): per 16-sample window one reader bit (1 = carrier present) and one tag bit. Seven windows -> word {2'b00, reader[6:0], tag[6:0]}
//   (oldest window in the MSB). Window 0 of the stream is the first window after the tag detector finished its calibration.
//   Idle suppression: a group without activity (all carrier, no tag) is sent as a normal word only for the first 5 groups after activity (the decoders need
//   the silence to see the end of a frame); further idle groups are counted and sent as one gap word {2'b01, count[13:0]} (= count idle windows) before the next group
//   with activity, or when 2340 groups (16380 windows) were counted; the count is in groups of 7 windows. Model: model/apack.py.
// Mode B (mode=1): words {type[2:0], payload[12:0]}
//   000 sync          payload = n[14:2], every 8192 samples (n = sample counter since start, n[12:0] = 0)
//   010 / 011         reader edge falling / rising, payload = sample time[12:0]; the receiver places it within -4096 .. +4095 of the last sync time (events lag their time by < 64 samples)
//   100               tag SOF found, payload = {window index[8:0], 4'b0000} (window index * 16 = sample time, modulo 8192)
//   101               8 tag ETU decisions, payload[7:0], oldest bit in the MSB (1 = phase of the unmodulated burst)
//   110               end of tag frame, payload[11:8] = number of valid bits in the last partial byte, payload[7:0] = those bits (right-aligned)
module event_pack (
    input  wire        clk,
    input  wire        rst,
    input  wire        mode,
    input  wire        win_valid,
    input  wire        win_pause,
    input  wire        tick_valid,
    input  wire        tick,
    input  wire        ev_valid,
    input  wire        ev_dir,
    input  wire [15:0] ev_time,
    input  wire        sof_ev,
    input  wire [8:0]  sof_win,
    input  wire        bit_ev,
    input  wire        bit_val,
    input  wire        end_ev,
    input  wire [3:0]  end_nb,
    input  wire [7:0]  end_acc,
    output reg         wr_en,
    output reg  [15:0] wr_data
);
    reg [6:0]  rd_sr, tg_sr;
    reg [2:0]  tcnt, idle_run;
    reg [11:0] idle_cnt;                // idle groups (7 windows each)
    reg        pend_v;
    reg [15:0] pend_data;
    reg [15:0] n;
    reg        sync_pend;
    reg [15:0] sync_n;
    wire [6:0] tg_n = {tg_sr[5:0], tick};
    wire       grp_idle = (rd_sr == 7'h7F) && (tg_n == 7'h00);
    wire [15:0] grp_data = {2'b00, rd_sr, tg_n};
    // mode B state
    reg        sof_p, byte_p, end_p;
    reg [8:0]  sof_w;
    reg [7:0]  bsr, byte_d;
    reg [2:0]  bcnt;
    reg [3:0]  end_nb_p;
    reg [7:0]  end_acc_p;
    wire [7:0] bsr_n = {bsr[6:0], bit_val};
    always @(posedge clk) begin
        wr_en <= 1'b0;
        if (rst) begin
            rd_sr <= 0; tg_sr <= 0; tcnt <= 0; idle_run <= 0; idle_cnt <= 0; pend_v <= 0; pend_data <= 0; n <= 0; sync_pend <= 0; sync_n <= 0; wr_data <= 0;
            sof_p <= 0; byte_p <= 0; end_p <= 0; sof_w <= 0; bsr <= 0; byte_d <= 0; bcnt <= 0; end_nb_p <= 0; end_acc_p <= 0;
        end else begin
            n <= n + 16'd1;
            if (!mode) begin
                if (pend_v) begin wr_en <= 1'b1; wr_data <= pend_data; pend_v <= 1'b0; end
                if (win_valid) rd_sr <= {rd_sr[5:0], ~win_pause};
                if (tick_valid) begin
                    tg_sr <= tg_n;
                    if (tcnt != 3'd6) tcnt <= tcnt + 3'd1;
                    else begin                                                // group of 7 windows complete
                        tcnt <= 3'd0;
                        if (grp_idle) begin
                            if (idle_run != 3'd5) begin wr_en <= 1'b1; wr_data <= grp_data; idle_run <= idle_run + 3'd1; end
                            else if (idle_cnt == 12'd2339) begin wr_en <= 1'b1; wr_data <= {2'b01, 14'd2340}; idle_cnt <= 12'd0; end
                            else idle_cnt <= idle_cnt + 12'd1;
                        end else begin
                            idle_run <= 3'd0;
                            if (idle_cnt != 12'd0) begin
                                wr_en <= 1'b1; wr_data <= {2'b01, 2'b00, idle_cnt}; idle_cnt <= 12'd0; pend_v <= 1'b1; pend_data <= grp_data;
                            end else begin wr_en <= 1'b1; wr_data <= grp_data; end
                        end
                    end
                end
            end else begin
                if (n[11:0] == 12'd0) begin sync_pend <= 1'b1; sync_n <= n; end
                if (sof_ev) begin sof_p <= 1'b1; sof_w <= sof_win; bcnt <= 3'd0; end
                if (bit_ev) begin
                    bsr <= bsr_n; bcnt <= bcnt + 3'd1;
                    if (bcnt == 3'd7) begin byte_p <= 1'b1; byte_d <= bsr_n; end
                end
                if (end_ev) begin end_p <= 1'b1; end_nb_p <= end_nb; end_acc_p <= end_acc; end
                // one word per clock, priority: reader edge, SOF, byte, end, sync
                if (ev_valid) begin
                    wr_en <= 1'b1; wr_data <= {2'b01, ev_dir, ev_time[12:0]};
                end else if (sof_p) begin
                    wr_en <= 1'b1; wr_data <= {3'b100, sof_w, 4'b0000}; sof_p <= 1'b0;
                end else if (byte_p) begin
                    wr_en <= 1'b1; wr_data <= {3'b101, 5'b00000, byte_d}; byte_p <= 1'b0;
                end else if (end_p) begin
                    wr_en <= 1'b1; wr_data <= {3'b110, 1'b0, end_nb_p, end_acc_p}; end_p <= 1'b0;
                end else if (sync_pend) begin
                    wr_en <= 1'b1; wr_data <= {3'b000, sync_n[14:2]}; sync_pend <= 1'b0;
                end
            end
        end
    end
endmodule
