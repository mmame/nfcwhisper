// Card emulation, receive side: ISO/IEC 14443-3 type A reader frames (106 kbit/s, modified Miller) from the pause detector (`carrier`, 1 = no pause).
// Own design from the standard text. Runs on the 13.56 MHz clock (1 bit cell = 128 clocks, half cell = 64).
//
// Method: the pause positions are measured against the previous pause in half cells (dh = round(clocks / 64)). Pause in the first half of a cell = Z (even half index),
// in the second half = X (odd index). Every cell gives one data bit: X = 1, Z or no pause (Y) = 0; cells without a pause between two pauses are zeros.
// The first pause after silence is the start of communication (Z). A frame ends when no pause came for 400 clocks (longest gap inside a frame: 5 half cells = 320).
// End of communication = "logic 0 followed by Y": if the last pause was a Z it can be that extra zero (then the decoder has one bit too many) or a data zero;
// the valid lengths decide (7 bits short frame, or a multiple of 9 bits = bytes with odd parity). The last pause being an X needs no decision.
// Result: bytes in a 64 byte RAM (read port rd_addr/rd_data, 1 clock latency), the first 9 bytes in `hd`, flags at the `fe` pulse.
// `fdt_cnt` counts the clocks since the end of the last pause (the frame delay time of the tag answer is measured from there).
module emu_rx (
    input  wire        clk,
    input  wire        rst,
    input  wire        carrier,
    input  wire        mask,            // 1 = own transmission, ignore the input
    output reg         pstart,          // pulse: a pause started
    output reg         act,             // frame in progress
    output reg         fe,              // pulse: frame ended, the fe_* outputs are valid
    output reg         fe_ok,           // framing valid (7 bits or n * 9 bits, pause spacings in range)
    output reg         fe_short,        // 7 bit short frame (byte 0 holds the 7 bits)
    output reg [6:0]   fe_nbytes,
    output reg         fe_par_err,
    output reg         fe_crc_ok,       // CRC_A of the whole frame is valid (3 bytes or more)
    output reg         fe_ovf,          // more than 64 bytes
    output reg         fe_lastx,        // the last pause was a sequence X (last bit 1): frame delay 1236 instead of 1172
    output reg [9:0]   fe_nbits,        // bits received (trace)
    output reg         fe_bad,          // a pause spacing was out of range (trace)
    output wire [127:0] pts_o,          // trace: spacing to the previous pause in clocks / 4 (saturating), newest in bits 7:0
    output wire [4:0]  npt_o,           // number of valid entries (0..16)
    output reg [12:0]  fdt_cnt,
    output wire [71:0] hd,
    input  wire [5:0]  rd_addr,
    output reg  [7:0]  rd_data
);
    function [15:0] crc_upd(input [15:0] c, input [7:0] d);
        reg [7:0] b;
        begin
            b = d ^ c[7:0];
            b = b ^ {b[3:0], 4'b0000};
            crc_upd = {8'b0, c[15:8]} ^ {b, 8'b0} ^ {5'b0, b, 3'b0} ^ {12'b0, b[7:4]};
        end
    endfunction

    reg car_s, car_d;
    always @(posedge clk) begin car_s <= carrier | mask; car_d <= car_s; end
    wire ps = car_d & ~car_s;                 // pause start
    wire pe = ~car_d & car_s;                 // pause end

    reg [7:0] mem [0:63];
    reg       mw_en; reg [5:0] mw_a; reg [7:0] mw_d;       // one registered write port (the tool cannot map a memory with several write sites)
    always @(posedge clk) if (mw_en) mem[mw_a] <= mw_d;
    reg [71:0] hdr;
    assign hd = hdr;
    always @(posedge clk) rd_data <= mem[rd_addr];

    reg [11:0] tsp;                           // clocks since the last pause start (saturating)
    reg [127:0] pts; reg [4:0] npt;
    assign pts_o = pts; assign npt_o = npt;
    reg [11:0] hcur;                          // half cell index of the last pause (start of communication = 0)
    reg [9:0]  nb;                            // bits pushed
    reg [3:0]  bpos;                          // bit position in the 9 bit group
    reg [7:0]  sh;
    reg [6:0]  nbytes;
    reg [15:0] crc;
    reg        bad, perr, ovf;
    reg [2:0]  emit_n;
    reg        emit_last;
    reg        sof_done;

    wire [6:0] dh = (tsp + 12'd32) >> 6;
    wire [11:0] hnew = hcur + {5'b0, dh};
    wire [11:0] cells = (hnew >> 1) - (hcur >> 1);

    // bit push (one bit per clock while emit_n != 0)
    wire        pbit = (emit_n == 3'd1) ? emit_last : 1'b0;
    wire        pushing = (emit_n != 3'd0);

    // frame end evaluation (all registered values are stable then)
    wire last_z = ~hcur[0] && (hcur != 12'd0);
    wire v_full  = (bpos == 4'd0) && (nbytes != 7'd0);
    wire v_short = (nb == 10'd7);
    wire v_full1 = (bpos == 4'd1) && (nbytes != 7'd0);          // one bit too many (EOC zero as a Z pause), full frame
    wire v_short1 = (nb == 10'd8);                              // one bit too many, short frame

    always @(posedge clk) begin
        pstart <= 1'b0; fe <= 1'b0; mw_en <= 1'b0;
        if (car_s == 1'b0 || pe) fdt_cnt <= 13'd0;
        else if (fdt_cnt != 13'h1FFF) fdt_cnt <= fdt_cnt + 13'd1;
        if (pe) fdt_cnt <= 13'd0;
        if (rst) begin
            act <= 1'b0; tsp <= 12'hFFF; emit_n <= 3'd0; fe_ok <= 1'b0; bad <= 1'b0; nbytes <= 7'd0; nb <= 10'd0; bpos <= 4'd0; hcur <= 12'd0;
            perr <= 1'b0; ovf <= 1'b0; crc <= 16'h6363; sh <= 8'd0;
        end else begin
            if (tsp != 12'hFFF) tsp <= tsp + 12'd1;
            if (ps) begin
                pstart <= 1'b1;
                tsp <= 12'd0;
                if (!act) begin                                  // start of communication
                    act <= 1'b1; hcur <= 12'd0; nb <= 10'd0; nbytes <= 7'd0; bpos <= 4'd0; crc <= 16'h6363; bad <= 1'b0; perr <= 1'b0; ovf <= 1'b0;
                    emit_n <= 3'd0; hdr <= 72'd0; npt <= 5'd0;
                end else begin
                    if (dh < 7'd2 || dh > 7'd5) bad <= 1'b1;
                    pts <= {pts[119:0], (tsp[11:10] != 2'b00) ? 8'hFF : tsp[9:2]}; if (npt != 5'd16) npt <= npt + 5'd1;
                    hcur <= hnew;
                    emit_n <= cells[2:0]; emit_last <= hnew[0];
                end
            end
            if (pushing) begin
                emit_n <= emit_n - 3'd1;
                nb <= nb + 10'd1;
                if (bpos == 4'd8) begin
                    if ((^sh) == pbit) perr <= 1'b1;             // odd parity: data parity bit must be the inverse of the XOR of the data bits
                    if (nbytes == 7'd64) ovf <= 1'b1;
                    else begin
                        mw_en <= 1'b1; mw_a <= nbytes[5:0]; mw_d <= sh;
                        if (nbytes < 7'd9) hdr[{nbytes[3:0], 3'b000} +: 8] <= sh;
                        crc <= crc_upd(crc, sh);
                        nbytes <= nbytes + 7'd1;
                    end
                    bpos <= 4'd0;
                end else begin
                    sh <= {pbit, sh[7:1]};
                    bpos <= bpos + 4'd1;
                end
            end
            if (act && tsp == 12'd400 && !ps) begin                // end of the frame
                act <= 1'b0; fe <= 1'b1;
                fe_lastx <= hcur[0];
                fe_par_err <= perr; fe_ovf <= ovf; fe_nbits <= nb; fe_bad <= bad;
                fe_ok <= 1'b0; fe_short <= 1'b0; fe_nbytes <= nbytes; fe_crc_ok <= 1'b0;
                if (!bad && hcur != 12'd0) begin
                    if (v_short) begin                              // 7 bit frame, first bit in sh[1]
                        fe_ok <= 1'b1; fe_short <= 1'b1; fe_nbytes <= 7'd1; mw_en <= 1'b1; mw_a <= 6'd0; mw_d <= {1'b0, sh[7:1]}; hdr[7:0] <= {1'b0, sh[7:1]};
                    end else if (v_full) begin
                        fe_ok <= 1'b1; fe_crc_ok <= (nbytes >= 7'd3) && (crc == 16'h0000);
                    end else if (last_z && v_short1) begin           // 8 bits pushed, the last one is the EOC zero: byte of the first 7 bits (first bit in sh[0])
                        fe_ok <= 1'b1; fe_short <= 1'b1; fe_nbytes <= 7'd1; mw_en <= 1'b1; mw_a <= 6'd0; mw_d <= {1'b0, sh[6:0]}; hdr[7:0] <= {1'b0, sh[6:0]};
                    end else if (last_z && v_full1) begin
                        fe_ok <= 1'b1; fe_crc_ok <= (nbytes >= 7'd3) && (crc == 16'h0000);
                    end
                end
            end
        end
    end
endmodule
