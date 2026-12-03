// Card emulation, transmit side: ISO/IEC 14443-2/-3 type A tag frame, 106 kbit/s: Manchester coded, on/off keyed 847.5 kHz subcarrier (load modulation).
// Own design. 13.56 MHz clock: one bit = 128 clocks, subcarrier = 16 clocks (8 on, 8 off). Frame: start of communication (sequence D = subcarrier in the first half),
// then per byte 8 data bits (LSB first) and the odd parity bit; logic 1 = sequence D (first half), logic 0 = sequence E (second half), end = no modulation for one bit.
// `mod` drives the gate of the load modulation switch. Bytes come from a RAM (rd_addr/rd_data, 1 clock latency), `len` bytes (parity added here, CRC already in the RAM).
module emu_tx (
    input  wire       clk,
    input  wire       rst,
    input  wire       start,            // pulse (ignored while busy)
    input  wire [6:0] len,              // number of bytes (1..127)
    output wire [6:0] rd_addr,
    input  wire [7:0] rd_data,
    output reg        mod,
    output reg        busy,
    output wire       bit_ev,           // trace: pulse at the start of every data / parity bit cell
    output wire       bit_v,            // value of that bit as driven
    output wire       bit_par           // that cell is the parity bit
);
    reg [2:0] ph;                       // 0 idle, 1 init, 2 sof, 3 data, 4 eof
    reg [6:0] cnt;                      // clock in the bit cell
    reg [6:0] bytep;
    reg [3:0] bitp;                     // 0..7 data, 8 parity
    reg [7:0] curb, nextb;
    reg [7:0] sh;                       // the data bits after the current one (shift register instead of a dynamic bit select)
    reg [2:0] ic;
    reg       bitv;
    assign rd_addr = (ph == 3'd1) ? 7'd0 : (bytep + 7'd1);
    wire par = ~(^curb);                // odd parity bit
    assign bit_ev  = (ph == 3'd3) && (cnt == 7'd0);
    assign bit_v   = bitv;
    assign bit_par = (bitp == 4'd8);

    always @(posedge clk) begin
        if (rst) begin
            ph <= 3'd0; busy <= 1'b0; mod <= 1'b0; cnt <= 7'd0; bytep <= 7'd0; bitp <= 4'd0; ic <= 3'd0;
        end else begin
            case (ph)
                3'd0: begin
                    mod <= 1'b0;
                    if (start && len != 7'd0) begin ph <= 3'd1; busy <= 1'b1; ic <= 3'd0; bytep <= 7'd0; end
                end
                3'd1: begin                                 // fetch byte 0 (addr 0 is selected in this phase)
                    ic <= ic + 3'd1;
                    if (ic == 3'd3) begin curb <= rd_data; ph <= 3'd2; cnt <= 7'd0; bitv <= 1'b1; end
                end
                default: begin
                    // gate: active half of the cell, 8 clocks on / 8 off
                    mod <= (ph == 3'd4) ? 1'b0 : ((bitv ? ~cnt[6] : cnt[6]) & ~cnt[3]);
                    if (cnt == 7'd8) nextb <= rd_data;       // prefetch of the next byte (address bytep + 1)
                    cnt <= cnt + 7'd1;
                    if (cnt == 7'd127) begin
                        case (ph)
                            3'd2: begin ph <= 3'd3; bitp <= 4'd0; bitv <= curb[0]; sh <= {1'b0, curb[7:1]}; end
                            3'd3: begin
                                if (bitp == 4'd8) begin
                                    if (bytep + 7'd1 == len) begin ph <= 3'd4; end
                                    else begin bytep <= bytep + 7'd1; curb <= nextb; bitp <= 4'd0; bitv <= nextb[0]; sh <= {1'b0, nextb[7:1]}; end
                                end else begin
                                    bitp <= bitp + 4'd1;
                                    bitv <= (bitp == 4'd7) ? par : sh[0];
                                    sh <= {1'b0, sh[7:1]};
                                end
                            end
                            default: begin ph <= 3'd0; busy <= 1'b0; mod <= 1'b0; end   // end of the frame: one cell without modulation
                        endcase
                    end
                end
            endcase
        end
    end
endmodule
