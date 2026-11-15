`timescale 1ns/1ps
module tb_reader_b_edge;
    reg clk = 0, rst = 1;
    reg [9:0]  mem [0:65535];
    reg [16:0] expv [0:255];
    reg [9:0]  sample = 0;
    wire edge_valid, edge_dir, calibrated; wire [15:0] edge_time;
    integer n, ne, errors;
    reader_b_edge dut (.clk(clk), .rst(rst), .sample(sample), .unlock(1'b0), .edge_valid(edge_valid), .edge_dir(edge_dir),
                       .edge_time(edge_time), .calibrated(calibrated));
    always #37 clk = ~clk;
    initial begin
        $readmemh("vec_b_codes.hex", mem);
        $readmemh("vec_b_edges.hex", expv);
        ne = 0; errors = 0;
        repeat (3) @(negedge clk); sample = mem[0]; rst = 0;   // sample 0 is present at the first active edge
        for (n = 1; n < `NSAMP + 8; n = n + 1) begin
            @(negedge clk);
            if (edge_valid) begin
                if ({edge_time, edge_dir} !== expv[ne]) begin errors = errors + 1; $display("edge %0d: got t=%0d dir=%0d, expected %0d", ne, edge_time, edge_dir, expv[ne]); end
                ne = ne + 1;
            end
            sample = (n < `NSAMP) ? mem[n] : mem[`NSAMP-1];
        end
        $display("edges found %0d (expected %0d), errors %0d", ne, `NEXP, errors);
        $finish;
    end
endmodule
