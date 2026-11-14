// Packs detector outputs into 16-bit FIFO words. Own design.
// Mode A (mode=0): per 16-sample window one reader bit (1 = carrier present) and one tag bit. Four windows -> byte
//   {reader[3:0], tag[3:0]} (oldest window in the MSB, as in the Proxmark3 sniffer byte); two bytes -> one word {byte0, byte1}.
//   Window 0 of the stream is the first window after the tag detector finished its calibration.
// Mode B (mode=1): reader edge events {1, dir, time[13:0]} and time sync words {0, n[15:1]} every 8192 samples
//   (n = sample counter since start, n[12:0] = 0 at a sync word). The receiver unwraps the 14-bit edge times against the last sync.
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
    output reg         wr_en,
    output reg  [15:0] wr_data
);
    reg [3:0]  rd_sr, tg_sr;
    reg [2:0]  tcnt;
    reg [7:0]  hold;
    reg [15:0] n;
    reg        sync_pend;
    reg [15:0] sync_n;
    wire [3:0] tg_n = {tg_sr[2:0], tick};
    always @(posedge clk) begin
        wr_en <= 1'b0;
        if (rst) begin
            rd_sr <= 0; tg_sr <= 0; tcnt <= 0; hold <= 0; n <= 0; sync_pend <= 0; sync_n <= 0; wr_data <= 0;
        end else begin
            n <= n + 16'd1;
            if (!mode) begin
                if (win_valid) rd_sr <= {rd_sr[2:0], ~win_pause};
                if (tick_valid) begin
                    tg_sr <= tg_n;
                    tcnt  <= tcnt + 3'd1;
                    if (tcnt[1:0] == 2'd3) begin
                        if (!tcnt[2]) hold <= {rd_sr, tg_n};
                        else begin wr_en <= 1'b1; wr_data <= {hold, rd_sr, tg_n}; end
                    end
                end
            end else begin
                if (n[12:0] == 13'd0 && n != 16'd0) begin sync_pend <= 1'b1; sync_n <= n; end
                if (ev_valid) begin
                    wr_en <= 1'b1; wr_data <= {1'b1, ev_dir, ev_time[13:0]};
                end else if (sync_pend) begin
                    wr_en <= 1'b1; wr_data <= {1'b0, sync_n[15:1]}; sync_pend <= 1'b0;
                end
            end
        end
    end
endmodule
