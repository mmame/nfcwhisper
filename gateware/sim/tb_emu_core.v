// Testbench for the card emulation core: reader frames (modified Miller, pauses of 34 clocks) are generated here as in model/rfsim.py, the tag answers are decoded from `mod`.
// Run from gateware/sim:  iverilog -g2012 -o tb_emu.vvp ../rtl/emu_rx.v ../rtl/emu_tx.v ../rtl/emu_core.v tb_emu_core.v && vvp tb_emu.vvp
`timescale 1ns/1ps
module tb_emu_core;
    reg clk = 0;
    always #37 clk = ~clk;
    reg rst = 1, en = 0, mon = 0, uid7 = 0;
    reg [15:0] atqa = 16'h0004; reg [7:0] sak = 8'h20; reg [55:0] uid = 56'h0000_00EF_BEAD_DE;   // u0 = DE, u1 = AD, u2 = BE, u3 = EF
    reg [7:0] fdt_adj = 8'd0;
    reg carrier = 1;
    reg fw_wr = 0; reg [7:0] fw_wdata = 0; reg fw_ctl = 0; reg [7:0] fw_cdata = 0; reg fw_cmd = 0; reg [7:0] fw_cmddata = 0;
    wire mod, wr_en; wire [15:0] wr_data; wire [7:0] status;
    wire [3:0] dbg_ev_all; wire dbg_ev_w = dbg_ev_all[0]; integer ev_cnt = 0; always @(posedge clk) if (dbg_ev_w) ev_cnt = ev_cnt + 1;
    emu_core dut (.dbg_ev(dbg_ev_all), .dbg_cnt(), .clk(clk), .rst(rst), .en(en), .mon(mon), .uid7(uid7), .atqa(atqa), .sak(sak), .uid(uid), .fdt_adj(fdt_adj), .carrier(carrier),
                  .fw_wr(fw_wr), .fw_wdata(fw_wdata), .fw_ctl(fw_ctl), .fw_cdata(fw_cdata), .fw_cmd(fw_cmd), .fw_cmddata(fw_cmddata),
                  .mod(mod), .wr_en(wr_en), .wr_data(wr_data), .status(status));

    integer cyc = 0, errors = 0;
    always @(posedge clk) cyc <= cyc + 1;

    function [15:0] crc_upd(input [15:0] c, input [7:0] d);
        reg [7:0] b;
        begin
            b = d ^ c[7:0]; b = b ^ {b[3:0], 4'b0000};
            crc_upd = {8'b0, c[15:8]} ^ {b, 8'b0} ^ {5'b0, b, 3'b0} ^ {12'b0, b[7:4]};
        end
    endfunction

    // ---- reader frame generator
    reg [7:0] txb [0:127];
    reg [1:0] sym [0:2047];
    reg       bt  [0:1023];
    integer   nbits, nsym, last_end;
    reg       prevc, lastbit;
    reg [1:0] p;

    always @(posedge clk) if (carrier && !prevc) last_end <= cyc;       // end of the last pause
    always @(posedge clk) prevc <= carrier;

    task send_frame(input integer nbytes, input integer short7);       // short7: 7 bit frame from txb[0]
        integer i, k, c;
        begin
            nbits = 0;
            if (short7) begin for (i = 0; i < 7; i = i + 1) begin bt[nbits] = txb[0][i]; nbits = nbits + 1; end end
            else for (k = 0; k < nbytes; k = k + 1) begin
                for (i = 0; i < 8; i = i + 1) begin bt[nbits] = txb[k][i]; nbits = nbits + 1; end
                bt[nbits] = ~(^txb[k]); nbits = nbits + 1;
            end
            nsym = 0; sym[nsym] = 2; nsym = nsym + 1; p = 2;                // start of communication Z
            for (i = 0; i < nbits; i = i + 1) begin
                if (bt[i]) p = 1; else p = (p == 0) ? 2 : 0;
                sym[nsym] = p; nsym = nsym + 1;
            end
            p = (p == 0) ? 2 : 0; sym[nsym] = p; nsym = nsym + 1;           // end of communication: logic 0 ...
            sym[nsym] = 0; nsym = nsym + 1;                                 // ... followed by Y
            for (i = 0; i < nsym; i = i + 1)
                for (c = 0; c < 128; c = c + 1) begin
                    @(negedge clk);
                    carrier = !((sym[i] == 2 && c < 34) || (sym[i] == 1 && c >= 64 && c < 98));
                end
        end
    endtask
    task send_crc_frame(input integer n);                                 // txb[0..n-3] data, CRC appended at n-2, n-1
        integer k; reg [15:0] c;
        begin
            c = 16'h6363; for (k = 0; k < n; k = k + 1) c = crc_upd(c, txb[k]);
            txb[n] = c[7:0]; txb[n+1] = c[15:8];
            send_frame(n + 2, 0);
        end
    endtask

    // ---- tag answer capture and decode
    reg [0:0] modmem [0:16383];
    integer mod_first, mod_n;
    initial begin mod_first = -1; mod_n = 0; end
    always @(posedge clk) begin
        if (mod_first < 0 && mod) mod_first <= cyc;
        if (mod_first >= 0 && cyc - mod_first < 16384) modmem[cyc - mod_first] <= mod;
    end
    reg [7:0] rxb [0:127];
    integer rn;
    task decode_tag;                                                      // from modmem, cell 0 = start of communication
        integer k, c, h1, h2, nb, ok; reg [7:0] cur; reg [8:0] sh;
        begin
            rn = 0; nb = 0; ok = 1; sh = 0;
            for (k = 1; k < 300; k = k + 1) begin
                h1 = 0; h2 = 0;
                for (c = 0; c < 64; c = c + 1) begin h1 = h1 | modmem[k*128 + c]; h2 = h2 | modmem[k*128 + 64 + c]; end
                if (h1 && !h2) sh[nb] = 1; else if (h2 && !h1) sh[nb] = 0; else k = 1000;      // end: no modulation
                if (k < 1000) begin
                    nb = nb + 1;
                    if (nb == 9) begin
                        if ((^sh[7:0]) == sh[8]) begin ok = 0; $display("  parity error in the tag answer"); end
                        rxb[rn] = sh[7:0]; rn = rn + 1; nb = 0; sh = 0;
                    end
                end
            end
            if (nb != 0) $display("  tag answer has %0d stray bits", nb);
        end
    endtask

    // ---- FIFO words
    reg [15:0] fw [0:511]; integer fwn = 0;
    reg trace_on = 0; initial if ($test$plusargs("trace")) begin trace_on = 1; mon = 1; end   // +trace: monitor on, print every FIFO word
    always @(posedge clk) if (wr_en) begin fw[fwn] <= wr_data; fwn <= fwn + 1; if (trace_on) $display("  fifo word %04x  (cycle %0d)", wr_data, cyc); end

    task fw_put(input [7:0] v); begin @(negedge clk); fw_wr = 1; fw_wdata = v; @(negedge clk); fw_wr = 0; end endtask
    task fw_go(input crc); begin @(negedge clk); fw_ctl = 1; fw_cdata = {6'b0, crc, 1'b1}; @(negedge clk); fw_ctl = 0; end endtask
    task fw_clr; begin @(negedge clk); fw_ctl = 1; fw_cdata = 8'h04; @(negedge clk); fw_ctl = 0; end endtask
    task fw_command(input [7:0] v); begin @(negedge clk); fw_cmd = 1; fw_cmddata = v; @(negedge clk); fw_cmd = 0; end endtask

    task expect_answer(input integer n, input integer fdt_unused, input [8*8-1:0] exp, input [127:0] name);   // exp: bytes, byte 0 in the lowest 8 bits
        integer i, d, fdt_ref_l;
        begin
            repeat (9000) @(posedge clk);
            if (mod_first < 0) begin errors = errors + 1; $display("%0s: NO ANSWER", name); end
            else begin
                d = mod_first - last_end; fdt_ref_l = bt[nbits-1] ? 1236 : 1172;     // frame delay depends on the last data bit
                decode_tag;
                $write("%0s: answer after %0d clocks (ref %0d), %0d bytes:", name, d, fdt_ref_l, rn);
                for (i = 0; i < rn; i = i + 1) $write(" %02x", rxb[i]);
                $write("\n");
                if (rn != n) begin errors = errors + 1; $display("  FAIL: length %0d, expected %0d", rn, n); end
                else for (i = 0; i < n; i = i + 1) if (rxb[i] !== exp[i*8 +: 8]) begin errors = errors + 1; $display("  FAIL: byte %0d is %02x, expected %02x", i, rxb[i], exp[i*8 +: 8]); end
                if (d < fdt_ref_l - 8 || d > fdt_ref_l + 16) begin errors = errors + 1; $display("  FAIL: frame delay %0d clocks (expected about %0d)", d, fdt_ref_l); end
            end
            mod_first = -1;
        end
    endtask
    task expect_silence(input [127:0] name);
        begin
            repeat (9000) @(posedge clk);
            if (mod_first >= 0) begin errors = errors + 1; $display("%0s: unexpected answer", name); end else $display("%0s: no answer (expected)", name);
            mod_first = -1;
        end
    endtask

    reg [15:0] cc; reg [7:0] bcc;
    integer k0, ncheck;
    initial begin
        repeat (20) @(posedge clk); rst = 0; en = 1;
        repeat (700) @(posedge clk);
        // REQA
        txb[0] = 8'h26; send_frame(1, 1);
        expect_answer(2, 1172, {48'b0, 8'h00, 8'h04}, "REQA");
        // ANTICOLL CL1
        txb[0] = 8'h93; txb[1] = 8'h20; send_frame(2, 0);
        bcc = 8'hDE ^ 8'hAD ^ 8'hBE ^ 8'hEF;
        expect_answer(5, 1236, {24'b0, bcc, 8'hEF, 8'hBE, 8'hAD, 8'hDE}, "ANTICOLL");
        // SELECT CL1
        txb[0] = 8'h93; txb[1] = 8'h70; txb[2] = 8'hDE; txb[3] = 8'hAD; txb[4] = 8'hBE; txb[5] = 8'hEF; txb[6] = bcc; send_crc_frame(7);
        cc = crc_upd(16'h6363, 8'h20);
        expect_answer(3, 1172, {40'b0, cc[15:8], cc[7:0], 8'h20}, "SELECT");
        $display("state = %0d (expect 3), forwarded words so far: %0d (expect 0)", status[2:0], fwn);
        if (status[2:0] != 3 || fwn != 0) errors = errors + 1;
        // RATS: forwarded, no hardware answer
        txb[0] = 8'hE0; txb[1] = 8'h50; send_crc_frame(2);
        repeat (400) @(posedge clk);
        $display("after RATS: state %0d (expect 5), words %0d: %04x %04x %04x", status[2:0], fwn, fw[0], fw[1], fw[2]);
        if (status[2:0] != 5 || fwn != 3 || fw[0] !== 16'hE404 || fw[1] !== 16'h50E0) errors = errors + 1;
        // firmware answer: ATS 05 78 80 70 02 + CRC appended by the hardware
        fw_put(8'h05); fw_put(8'h78); fw_put(8'h80); fw_put(8'h70); fw_put(8'h02); fw_go(1);
        cc = 16'h6363; cc = crc_upd(cc, 8'h05); cc = crc_upd(cc, 8'h78); cc = crc_upd(cc, 8'h80); cc = crc_upd(cc, 8'h70); cc = crc_upd(cc, 8'h02);
        // the ATS answer starts 1236 after the RATS frame (last pause X or Z of the frame defines it; check only the range here)
        repeat (9000) @(posedge clk);
        decode_tag;
        $write("ATS (firmware answer): %0d bytes:", rn); for (k0 = 0; k0 < rn; k0 = k0 + 1) $write(" %02x", rxb[k0]); $write("\n");
        if (rn != 7 || rxb[0] != 8'h05 || rxb[4] != 8'h02 || rxb[5] != cc[7:0] || rxb[6] != cc[15:8]) begin errors = errors + 1; $display("  FAIL: ATS"); end
        $display("  delay of the firmware answer after the frame: %0d clocks", mod_first - last_end);
        mod_first = -1;
        // a long I-block: 24 bytes, forwarded as words
        repeat (1300) @(posedge clk);                 // a reader waits at least 1172 clocks after the end of the card frame
        fwn = 0;
        txb[0] = 8'h02; for (k0 = 1; k0 < 24; k0 = k0 + 1) txb[k0] = 8'h10 + k0; send_crc_frame(24);
        repeat (800) @(posedge clk);
        $display("I-block: %0d words (expect 1 + 13), header %04x, first data word %04x, last %04x", fwn, fw[0], fw[1], fw[13]);
        if (fwn != 14 || fw[0] !== 16'hE41A || fw[1] !== 16'h1102) errors = errors + 1;
        // HLTA from the protocol state
        txb[0] = 8'h50; txb[1] = 8'h00; send_crc_frame(2);
        repeat (400) @(posedge clk);
        $display("after HLTA: state %0d (expect 4)", status[2:0]);
        if (status[2:0] != 4) errors = errors + 1;
        txb[0] = 8'h26; send_frame(1, 1); expect_silence("REQA in halt");
        txb[0] = 8'h52; send_frame(1, 1); expect_answer(2, 1236, {48'b0, 8'h00, 8'h04}, "WUPA");
        begin : evchk
            integer c0; c0 = ev_cnt;
            txb[0] = 8'h01; send_frame(1, 1); repeat (3000) @(posedge clk);
            $display("dbg_ev pulses for a short frame 01: %0d (expect 1)", ev_cnt - c0);
            if (ev_cnt - c0 != 1) errors = errors + 1;
            c0 = ev_cnt; txb[0] = 8'h26; send_frame(1, 1); repeat (3000) @(posedge clk);
            $display("dbg_ev pulses for REQA: %0d (expect 0)", ev_cnt - c0);
            if (ev_cnt - c0 != 0) errors = errors + 1;
        end
        $display("dbg_ev pulses (REQA does not count, WUPA and HLTA frames... only short frames other than 26): %0d", ev_cnt);
        $display("RESULT: %0d error(s)", errors);
        $finish;
    end
    initial begin #400000000; $display("TIMEOUT"); $finish; end
endmodule
