`timescale 1ns/1ps
// Dual mode through the top level (ctrl = run + dual): the FIFO carries type A and type B words, separated by marker words (0xF000 = A, 0xF001 = B).
// The signal is the one of the single mode tests; the stream of that type must be identical to the single mode result, the other stream is only counted.
//   -DDUAL_A  type A signal (vec_codes.hex, expected words vec_spi_words.hex)       iverilog -g2012 -DDUAL_A -DNSAMP=15536 -DNEXP=46 ...
//   -DDUAL_B  type B signal (vec_bm_*.hex)                                           iverilog -g2012 -DDUAL_B -DNSAMP=21761 -DNE=16 -DNT=13 ...
//   -DAUTO      with any of them: ctrl bit 5 (automatic choice of the tag side) is set as well; the state (register 11 bits 5:4) is printed
//   -DDUAL_MIX  type A session followed by a type B session (model/gen_vectors_mix.py): the LAST NE type B reader edge words must be those of the B session
//                (the type A pauses before them produce edge words too, they are only counted)   iverilog -g2012 -DDUAL_MIX -DNSAMP=28397 -DNE=16 -DNT=13 ...
module tb_top_dual;
    reg clk = 0;
    reg [9:0]  mem [0:524287];
    reg [15:0] expw [0:1023];
    reg [15:0] ewd [0:255];
    reg [15:0] twd [0:255];
    reg [9:0] adc_d;
    reg cs_n = 1, sck = 0, mosi = 0;
    wire miso, irq, adc_clk;
    integer n, i, errors, nw, st, ia, ib, ie, it, is, nsync_bad, nmark, nother;
    reg [15:0] rx, got;
    reg [15:0] ge [0:1023];
    integer nge, k0;
    reg [7:0] r_ctrl, r_ovf;
    top_sniffer dut (.clk(clk), .adc_d(adc_d), .adc_otr(1'b0), .adc_clk(adc_clk), .spi_cs_n(cs_n), .spi_sck(sck),
                     .spi_mosi(mosi), .spi_miso(miso), .irq(irq));
    always #37 clk = ~clk;
`ifdef DUAL_MIX
    defparam dut.u_fifo.AW = 10;                      // the mixed run produces many type B edge words for the type A pauses and the type A answer; the test reads the FIFO only at the end
`endif
    task xfer(input [15:0] tx, output [15:0] r);
        integer b;
        begin
            r = 0;
            for (b = 15; b >= 0; b = b - 1) begin mosi = tx[b]; #46; sck = 1; r[b] = miso; #46; sck = 0; end
        end
    endtask
    task rreg(input [5:0] a, output [7:0] v);
        begin cs_n = 0; repeat (6) @(posedge clk); xfer({2'b01, a, 8'h00}, rx); xfer(16'h0000, got); repeat (6) @(posedge clk); cs_n = 1; repeat (6) @(posedge clk); v = got[7:0]; end
    endtask
    reg [7:0] lv_lo, lv_hi, r_pd;
`ifdef AUTO
    localparam [7:0] CTRL_EXP = 8'h32;
`else
    localparam [7:0] CTRL_EXP = 8'h12;
`endif
    initial begin
`ifdef DUAL_A
        $readmemh("vec_codes.hex", mem); $readmemh("vec_spi_words.hex", expw);
`elsif DUAL_MIX
        $readmemh("vec_mix_codes.hex", mem); $readmemh("vec_mix_edges.hex", ewd); $readmemh("vec_bm_tag.hex", twd);
