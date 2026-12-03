`timescale 1ns/1ps
// spi_slave + fifo16: words are written continuously (a counter) while the master reads in short bursts of exactly the
// FIFO level (as the firmware does: level read, then one burst). Every word must arrive exactly once and in order.
// Before the fix the slave popped the word after the last one of a burst at load time and lost it when chip select rose.
module tb_spi_fifo;
    reg clk = 0, rst = 1;
    always #6 clk = ~clk;                                  // ~81 MHz like clk_f
    reg cs_n = 1, sck = 0, mosi = 0; wire miso;
    wire f_rd, f_empty, f_ovf; wire [15:0] f_dout; wire [9:0] level;
    reg wr_en = 0; reg [15:0] wr_data = 16'd1;
    fifo16 #(.AW(9)) u_fifo (.clk(clk), .rst(rst), .clear(1'b0), .wr_en(wr_en), .wr_data(wr_data), .rd_en(f_rd), .rd_data(f_dout), .level(level), .empty(f_empty), .overflow(f_ovf));
    wire reg_wr; wire [5:0] reg_waddr, reg_raddr; wire [7:0] reg_wdata;
    spi_slave u_spi (.clk(clk), .rst(rst), .cs_n_i(cs_n), .sck_i(sck), .mosi_i(mosi), .miso(miso), .fifo_rd(f_rd), .fifo_dout(f_dout), .fifo_empty(f_empty),
                     .reg_wr(reg_wr), .reg_waddr(reg_waddr), .reg_wdata(reg_wdata), .reg_raddr(reg_raddr), .reg_rdata(level[7:0]));
    // writer: one word every 37 clocks
    integer wc = 0;
    always @(posedge clk) begin
        wr_en <= 1'b0;
        if (!rst) begin wc = wc + 1; if (wc == 37) begin wc = 0; wr_en <= 1'b1; end end
        if (wr_en) wr_data <= wr_data + 16'd1;
    end
    // master, mode 0, SCK period 100 ns
    task xfer16(input [15:0] out, output [15:0] in);
        integer i;
        begin
            for (i = 15; i >= 0; i = i - 1) begin
                mosi = out[i]; #50; sck = 1; in[i] = miso; #50; sck = 0;
            end
        end
    endtask
    reg [15:0] r, expect_w; integer burst, k, n, errors = 0, got = 0;
    initial begin
        expect_w = 16'd1;
        #100 rst = 0; #2000;
        for (burst = 0; burst < 300; burst = burst + 1) begin
            // level read (register 2): command 01 000010, then one word
            cs_n = 0; #100; xfer16(16'h4200, r); xfer16(16'h0000, r); #100; cs_n = 1; #300;
            n = r[7:0];
            if (n > 0) begin
                cs_n = 0; #100; xfer16(16'h0000, r);
                for (k = 0; k < n; k = k + 1) begin
                    xfer16(16'h0000, r); got = got + 1;
                    if (r !== expect_w) begin errors = errors + 1; if (errors < 6) $display("burst %0d word %0d: got %0d, expected %0d", burst, k, r, expect_w); expect_w = r; end
                    expect_w = expect_w + 16'd1;
                end
                #100; cs_n = 1;
            end
            #(200 + (burst % 7) * 150);
        end
        $display("words read %0d, errors %0d", got, errors);
        $display("RESULT: %0d error(s)", errors); $finish;
    end
endmodule
