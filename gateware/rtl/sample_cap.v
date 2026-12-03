// Raw sample capture for debugging the analogue front end (13.56 MHz domain).
// Armed by `arm` (level; 0 -> 1 starts, 0 clears `done`). Two modes:
//  trig_len = frame length (1..126): triggers when the card emulation has finished sending a frame of that many bytes (tx_busy falling), then stores 2048 samples, every 8th
//   detector sample (590 ns per sample, 1.2 ms in all); trig_len = 127: immediately.
//  trig_len = 126 (history mode): records every sample continuously into the ring (2048 samples = 151 us); `ev` (a frame of interest has ended) freezes it 64 samples later.
//   The oldest sample is at address wa_o (the write pointer when frozen), the newest at wa_o - 1.
// Read: set `ra`, `rd` follows 2 clocks later.
module sample_cap (
    input  wire        clk,
    input  wire        arm,
    input  wire [9:0]  sample,
    input  wire        tx_busy,
    input  wire [6:0]  tx_len,
    input  wire [6:0]  trig_len,
    input  wire        ev,
    input  wire [7:0]  post_x8,          // history mode: samples recorded after the trigger = 64 + 8 * post_x8 for 0..127, 64 + 256 * (post_x8 - 128) for 128..255 (up to 2.4 ms: card answers long after the reader frame)
    input  wire [10:0] ra,
    output reg  [9:0]  rd,
    output reg         done,
    output reg  [10:0] wa_o,
    output wire [3:0]  dbg_o            // {trigger seen since arm (sticky), 1'b0, state[1:0]}
);
    reg [9:0] mem [0:2047];
    reg        we; reg [10:0] wa; reg [9:0] wd;
    always @(posedge clk) begin if (we) mem[wa] <= wd; rd <= mem[ra]; end
    reg [1:0]  st;                       // 0 armed, 1 recording, 2 done
    reg        ev_seen;
    assign dbg_o = {ev_seen, 1'b0, st};
    always @(posedge clk) if (!arm) ev_seen <= 1'b0; else if (ev) ev_seen <= 1'b1;
    reg        busy_d; reg [2:0] dec; reg [14:0] post;
    wire       hist = (trig_len == 7'd126);
    always @(posedge clk) begin
        we <= 1'b0; busy_d <= tx_busy;
        if (!arm) begin st <= 2'd0; done <= 1'b0; wa <= 11'd0; dec <= 3'd0; post <= 15'd0; end
        else case (st)
            2'd0: begin
                if (hist) begin
                    we <= 1'b1; wd <= sample; if (we) wa <= wa + 11'd1;
                    if (ev) begin st <= 2'd1; post <= 15'd64 + (post_x8[7] ? {post_x8[6:0], 8'h00} : {4'b0, post_x8, 3'b000}); end
                end else if ((busy_d && !tx_busy && tx_len == trig_len) || trig_len == 7'd127) begin st <= 2'd1; wa <= 11'd0; dec <= 3'd0; end
            end
            2'd1: if (hist) begin
                    we <= 1'b1; wd <= sample; if (we) wa <= wa + 11'd1;
                    post <= post - 15'd1;
                    if (post == 15'd1) begin st <= 2'd2; done <= 1'b1; wa_o <= wa + 11'd1; we <= 1'b0; end
                end else begin
                    dec <= dec + 3'd1;
                    if (dec == 3'd0) begin
                        we <= 1'b1; wd <= sample;
                        if (wa == 11'd2047) begin st <= 2'd2; done <= 1'b1; wa_o <= 11'd0; end
                    end else if (we) wa <= wa + 11'd1;
                end
            default: ;
        endcase
    end
endmodule
