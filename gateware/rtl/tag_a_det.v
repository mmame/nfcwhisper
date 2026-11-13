// Type A tag detector stage: threshold from an idle calibration, one tick bit per correlator window.
// Calibration: the first 16 windows after rst/rearm are averaged (mean) and the maximum is tracked;
// thr = mean + 2*(max - mean) + margin.  Afterwards tick = (amp > thr).  Own design.
module tag_a_det #(
    parameter AW = 15
) (
    input  wire          clk,
    input  wire          rst,
    input  wire [7:0]    margin,
    input  wire [AW-1:0] amp,
    input  wire          valid,
    output reg           tick,
    output reg           tick_valid,
    output reg           calibrated,
    output reg  [AW-1:0] thr
);
    reg [4:0]    n;
    reg [AW+3:0] sum;
    reg [AW-1:0] mx;
    wire [AW+3:0] sum_n = sum + amp;
    wire [AW-1:0] mx_n  = (amp > mx) ? amp : mx;
    wire [AW-1:0] mean_n = sum_n[AW+3:4];
    always @(posedge clk) begin
        tick_valid <= 1'b0;
        if (rst) begin
            n <= 0; sum <= 0; mx <= 0; calibrated <= 0; thr <= {AW{1'b1}}; tick <= 0;
        end else if (valid) begin
            if (!calibrated) begin
                sum <= sum_n; mx <= mx_n; n <= n + 1;
                if (n == 5'd15) begin
                    calibrated <= 1'b1;
                    thr <= mean_n + ((mx_n - mean_n) << 1) + margin;
                end
            end else begin
                tick <= (amp > thr);
                tick_valid <= 1'b1;
            end
        end
    end
endmodule
