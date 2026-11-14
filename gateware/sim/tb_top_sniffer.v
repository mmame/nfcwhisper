`timescale 1ns/1ps
module tb_top_sniffer;
    reg clk = 0;
    reg [9:0] mem [0:524287];
    reg [15:0] expw [0:1023];
    reg [9:0] adc_d;
    reg cs_n = 1, sck = 0, mosi = 0;
    wire miso, irq, adc_clk;
    integer n, i, errors, nw;
    reg [15:0] rx, got;
    top_sniffer dut (.clk(clk), .adc_d(adc_d), .adc_otr(1'b0), .adc_clk(adc_clk), .spi_cs_n(cs_n), .spi_sck(sck),
                     .spi_mosi(mosi), .spi_miso(miso), .irq(irq));
    always #37 clk = ~clk;

    task xfer(input [15:0] tx, output [15:0] r);   // one 16-bit word, CS handled by the caller, SCK period 12 clocks
        integer b;
        begin
            r = 0;
            for (b = 15; b >= 0; b = b - 1) begin
                mosi = tx[b]; repeat (3) @(posedge clk);
                sck = 1;      r[b] = miso; repeat (3) @(posedge clk);   // master samples MISO at the rising edge
                sck = 0;      repeat (0) @(posedge clk);
                repeat (3) @(posedge clk);
            end
        end
    endtask

    initial begin
        $readmemh("vec_codes.hex", mem);
        $readmemh("vec_spi_words.hex", expw);
        errors = 0;
        adc_d = mem[0];
        repeat (30) @(posedge clk);
        // register write: ctrl = run (0x02), mode A
        fork
            begin cs_n = 0; repeat (6) @(posedge clk); xfer(16'h8002, rx); repeat (6) @(posedge clk); cs_n = 1; repeat (6) @(posedge clk); end
        join_none
        @(posedge dut.run);                 // sample 0 is on adc_d until here; the next negedge presents sample 1
        for (n = 1; n < `NSAMP + 40; n = n + 1) begin
            @(negedge clk); adc_d = (n < `NSAMP) ? mem[n] : mem[`NSAMP-1];
        end
        repeat (10) @(posedge clk);
        // read id, level
        cs_n = 0; repeat (6) @(posedge clk); xfer(16'h4400, rx); xfer(16'h0000, got); repeat (6) @(posedge clk); cs_n = 1; repeat (6) @(posedge clk);
        $display("id register = %h (expect a5)", got[7:0]);
        cs_n = 0; repeat (6) @(posedge clk); xfer(16'h4200, rx); xfer(16'h0000, got); repeat (6) @(posedge clk); cs_n = 1; repeat (6) @(posedge clk);
        nw = got[7:0];
        $display("FIFO level (low byte) = %0d, expected words %0d, irq=%b", nw, `NEXP, irq);
        // FIFO stream
        cs_n = 0; repeat (6) @(posedge clk); xfer(16'h0000, rx);
        for (i = 0; i < `NEXP; i = i + 1) begin
            xfer(16'h0000, got);
            if (got !== expw[i]) begin errors = errors + 1; if (errors < 6) $display("word %0d: got %h expected %h", i, got, expw[i]); end
        end
        repeat (6) @(posedge clk); cs_n = 1;
        $display("SPI words checked: %0d, errors: %0d", `NEXP, errors);
        $finish;
    end
endmodule
