// Top level test of the card emulation: reader frames as ADC samples (idle 600, pause 100, 34 clocks), SPI master model for the registers and the FIFO.
// Run from gateware/sim:  iverilog -g2012 -o tb_top_emu.vvp ../rtl/*.v tb_top_emu.v && vvp tb_top_emu.vvp
`timescale 1ns/1ps
module tb_top_emu;
    reg clk = 0;
    always #37 clk = ~clk;
    reg [9:0] adc_d = 10'd600;
    reg carrier = 1;                                   // logic level of the generated carrier (converted to ADC samples)
    reg cs_n = 1, sck = 0, mosi = 0;
    wire miso, irq, adc_clk, mod;
    top_sniffer dut (.clk(clk), .adc_d(adc_d), .adc_otr(1'b0), .adc_clk(adc_clk), .spi_cs_n(cs_n), .spi_sck(sck), .spi_mosi(mosi), .spi_miso(miso), .irq(irq), .load_mod(mod));
    always @(negedge clk) adc_d <= carrier ? 10'd600 : 10'd100;
    task xfer(input [15:0] tx, output [15:0] r);
        integer bb;
        begin
            r = 0;
            for (bb = 15; bb >= 0; bb = bb - 1) begin mosi = tx[bb]; #46; sck = 1; r[bb] = miso; #46; sck = 0; end
        end
    endtask
    reg [15:0] rr;
    task wreg(input [5:0] a, input [7:0] d);
        begin cs_n = 0; repeat (6) @(posedge clk); xfer({2'b10, a, d}, rr); repeat (6) @(posedge clk); cs_n = 1; repeat (6) @(posedge clk); end
    endtask
    task rreg(input [5:0] a, output [7:0] d);
        begin cs_n = 0; repeat (6) @(posedge clk); xfer({2'b01, a, 8'h00}, rr); xfer(16'h0000, rr); d = rr[7:0]; repeat (6) @(posedge clk); cs_n = 1; repeat (6) @(posedge clk); end
    endtask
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

    reg [15:0] cc; reg [7:0] bcc; reg [7:0] stt; reg [15:0] w; integer k0, nw;
    reg [7:0] lv;
    task read_fifo(input integer n);
        integer q;
        begin
            cs_n = 0; repeat (6) @(posedge clk); xfer(16'h0000, rr);
            for (q = 0; q < n; q = q + 1) begin xfer(16'h0000, w); $write(" %04x", w); end
            repeat (6) @(posedge clk); cs_n = 1; repeat (6) @(posedge clk);
        end
    endtask
    task put_burst(input integer n, input integer crc);                   // bytes txb[0..n-1] into the answer buffer, one chip select, then go
        integer q;
        begin
            cs_n = 0; repeat (6) @(posedge clk);
            for (q = 0; q < n; q = q + 1) xfer({2'b10, 6'd28, txb[q]}, rr);
            xfer({2'b10, 6'd29, 6'b0, crc[0], 1'b1}, rr);
            repeat (6) @(posedge clk); cs_n = 1; repeat (6) @(posedge clk);
        end
    endtask
    initial begin
        repeat (40) @(posedge clk);
        rreg(6'd4, stt); $display("(id register: a5 expected)"); rreg(6'd8, stt); $display("version = %02x", stt);
        wreg(6'd20, 8'hDE); wreg(6'd21, 8'hAD); wreg(6'd22, 8'hBE); wreg(6'd23, 8'hEF); wreg(6'd16, 8'h01);
        wreg(6'd0, 8'h02);                                                  // run
        rreg(6'd23, stt); $display("uid3 readback = %02x (ef)", stt);
        repeat (1500) @(posedge clk);                                       // idle calibration of the pause detector (256 samples)
        txb[0] = 8'h26; send_frame(1, 1);
        expect_answer(2, 0, {48'b0, 8'h00, 8'h04}, "REQA");
        txb[0] = 8'h93; txb[1] = 8'h20; send_frame(2, 0); bcc = 8'hDE ^ 8'hAD ^ 8'hBE ^ 8'hEF;
        expect_answer(5, 0, {24'b0, bcc, 8'hEF, 8'hBE, 8'hAD, 8'hDE}, "ANTICOLL");
        txb[0] = 8'h93; txb[1] = 8'h70; txb[2] = 8'hDE; txb[3] = 8'hAD; txb[4] = 8'hBE; txb[5] = 8'hEF; txb[6] = bcc; send_crc_frame(7);
        cc = crc_upd(16'h6363, 8'h20);
        expect_answer(3, 0, {40'b0, cc[15:8], cc[7:0], 8'h20}, "SELECT");
        rreg(6'd30, stt); $display("status = %02x (state 3 expected in bits 2:0)", stt); if (stt[2:0] != 3) errors = errors + 1;
        txb[0] = 8'hE0; txb[1] = 8'h50; send_crc_frame(2);
        repeat (600) @(posedge clk);
        rreg(6'd2, lv); $display("FIFO level = %0d (3 expected)", lv); if (lv != 3) errors = errors + 1;
        $write("FIFO words:"); read_fifo(3); $write("\n");
        // ATS from the firmware: burst of register writes in one chip select
        txb[0] = 8'h05; txb[1] = 8'h78; txb[2] = 8'h80; txb[3] = 8'h70; txb[4] = 8'h02; put_burst(5, 1);
        repeat (9000) @(posedge clk);
        decode_tag;
        cc = 16'h6363; for (k0 = 0; k0 < 5; k0 = k0 + 1) cc = crc_upd(cc, txb[k0]);
        $write("ATS answer: %0d bytes:", rn); for (k0 = 0; k0 < rn; k0 = k0 + 1) $write(" %02x", rxb[k0]); $write("\n");
        if (rn != 7 || rxb[0] != 8'h05 || rxb[4] != 8'h02 || rxb[5] != cc[7:0] || rxb[6] != cc[15:8]) begin errors = errors + 1; $display("  FAIL: ATS"); end
        $display("RESULT: %0d error(s)", errors);
        $finish;
    end
    initial begin #900000000; $display("TIMEOUT"); $finish; end
endmodule
