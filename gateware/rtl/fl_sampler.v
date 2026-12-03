// Field-locked ADC sampling. The ADC clock comes from the local 13.56 MHz oscillator, which is a few ppm off the reader carrier, so one sample per carrier cycle beats through the carrier
// phase (the code sweeps rail to rail in about 10 ms) and a pause cannot be seen reliably. Here the comparator on the carrier (`fclk`, FIELD_CLK) is used to find where the carrier sits in
// the six fast clock phases (`ph`, 81.36 MHz = 6 x 13.56 MHz) and the ADC sample point is steered to follow it: one ADC clock per carrier cycle, always at the same carrier phase (+-30 degrees).
//   e_f   = fast clock phase of the rising comparator edge (accepted when two successive edges agree: no chatter at the boundary between two phases)
//   sel   = (e_f + k) mod 6 : fast clock phase at which the ADC clock is launched. k absorbs the fixed delays (comparator, synchroniser, ADC, board) and is calibrated on the hardware; man = 1: sel = k.
//   adc_clk_o: 50 % duty (three fast clocks each), rising edge visible in the cycle after ph == sel. The ADC data is taken three fast clocks (37 ns) after the launch edge, handed on at ph == 2,
//   which is 3 fast clocks away from the 13.56 MHz clock edge that takes s_stage over.
module fl_sampler (
    input  wire       clk_f,
    input  wire [2:0] ph,
    input  wire       fclk,
    input  wire [9:0] adc_d,
    input  wire [2:0] k,
    input  wire       man,
    output reg        adc_clk_o,
    output reg  [9:0] s_stage,
    output reg  [2:0] e_f,
    output reg  [2:0] sel,
    output wire       active
);
    reg [2:0] f = 3'b000, e_raw = 3'd7, capph = 3'd0;
    reg [9:0] act = 10'd0, cap_f = 10'd0; reg [2:0] sel_q = 3'd0; reg [3:0] hold = 4'd0;
    wire [3:0] sum  = {1'b0, e_f} + {1'b0, k};
    wire [2:0] sel_a = (sum >= 4'd6) ? sum[2:0] - 3'd6 : sum[2:0];
    wire [3:0] d    = {1'b0, ph} + 4'd6 - {1'b0, sel};
    wire [3:0] phr  = (d >= 4'd6) ? d - 4'd6 : d;
    wire [3:0] c3   = {1'b0, sel} + 4'd3;
    assign active = (act != 10'd0);
    always @(posedge clk_f) begin
        f <= {f[1:0], fclk};
        if (f[1] && !f[2]) begin
            e_raw <= ph; act <= 10'd1023;
            if (ph == e_raw) e_f <= ph;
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
