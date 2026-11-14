// Level monitor for the automatic gain control in the RP2040 firmware (the gain pins are driven by the RP2040). Own design, kept very small
// (the AGRV2KL48 is nearly full: every LUT counts).
//   activity : high while reader/tag modulation was seen in the current or the previous interval of 8192 clocks (0.6 to 1.2 ms) - the firmware must not switch the gain then
//   clip_q   : number of ADC samples at the rails (code <= 2 or >= 1021, or OTR) in the last complete interval, saturating at 15
//   seq      : toggles at the end of every interval (new snapshot available)
module agc_mon (
    input  wire       clk,
    input  wire       rst,
    input  wire [9:0] sample,
    input  wire       otr,
    input  wire       act_ev,        // pulse: modulation event (reader pause, tag subcarrier, reader edge)
    output wire       activity,
    output reg  [3:0] clip_q,
    output reg        seq
);
    reg [12:0] n;
    reg [3:0]  clip_c;
    reg        act_c, act_p;
    assign activity = act_c | act_p | act_ev;
    wire       clip   = otr || (sample[9:2] == 8'd0 && sample[1:0] != 2'd3) || (sample[9:2] == 8'd255 && sample[1:0] != 2'd0);
    wire [3:0] clip_n = (clip && clip_c != 4'd15) ? clip_c + 4'd1 : clip_c;
    always @(posedge clk) begin
        if (rst) begin
            n <= 0; clip_c <= 0; act_c <= 0; act_p <= 0; clip_q <= 0; seq <= 0;
        end else begin
            n <= n + 13'd1;
            if (n == 13'd8191) begin
                clip_q <= clip_n; seq <= ~seq; clip_c <= 0;
                act_p <= act_c | act_ev; act_c <= 1'b0;
            end else begin
                clip_c <= clip_n;
                if (act_ev) act_c <= 1'b1;
            end
        end
    end
endmodule
