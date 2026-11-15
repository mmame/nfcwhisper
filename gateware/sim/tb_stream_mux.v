`timescale 1ns/1ps
// Randomised test of stream_mux: two streams with bursts of up to 5 words on consecutive clocks (also at the same time), the output is decoded with the
// marker words and compared with the counters that generated the words (order and content), no word lost, no overflow, a marker before the first word.
module tb_stream_mux;
    reg clk = 0, rst = 1;
    reg a_en = 0, b_en = 0; reg [15:0] a_data = 0, b_data = 0;
    wire wr_en, ovf; wire [15:0] wr_data;
    stream_mux dut (.clk(clk), .rst(rst), .a_en(a_en), .a_data(a_data), .b_en(b_en), .b_data(b_data), .wr_en(wr_en), .wr_data(wr_data), .ovf(ovf));
    always #37 clk = ~clk;
    integer seed = 12345;
    integer na_sent = 0, nb_sent = 0, na_got = 0, nb_got = 0, errors = 0, markers = 0, cyc;
    integer a_burst = 0, b_burst = 0, a_gap = 0, b_gap = 0, st = -1;
    reg [15:0] w;
    function [15:0] a_word(input integer k); a_word = {2'b00, k[13:0]} ^ 16'h0155; endfunction     // top two bits 00 or 01
    function [15:0] b_word(input integer k); b_word = {3'b101, k[12:0]}; endfunction               // type B word, top three bits 101
    initial begin
        repeat (3) @(negedge clk); rst = 0;
        for (cyc = 0; cyc < 3000000; cyc = cyc + 1) begin
            @(negedge clk);
            a_en = 0; b_en = 0;
            if (na_sent < `N) begin
                if (a_burst > 0) begin a_en = 1; a_data = a_word(na_sent); na_sent = na_sent + 1; a_burst = a_burst - 1; end
                else if (a_gap > 0) a_gap = a_gap - 1;
                else begin a_burst = 1 + ($random(seed) & 3) + (($random(seed) & 7) == 0 ? 1 : 0); a_gap = 24 + ($random(seed) & 63); end
            end
            if (nb_sent < `N) begin
                if (b_burst > 0) begin b_en = 1; b_data = b_word(nb_sent); nb_sent = nb_sent + 1; b_burst = b_burst - 1; end
                else if (b_gap > 0) b_gap = b_gap - 1;
                else begin b_burst = 1 + ($random(seed) & 3) + (($random(seed) & 7) == 0 ? 1 : 0); b_gap = 20 + ($random(seed) & 63); end
            end
        end
        repeat (20) @(negedge clk);
        $display("stream_mux: A %0d/%0d, B %0d/%0d words, %0d markers, overflow %b, %0d error(s)", na_got, `N, nb_got, `N, markers, ovf, errors);
        if (na_got != `N || nb_got != `N || ovf) errors = errors + 1;
        $display("RESULT: %0d error(s)", errors);
        $finish;
    end
    always @(posedge clk) if (wr_en) begin
        w = wr_data;
        if (w == 16'hF000) begin st = 0; markers = markers + 1; end
        else if (w == 16'hF001) begin st = 1; markers = markers + 1; end
        else if (st < 0) begin errors = errors + 1; $display("word %h before any marker", w); end
        else if (st == 0) begin if (w !== a_word(na_got)) begin errors = errors + 1; if (errors < 8) $display("A word %0d: got %h expected %h", na_got, w, a_word(na_got)); end na_got = na_got + 1; end
        else begin if (w !== b_word(nb_got)) begin errors = errors + 1; if (errors < 8) $display("B word %0d: got %h expected %h", nb_got, w, b_word(nb_got)); end nb_got = nb_got + 1; end
    end
endmodule
