// Merges the word streams of the type A packer and the type B packer into one FIFO stream (dual mode). Own design.
// The two packers keep their own word formats (see event_pack.v); the receiver needs to know which format the next word has. This is done in band:
// a marker word precedes the words of a stream whenever the stream changes:
//     16'hF000  the following words are type A words        16'hF001  the following words are type B words
// 4'hF in the top bits never occurs in the A format (top two bits 00 or 01) nor in the B format (top three bits 000, 010, 011, 100, 101, 110) and not in the
// card emulation words (4'hE ...), so the marker is unambiguous. The first word after a reset or flush is always preceded by a marker.
// Each stream has an 8 word queue (the B packer writes bursts of up to 5 words on consecutive clocks and the A packer up to 2; the stream that is not being sent has to wait for the other one,
// the output takes one word per clock). The mux stays with the
// current stream as long as it has words, which keeps the number of markers small. `ovf` is a sticky flag (queue overflow), cleared by `rst`.
module stream_mux (
    input  wire        clk,
    input  wire        rst,
    input  wire        a_en,
    input  wire [15:0] a_data,
    input  wire        b_en,
    input  wire [15:0] b_data,
    output reg         wr_en,
    output reg  [15:0] wr_data,
    output reg         ovf
);
    reg [15:0] aq [0:7];
    reg [15:0] bq [0:7];
    reg [2:0]  a_wp, a_rp, b_wp, b_rp;
    reg [3:0]  a_n, b_n;
    reg [1:0]  cur;                                   // 0 = A, 1 = B, 2 = no marker sent yet
    wire       a_full = (a_n == 4'd8);
    wire       b_full = (b_n == 4'd8);
    wire       a_push = a_en & ~a_full;
    wire       b_push = b_en & ~b_full;
    // what is sent in this clock
    wire       send_a   = (cur == 2'd0) & (a_n != 4'd0);
    wire       send_b   = (cur == 2'd1) & (b_n != 4'd0);
    wire       mark_a   = ~send_a & ~send_b & (a_n != 4'd0) & (cur != 2'd0);
    wire       mark_b   = ~send_a & ~send_b & ~mark_a & (b_n != 4'd0) & (cur != 2'd1);
    always @(posedge clk) begin
        wr_en <= 1'b0;
        if (rst) begin
            a_wp <= 0; a_rp <= 0; b_wp <= 0; b_rp <= 0; a_n <= 0; b_n <= 0; cur <= 2'd2; ovf <= 1'b0; wr_data <= 16'd0;
        end else begin
            if (a_en & a_full) ovf <= 1'b1;
            if (b_en & b_full) ovf <= 1'b1;
            if (a_push) begin aq[a_wp] <= a_data; a_wp <= a_wp + 3'd1; end
            if (b_push) begin bq[b_wp] <= b_data; b_wp <= b_wp + 3'd1; end
            a_n <= a_n + {3'b0, a_push} - {3'b0, send_a};
            b_n <= b_n + {3'b0, b_push} - {3'b0, send_b};
            if (send_a) begin wr_en <= 1'b1; wr_data <= aq[a_rp]; a_rp <= a_rp + 3'd1; end
            else if (send_b) begin wr_en <= 1'b1; wr_data <= bq[b_rp]; b_rp <= b_rp + 3'd1; end
            else if (mark_a) begin wr_en <= 1'b1; wr_data <= 16'hF000; cur <= 2'd0; end
            else if (mark_b) begin wr_en <= 1'b1; wr_data <= 16'hF001; cur <= 2'd1; end
        end
    end
endmodule
