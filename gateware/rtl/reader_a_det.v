// Type A reader (pause) detector. Baseline = mean of the first 256 samples after rst (idle carrier, AC-coupled chain).
// Pause starts when sample < base - drop_on, ends when sample > base - drop_off (hysteresis, drop_on > drop_off).
// Outputs: 'carrier' per sample (1 = no pause) and, per 16-sample window, 'win_pause' = any pause sample in the window.
module reader_a_det #(
    parameter W = 10
) (
    input  wire         clk,
    input  wire         rst,
    input  wire [W-1:0] sample,
    input  wire [W-1:0] drop_on,
    input  wire [W-1:0] drop_off,
    output reg          carrier,
    output reg          win_pause,
    output reg          win_valid,
    output reg          calibrated
);
    reg [8:0]    n;
    reg [W+8:0]  sum;
    reg [W-1:0]  base;
    reg [3:0]    cnt;
    reg          seen;
    wire signed [W+1:0] x      = {2'b00, sample};
    wire signed [W+1:0] t_on   = $signed({2'b00, base}) - $signed({2'b00, drop_on});
    wire signed [W+1:0] t_off  = $signed({2'b00, base}) - $signed({2'b00, drop_off});
    wire        carrier_n = (x < t_on) ? 1'b0 : ((x > t_off) ? 1'b1 : carrier);
    always @(posedge clk) begin
        win_valid <= 1'b0;
        if (rst) begin
            n <= 0; sum <= 0; base <= 0; calibrated <= 0; carrier <= 1; cnt <= 0; seen <= 0; win_pause <= 0;
        end else begin
            cnt <= cnt + 4'd1;
            if (!calibrated) begin
                sum <= sum + sample;
                n <= n + 9'd1;
                if (n == 9'd255) begin calibrated <= 1'b1; base <= (sum + sample) >> 8; end
                carrier <= 1'b1;
            end else
                carrier <= carrier_n;
            if (cnt == 4'd15) begin
                win_pause <= seen | (calibrated & ~carrier_n);
                win_valid <= 1'b1;
                seen <= 1'b0;
            end else if (calibrated & ~carrier_n)
                seen <= 1'b1;
        end
    end
endmodule
