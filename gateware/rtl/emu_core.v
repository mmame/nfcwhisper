// Card emulation core (ISO/IEC 14443-3 type A tag): anticollision and selection in hardware, the layers above (RATS, ISO-DEP) in the RP2040.
// Own design from the standard text. 13.56 MHz clock.
//
// Layer 3 in hardware (single size UID of 4 bytes or double size UID of 7 bytes, ATQA / SAK / UID from registers):
//   REQA / WUPA -> ATQA;  ANTICOLL (NVB 0x20) -> UID part + BCC;  SELECT (NVB 0x70) -> SAK + CRC;  HLTA -> halt.  The answers start 1172 (last bit 0) or 1236 (last bit 1)
//   clocks after the end of the last reader pause, plus `fdt_adj` (signed, clocks). Bit oriented collision resolution (NVB other than 0x20/0x70) is not supported.
//   REQA/WUPA in any state restart the sequence (WUPA also wakes from halt, REQA does not).
// Layer 4: after a valid RATS in state ACTIVE (SAK bit 5 set) every received frame is forwarded to the FIFO (words: header {4'hE, flags, 1'b0, nbytes[6:0]}, then bytes
//   two per word {byte 2k+1, byte 2k}; flags: bit0 short frame, bit1 parity error, bit2 CRC ok, bit3 handled in hardware). With `mon` all valid frames are forwarded.
//   The RP2040 writes its answer byte by byte (fw_wr), optionally has the CRC appended, and starts it with `go`; it leaves no earlier than the frame delay time.
// States: 0 idle, 1 ready (cascade level 1), 2 ready (level 2), 3 active, 4 halt, 5 protocol (ISO-DEP).
module emu_core (
    input  wire        clk,
    input  wire        rst,
    input  wire        en,
    input  wire        mon,
    input  wire        uid7,
    input  wire [15:0] atqa,
    input  wire [7:0]  sak,
    input  wire [55:0] uid,
    input  wire [7:0]  fdt_adj,
    input  wire        carrier,
    // firmware side (pulses from the register file)
    input  wire        fw_wr,
    input  wire [7:0]  fw_wdata,
    input  wire        fw_ctl,
    input  wire [7:0]  fw_cdata,        // bit0 go, bit1 append CRC_A, bit2 clear the transmit buffer and cancel a pending answer
    input  wire        fw_cmd,
    input  wire [7:0]  fw_cmddata,      // bit0 = halt, bit1 = idle, bit2 = clear the sticky status bits
    // outputs
    output wire        mod,
    output reg         wr_en,
    output reg  [15:0] wr_data,
    output wire [7:0]  status           // [2:0] state, [3] tx busy, [4] answer pending, [5] receive overflow (sticky), [6] frame error (sticky), [7] rx active
);
    function [15:0] crc_upd(input [15:0] c, input [7:0] d);
        reg [7:0] b;
        begin
            b = d ^ c[7:0];
            b = b ^ {b[3:0], 4'b0000};
            crc_upd = {8'b0, c[15:8]} ^ {b, 8'b0} ^ {5'b0, b, 3'b0} ^ {12'b0, b[7:4]};
        end
    endfunction

    wire       pstart, act, fe, fe_ok, fe_short, fe_par_err, fe_crc_ok, fe_ovf, fe_lastx;
    wire [6:0] fe_nbytes; wire [12:0] fdt_cnt; wire [71:0] hd; wire tx_busy;
    reg  [5:0] rx_ra; wire [7:0] rx_rd;
    emu_rx u_rx (.clk(clk), .rst(rst | ~en), .carrier(carrier), .mask(tx_busy), .pstart(pstart), .act(act), .fe(fe), .fe_ok(fe_ok), .fe_short(fe_short),
                 .fe_nbytes(fe_nbytes), .fe_par_err(fe_par_err), .fe_crc_ok(fe_crc_ok), .fe_ovf(fe_ovf), .fe_lastx(fe_lastx), .fdt_cnt(fdt_cnt), .hd(hd),
                 .rd_addr(rx_ra), .rd_data(rx_rd));

    // transmit buffer
    reg [7:0] txm [0:127];
    reg [6:0] txlen;
    reg [15:0] tcrc;
    wire [6:0] tx_ra; reg [7:0] tx_rd; reg tx_start;
    always @(posedge clk) tx_rd <= txm[tx_ra];
    emu_tx u_tx (.clk(clk), .rst(rst | ~en), .start(tx_start), .len(txlen), .rd_addr(tx_ra), .rd_data(tx_rd), .mod(mod), .busy(tx_busy));

    // ---------------------------------------------------------------- frame classification
    wire [7:0] b0 = hd[7:0], b1 = hd[15:8], b2 = hd[23:16], b3 = hd[31:24], b4 = hd[39:32], b5 = hd[47:40], b6 = hd[55:48];
    wire [7:0] u0 = uid[7:0], u1 = uid[15:8], u2 = uid[23:16], u3 = uid[31:24], u4 = uid[39:32], u5 = uid[47:40], u6 = uid[55:48];
    wire       fok = fe_ok & ~fe_ovf;
    wire       pok = fok & ~fe_par_err;
    wire       reqa = fok & fe_short & (b0 == 8'h26);
    wire       wupa = fok & fe_short & (b0 == 8'h52);
    wire       ac1  = pok & ~fe_short & (fe_nbytes == 7'd2) & (b0 == 8'h93) & (b1 == 8'h20);
    wire       ac2  = pok & ~fe_short & (fe_nbytes == 7'd2) & (b0 == 8'h95) & (b1 == 8'h20);
    wire       m1_7 = (b2 == 8'h88) & (b3 == u0) & (b4 == u1) & (b5 == u2) & (b6 == (8'h88 ^ u0 ^ u1 ^ u2));
    wire       m1_4 = (b2 == u0) & (b3 == u1) & (b4 == u2) & (b5 == u3) & (b6 == (u0 ^ u1 ^ u2 ^ u3));
    wire       m2   = (b2 == u3) & (b3 == u4) & (b4 == u5) & (b5 == u6) & (b6 == (u3 ^ u4 ^ u5 ^ u6));
    wire       sel1 = pok & fe_crc_ok & ~fe_short & (fe_nbytes == 7'd9) & (b0 == 8'h93) & (b1 == 8'h70) & (uid7 ? m1_7 : m1_4);
    wire       sel2 = pok & fe_crc_ok & ~fe_short & (fe_nbytes == 7'd9) & (b0 == 8'h95) & (b1 == 8'h70) & m2;
    wire       hlta = pok & fe_crc_ok & ~fe_short & (fe_nbytes == 7'd4) & (b0 == 8'h50) & (b1 == 8'h00);
    wire       rats = pok & fe_crc_ok & ~fe_short & (fe_nbytes == 7'd4) & (b0 == 8'hE0);

    reg [2:0] st;
    reg       err_s, ovf_s;
    reg       d_resp, d_crc, d_fwd, d_l3;
    reg [2:0] d_kind, d_st;
    reg [3:0] d_n;
    always @(*) begin
        d_resp = 1'b0; d_kind = 3'd0; d_n = 4'd0; d_crc = 1'b0; d_st = st; d_fwd = mon; d_l3 = 1'b1;
        if (reqa && st != 3'd4)                      begin d_resp = 1'b1; d_kind = 3'd1; d_n = 4'd2; d_st = 3'd1; end
        else if (wupa)                               begin d_resp = 1'b1; d_kind = 3'd1; d_n = 4'd2; d_st = 3'd1; end
        else if (ac1 && st == 3'd1)                  begin d_resp = 1'b1; d_kind = 3'd2; d_n = 4'd5; end
        else if (ac2 && st == 3'd2)                  begin d_resp = 1'b1; d_kind = 3'd3; d_n = 4'd5; end
        else if (sel1 && st == 3'd1)                 begin d_resp = 1'b1; d_kind = uid7 ? 3'd4 : 3'd5; d_n = 4'd1; d_crc = 1'b1; d_st = uid7 ? 3'd2 : 3'd3; end
        else if (sel2 && st == 3'd2)                 begin d_resp = 1'b1; d_kind = 3'd5; d_n = 4'd1; d_crc = 1'b1; d_st = 3'd3; end
        else if (hlta && (st == 3'd3 || st == 3'd5)) begin d_st = 3'd4; end
        else if (rats && st == 3'd3 && sak[5])       begin d_st = 3'd5; d_fwd = 1'b1; d_l3 = 1'b0; end
        else if (st == 3'd5)                         begin d_fwd = 1'b1; d_l3 = 1'b0; end
        else                                         d_l3 = 1'b0;
    end

    // hardware answer: bytes of the answer into the transmit buffer
    reg [2:0] rs_kind; reg [3:0] rs_i, rs_n; reg [1:0] rs_ph; reg rs_run, rs_crc;
    wire [7:0] bcc_cl1 = uid7 ? (8'h88 ^ u0 ^ u1 ^ u2) : (u0 ^ u1 ^ u2 ^ u3);
    wire [7:0] bcc_cl2 = u3 ^ u4 ^ u5 ^ u6;
    reg  [7:0] rs_byte;
    always @(*) begin
        case (rs_kind)
            3'd1: rs_byte = rs_i[0] ? atqa[15:8] : atqa[7:0];
            3'd2: case (rs_i[2:0])
                    3'd0: rs_byte = uid7 ? 8'h88 : u0;
                    3'd1: rs_byte = uid7 ? u0 : u1;
                    3'd2: rs_byte = uid7 ? u1 : u2;
                    3'd3: rs_byte = uid7 ? u2 : u3;
                    default: rs_byte = bcc_cl1;
                  endcase
            3'd3: case (rs_i[2:0])
                    3'd0: rs_byte = u3; 3'd1: rs_byte = u4; 3'd2: rs_byte = u5; 3'd3: rs_byte = u6; default: rs_byte = bcc_cl2;
                  endcase
            3'd4: rs_byte = 8'h04;
            default: rs_byte = sak;
        endcase
    end

    reg       pend, pend_x;          // answer pending, last frame ended with an X
    wire [12:0] t_thr = (pend_x ? 13'd1236 : 13'd1172) + {{5{fdt_adj[7]}}, fdt_adj};
    reg [1:0] go_st;                 // firmware go: 1 write CRC low, 2 write CRC high, 3 arm
    reg       fwd; reg [3:0] fwd_flags;
    reg [2:0] pf; reg [6:0] pf_n, pf_i; reg [7:0] pf_lo;

    assign status = {act, err_s, ovf_s, pend, tx_busy, st};

    always @(posedge clk) begin
        wr_en <= 1'b0; tx_start <= 1'b0;
        if (rst || !en) begin
            st <= 3'd0; rs_run <= 1'b0; fwd <= 1'b0; pend <= 1'b0; pf <= 3'd0; txlen <= 7'd0; tcrc <= 16'h6363; go_st <= 2'd0; err_s <= 1'b0; ovf_s <= 1'b0;
        end else begin
            // ----- firmware commands
            if (fw_cmd) begin
                if (fw_cmddata[0]) st <= 3'd4;
                if (fw_cmddata[1]) st <= 3'd0;
                if (fw_cmddata[2]) begin err_s <= 1'b0; ovf_s <= 1'b0; end
            end
            if (fw_wr && !rs_run && go_st == 2'd0) begin
                txm[txlen] <= fw_wdata; txlen <= txlen + 7'd1; tcrc <= crc_upd(tcrc, fw_wdata);
            end
            if (fw_ctl) begin
                if (fw_cdata[2]) begin txlen <= 7'd0; tcrc <= 16'h6363; pend <= 1'b0; go_st <= 2'd0; end
                else if (fw_cdata[0]) go_st <= fw_cdata[1] ? 2'd1 : 2'd3;
            end
            case (go_st)
                2'd1: begin txm[txlen] <= tcrc[7:0];  txlen <= txlen + 7'd1; go_st <= 2'd2; end
                2'd2: begin txm[txlen] <= tcrc[15:8]; txlen <= txlen + 7'd1; go_st <= 2'd3; end
                2'd3: begin pend <= 1'b1; go_st <= 2'd0; end
                default: ;
            endcase
            // ----- a reader frame started: cancel an answer that has not started
            if (pstart && !tx_busy) pend <= 1'b0;
            // ----- hardware answer
            if (rs_run) begin
                case (rs_ph)
                    2'd0: begin
                        txm[rs_i] <= rs_byte; tcrc <= crc_upd(tcrc, rs_byte); rs_i <= rs_i + 4'd1; txlen <= {3'b000, rs_i} + 7'd1;
                        if (rs_i + 4'd1 == rs_n) begin
                            if (rs_crc) rs_ph <= 2'd1; else begin rs_run <= 1'b0; pend <= 1'b1; end
                        end
                    end
                    2'd1: begin txm[rs_i] <= tcrc[7:0];  rs_i <= rs_i + 4'd1; txlen <= {3'b000, rs_i} + 7'd1; rs_ph <= 2'd2; end
                    default: begin txm[rs_i] <= tcrc[15:8]; rs_i <= rs_i + 4'd1; txlen <= {3'b000, rs_i} + 7'd1; rs_run <= 1'b0; rs_ph <= 2'd0; pend <= 1'b1; end
                endcase
            end
            // ----- frame end: decide
            if (fe) begin
                if (fe_ovf) ovf_s <= 1'b1;
                if (!fe_ok) err_s <= 1'b1;
                pend_x <= fe_lastx;
                st <= fe_ok ? d_st : st;
                fwd <= fe_ok & d_fwd; fwd_flags <= {d_l3, fe_crc_ok, fe_par_err, fe_short};
                if (fe_ok && d_resp) begin
                    rs_kind <= d_kind; rs_i <= 4'd0; rs_n <= d_n; rs_crc <= d_crc; rs_ph <= 2'd0; rs_run <= 1'b1; txlen <= 7'd0; tcrc <= 16'h6363;
                end else if (fe_ok && !d_l3) begin
                    txlen <= 7'd0; tcrc <= 16'h6363; pend <= 1'b0;              // a layer 4 frame arrived: new answer buffer
                end
            end
            // ----- start the answer when the frame delay time is over
            if (pend && !tx_busy && !tx_start && fdt_cnt >= t_thr) begin tx_start <= 1'b1; pend <= 1'b0; end
            // ----- forward the received frame to the FIFO
            case (pf)
                3'd0: if (fwd && !fe) begin
                        wr_en <= 1'b1; wr_data <= {4'hE, fwd_flags, 1'b0, fe_nbytes}; pf_n <= fe_nbytes; pf_i <= 7'd0; rx_ra <= 6'd0; fwd <= 1'b0;
                        pf <= (fe_nbytes == 7'd0) ? 3'd0 : 3'd1;
                      end
                3'd1: pf <= 3'd2;                                              // address of byte i is set, memory read
                3'd2: begin pf_lo <= rx_rd; rx_ra <= pf_i[5:0] + 6'd1; pf <= 3'd3; end
                3'd3: pf <= 3'd4;
                3'd4: begin
                        wr_en <= 1'b1; wr_data <= {((pf_i + 7'd1 < pf_n) ? rx_rd : 8'h00), pf_lo};
                        pf_i <= pf_i + 7'd2;
                        if (pf_i + 7'd2 >= pf_n) pf <= 3'd0;
                        else begin rx_ra <= pf_i[5:0] + 6'd2; pf <= 3'd1; end
                      end
                default: pf <= 3'd0;
            endcase
        end
    end
endmodule
