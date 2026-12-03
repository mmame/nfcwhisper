// Field-locked ADC sampling. The ADC clock comes from the local 13.56 MHz oscillator, which is a few ppm off the reader carrier, so one sample per carrier cycle beats through the carrier
// phase (the code sweeps rail to rail in about 10 ms) and a pause cannot be seen reliably. Here the comparator on the carrier (`fclk`, FIELD_CLK) is used to find where the carrier sits in
// the six fast clock phases (`ph`, 81.36 MHz = 6 x 13.56 MHz) and the ADC sample point is steered to follow it: one ADC clock per carrier cycle, always at the same carrier phase (+-30 degrees).
//   e_f   = fast clock phase of the rising comparator edge, filtered: a signed counter goes up for edges later than e_f (by 1..2 phases), down for earlier
//           ones (1..3), back toward 0 for edges at e_f; at +-HYST (255 = 19 us of consistent edges) e_f moves one phase in that direction. A symmetric
//           spread of the edges cancels, the slow drift between the local clock and the carrier gets through as one clean step per boundary, and a wrong
//           start walks back step by step. (Before, two agreeing edges were enough: at a boundary the sample point flickered between two phases and the
//           level spikes looked like card subcarrier to the tag detector, measured 2026-12-03. A first try with plain hysteresis around the current
//           phase locked onto outliers and broke the card emulation.)
//   sel   = (e_f + k) mod 6 : fast clock phase at which the ADC clock is launched. k absorbs the fixed delays (comparator, synchroniser, ADC, board) and is calibrated on the hardware; man = 1: sel = k.
//   adc_clk_o: 50 % duty (three fast clocks each), rising edge visible in the cycle after ph == sel. The ADC data is taken three fast clocks (37 ns) after the launch edge, handed on at ph == 2,
//   which is 3 fast clocks away from the 13.56 MHz clock edge that takes s_stage over.
module fl_sampler #(parameter [7:0] HYST = 8'd255) (
    input  wire       clk_f,
    input  wire [2:0] ph,
    input  wire       fclk,
    input  wire [9:0] adc_d,
    input  wire [2:0] k,
    input  wire       man,
    output reg        adc_clk_o,
    output reg  [9:0] s_stage,
    output reg  [2:0] e_f = 3'd0,
    output reg  [2:0] sel,
    output wire       active
);
    reg [2:0] f = 3'b000, capph = 3'd0; reg [7:0] hmag = 8'd0; reg hlate = 1'b0;      // signed count as direction + magnitude (a signed counter made the router fail on its carry chain)
    reg [9:0] act = 10'd0, cap_f = 10'd0; reg [2:0] sel_q = 3'd0; reg [3:0] hold = 4'd0;
    wire [3:0] dd   = {1'b0, ph} + 4'd6 - {1'b0, e_f};          // (ph - e_f) mod 6
    wire       late = ((dd >= 4'd6) ? dd - 4'd6 : dd) <= 4'd2;   // 1..2 phases later (0 is handled first); 3..5 = earlier
    wire [3:0] sum  = {1'b0, e_f} + {1'b0, k};
    wire [2:0] sel_a = (sum >= 4'd6) ? sum[2:0] - 3'd6 : sum[2:0];
    wire [3:0] d    = {1'b0, ph} + 4'd6 - {1'b0, sel};
    wire [3:0] phr  = (d >= 4'd6) ? d - 4'd6 : d;
    wire [3:0] c3   = {1'b0, sel} + 4'd3;
    assign active = (act != 10'd0);
    always @(posedge clk_f) begin
        f <= {f[1:0], fclk};
        if (f[1] && !f[2]) begin
            act <= 10'd1023;
            if (ph == e_f) begin if (hmag != 8'd0) hmag <= hmag - 8'd1; end
            else if (hmag == 8'd0 || hlate == late) begin                    // same direction as the count (or count empty): count up, step at HYST
                hlate <= late;
                if (hmag == HYST) begin hmag <= 8'd0; e_f <= late ? ((e_f == 3'd5) ? 3'd0 : e_f + 3'd1) : ((e_f == 3'd0) ? 3'd5 : e_f - 3'd1); end
                else hmag <= hmag + 8'd1;
            end else hmag <= hmag - 8'd1;                                     // opposite direction: count down
        end else if (act != 10'd0) act <= act - 10'd1;
        sel       <= man ? k : sel_a;
        sel_q     <= sel;
        if (sel_q != sel) hold <= 4'd12; else if (hold != 4'd0) hold <= hold - 4'd1;       // the sample point just moved: one sample may be taken at the wrong time, keep the old one
        adc_clk_o <= (phr < 4'd3);
        capph     <= (c3 >= 4'd6) ? c3[2:0] - 3'd6 : c3[2:0];
        if (ph == capph) cap_f <= adc_d;
        if (ph == 3'd2 && hold == 4'd0) s_stage <= cap_f;
    end
endmodule
