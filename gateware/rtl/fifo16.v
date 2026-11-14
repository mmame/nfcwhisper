// Synchronous 16-bit FIFO with first-word-fall-through registered output (infers block RAM). Own design.
// A write into a full FIFO is dropped and sets the sticky 'overflow' flag. 'clear' empties it.
module fifo16 #(
    parameter AW = 9
) (
    input  wire          clk,
    input  wire          rst,
    input  wire          clear,
    input  wire          wr_en,
    input  wire [15:0]   wr_data,
    input  wire          rd_en,       // pop the head word
    output reg  [15:0]   rd_data,     // head word (valid one clock after the FIFO became non-empty)
    output wire [AW:0]   level,
    output wire          empty,
    output reg           overflow
);
    reg [15:0] mem [0:(1 << AW) - 1];
    reg [AW:0] wp, rp;
    assign level = wp - rp;
    assign empty = (wp == rp);
    wire full = (level == (1 << AW));
    wire pop  = rd_en & ~empty;
    wire [AW:0] rp_n = rp + {{AW{1'b0}}, pop};
    always @(posedge clk) begin
        if (rst || clear) begin
            wp <= 0; rp <= 0; overflow <= 1'b0;
        end else begin
            if (wr_en) begin
                if (!full) begin mem[wp[AW-1:0]] <= wr_data; wp <= wp + 1'b1; end
                else overflow <= 1'b1;
            end
            rp <= rp_n;
        end
        rd_data <= mem[rp_n[AW-1:0]];
    end
endmodule
