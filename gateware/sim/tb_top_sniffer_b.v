`timescale 1ns/1ps
module tb_top_sniffer_b;
    reg clk = 0;
    reg [9:0]  mem [0:65535];
    reg [15:0] ewd [0:255];
    reg [15:0] twd [0:255];
    reg [9:0] adc_d;
    reg cs_n = 1, sck = 0, mosi = 0;
    wire miso, irq, adc_clk;
    reg [7:0] pd_f, pd_a, pd_b;
    integer n, i, errors, nw, ie, it, is, nsync_bad;
    reg [15:0] rx, got;
    top_sniffer dut (.clk(clk), .adc_d(adc_d), .adc_otr(1'b0), .adc_clk(adc_clk), .spi_cs_n(cs_n), .spi_sck(sck),
                     .spi_mosi(mosi), .spi_miso(miso), .irq(irq));
    always #37 clk = ~clk;
    task xfer(input [15:0] tx, output [15:0] r);     // SCK period 92 ns (10.8 MHz), MISO sampled at the rising edge
        integer b;
        begin
            r = 0;
            for (b = 15; b >= 0; b = b - 1) begin
                mosi = tx[b]; #46;
                sck = 1; r[b] = miso; #46;
                sck = 0;
            end
        end
    endtask
    initial begin
        $readmemh("vec_bm_codes.hex", mem);
        $readmemh("vec_bm_edges.hex", ewd);
        $readmemh("vec_bm_tag.hex", twd);
        errors = 0; ie = 0; it = 0; is = 0; nsync_bad = 0;
        adc_d = mem[0];
        repeat (30) @(posedge clk);
        fork
            begin cs_n = 0; repeat (6) @(posedge clk); xfer(16'h8003, rx); repeat (6) @(posedge clk); cs_n = 1; repeat (6) @(posedge clk); end   // run, mode B
        join_none
        @(negedge dut.rst_d);
        for (n = 1; n < `NSAMP + 80; n = n + 1) begin
            @(negedge clk); adc_d = (n < `NSAMP) ? mem[n] : mem[`NSAMP-1];
        end
        repeat (10) @(posedge clk);
        cs_n = 0; repeat (6) @(posedge clk); xfer(16'h4200, rx); xfer(16'h0000, got); repeat (6) @(posedge clk); cs_n = 1; repeat (6) @(posedge clk);
        nw = got[7:0];
        // protocol detection registers (11 flags, 12 type A count, 13 type B count): read before the FIFO is drained
        cs_n = 0; repeat (6) @(posedge clk); xfer(16'h4B00, rx); xfer(16'h0000, got); repeat (6) @(posedge clk); cs_n = 1; repeat (6) @(posedge clk); pd_f = got[7:0];
        cs_n = 0; repeat (6) @(posedge clk); xfer(16'h4C00, rx); xfer(16'h0000, got); repeat (6) @(posedge clk); cs_n = 1; repeat (6) @(posedge clk); pd_a = got[7:0];
        cs_n = 0; repeat (6) @(posedge clk); xfer(16'h4D00, rx); xfer(16'h0000, got); repeat (6) @(posedge clk); cs_n = 1; repeat (6) @(posedge clk); pd_b = got[7:0];
        $display("protocol detection: flags %b, type A evidence %0d, type B evidence %0d (expected: %s)", pd_f[3:0], pd_a, pd_b, "type B");
        if (0 ? !(pd_a > 0 && pd_b == 0 && pd_f[3:0] == 4'b1001) : !(pd_b > 0 && pd_a == 0 && pd_f[3:0] == 4'b1110)) begin errors = errors + 1; $display("protocol detection FAILED"); end
        $display("FIFO level = %0d words (expected %0d edges + %0d tag words + syncs)", nw, `NE, `NT);
        cs_n = 0; repeat (6) @(posedge clk); xfer(16'h0000, rx);
        for (i = 0; i < nw; i = i + 1) begin
            xfer(16'h0000, got);
            case (got[15:13])
                3'b000: begin if (got[12:0] !== ((4096 * is) >> 2)) begin nsync_bad = nsync_bad + 1; $display("bad sync %h", got); end is = is + 1; end
                3'b010, 3'b011: begin
                    if (got !== ewd[ie]) begin errors = errors + 1; $display("edge %0d: got %h expected %h", ie, got, ewd[ie]); end
                    ie = ie + 1; end
                3'b100, 3'b101, 3'b110: begin
                    if (got !== twd[it]) begin errors = errors + 1; $display("tag word %0d: got %h expected %h", it, got, twd[it]); end
                    it = it + 1; end
                default: begin errors = errors + 1; $display("unknown word %h", got); end
            endcase
        end
        repeat (6) @(posedge clk); cs_n = 1;
        $display("reader edges %0d (expected %0d), tag words %0d (expected %0d), sync words %0d (bad %0d), errors %0d", ie, `NE, it, `NT, is, nsync_bad, errors);
        $finish;
    end
endmodule