`else
        $readmemh("vec_bm_codes.hex", mem); $readmemh("vec_bm_edges.hex", ewd); $readmemh("vec_bm_tag.hex", twd);
`endif
        errors = 0; nge = 0; st = -1; ia = 0; ib = 0; ie = 0; it = 0; is = 0; nsync_bad = 0; nmark = 0; nother = 0;
        adc_d = mem[0];
        repeat (30) @(posedge clk);
        fork
            begin cs_n = 0; repeat (6) @(posedge clk); `ifdef AUTO
                                                                              xfer(16'h8032, rx);
`else
                                                                              xfer(16'h8012, rx);
`endif repeat (6) @(posedge clk); cs_n = 1; repeat (6) @(posedge clk); end   // run + dual
        join_none
        @(negedge dut.rst_d);
        for (n = 1; n < `NSAMP + 80; n = n + 1) begin
            @(negedge clk); adc_d = (n < `NSAMP) ? mem[n] : mem[`NSAMP-1];
        end
        repeat (10) @(posedge clk);
        rreg(6'd0, r_ctrl); rreg(6'd9, r_ovf); rreg(6'd11, r_pd); rreg(6'd2, lv_lo); rreg(6'd3, lv_hi);
        nw = {lv_hi[1:0], lv_lo};
        $display("ctrl %02x (expect %02x), queue overflow bit %b (expect 0), protocol state %0d (0 unknown, 1 A, 2 B), FIFO level %0d words", r_ctrl, CTRL_EXP, r_ovf[2], r_pd[5:4], nw);
        if (r_ctrl !== CTRL_EXP || r_ovf[2] !== 1'b0 || lv_hi[7]) errors = errors + 1;
        cs_n = 0; repeat (6) @(posedge clk); xfer(16'h0000, rx);
        for (i = 0; i < nw; i = i + 1) begin
            xfer(16'h0000, got);
            if (got == 16'hF000) begin st = 0; nmark = nmark + 1; end
            else if (got == 16'hF001) begin st = 1; nmark = nmark + 1; end
            else if (st < 0) begin errors = errors + 1; $display("word %h before any marker", got); end
`ifdef DUAL_A
            else if (st == 0) begin
                if (got !== expw[ia]) begin errors = errors + 1; if (errors < 8) $display("A word %0d: got %h expected %h", ia, got, expw[ia]); end
                ia = ia + 1;
            end else nother = nother + 1;
`else
            else if (st == 1) begin
                case (got[15:13])
                    3'b000: begin if (got[12:0] !== ((4096 * is) >> 2)) begin nsync_bad = nsync_bad + 1; $display("bad sync %h", got); end is = is + 1; end
`ifdef DUAL_MIX
                    3'b010, 3'b011: begin ge[nge] = got; nge = nge + 1; ie = ie + 1; end
`else
                    3'b010, 3'b011: begin if (ie < `NE && got !== ewd[ie]) begin errors = errors + 1; $display("edge %0d: got %h expected %h", ie, got, ewd[ie]); end ie = ie + 1; end
`endif
`ifdef DUAL_MIX
                    3'b100, 3'b101, 3'b110: begin if (it < `NT && got[15:13] != 3'b100 && got !== twd[it]) begin errors = errors + 1; $display("tag word %0d: got %h expected %h", it, got, twd[it]); end it = it + 1; end   // the SOF word holds the window index, which depends on the absolute time
`else
                    3'b100, 3'b101, 3'b110: begin if (it < `NT && got !== twd[it]) begin errors = errors + 1; $display("tag word %0d: got %h expected %h", it, got, twd[it]); end it = it + 1; end
`endif
                    default: begin errors = errors + 1; $display("unknown B word %h", got); end
                endcase
            end else nother = nother + 1;
`endif
        end
        repeat (6) @(posedge clk); cs_n = 1;
`ifdef DUAL_A
        $display("type A words %0d (expected %0d), other stream words %0d, markers %0d", ia, `NEXP, nother, nmark);
        if (ia != `NEXP) errors = errors + 1;
`else
`ifdef DUAL_MIX
        $display("mixed: %0d type B edge words in total (type A session before the B session produces %0d), B session expected %0d, tag words %0d, other stream words %0d, markers %0d", ie, ie - `NE, `NE, it, nother, nmark);
        if (ie < `NE || it != `NT) errors = errors + 1;
        else for (k0 = 0; k0 < `NE; k0 = k0 + 1) if (ge[ie - `NE + k0] !== ewd[k0]) begin errors = errors + 1; $display("B session edge %0d: got %h expected %h", k0, ge[ie - `NE + k0], ewd[k0]); end
`else
        $display("type B: reader edges %0d (expected %0d), tag words %0d (expected %0d), sync words %0d (bad %0d), other stream words %0d, markers %0d", ie, `NE, it, `NT, is, nsync_bad, nother, nmark);
        if (ie != `NE || it != `NT || nsync_bad != 0) errors = errors + 1;
`endif
`endif
        $display("RESULT: %0d error(s)", errors);
        $finish;
    end
endmodule
