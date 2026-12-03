// Type A reader (pause) detector. Baseline = mean of the first 256 samples after rst (idle carrier, AC-coupled chain);
// pause evaluation starts with sample 257.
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
    input  wire         refr,        // 1 = ignore a second dip within 96 clocks of a pause start (transient of the carrier after a pause; card emulation)
    input  wire         track,       // 1 = the baseline follows the carrier (peak hold, decays 1 count per 8 clocks): used by the card emulation, where the level drifts slowly
    input  wire         frac,        // 1 (with track) = relative thresholds: a pause starts below half of the tracked peak and ends above 5/8 of it, the peak decays 1 count per 4 clocks (sniffer: the sampled carrier level drifts and steps with the phase of the field locked sampling, the pause is the full carrier)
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
    // thresholds are registered once, when the baseline is known (keeps the subtractions out of the compare path;
    // the AGM router failed on the shared carry chains of the combinational version). drop_on/drop_off are sampled at that moment.
    reg [W-1:0] pk; reg [2:0] dcy;
    reg [W:0] t_on, t_off;                         // bit W set = negative result (drop larger than the baseline)
    wire [W+8:0]        sum_n  = sum + sample;
    wire        low_c     = ~t_on[W] & (sample < t_on[W-1:0]);     // unsigned compares: the AGM router failed on signed 12-bit chains
    wire        high_c    =  t_off[W] | (sample > t_off[W-1:0]);
    // frac (sniffer): a pause must stay low for 16 samples in a row. The load modulation of the card (847 kHz subcarrier) pulls the sampled carrier below half for at most
    // half a subcarrier period (8 samples) at a time and was reported as reader pauses (bogus reader frames, the card frame was suppressed); a reader pause lasts 2..3 us (27..40 samples).
    // All pause starts are reported 15 samples late (the same delay for every pause).
    reg [3:0]   lrun;
    reg         low_d;                                           // previous sample was low: with `refr` a pause needs two low samples in a row (a single bad sample is not a pause)
    wire        carrier_r = (low_c & (low_d | ~refr) & (~frac | (lrun == 4'd15))) ? 1'b0 : (high_c ? 1'b1 : carrier);
    // refractory (card emulation): the carrier rebuilds with a transient after a pause, which showed up as a second pause about 36 clocks after the first. After a pause has ended, dips
    // within 96 clocks of its start are ignored (the next real pause start is at least 128 clocks away: two half cells of the modified Miller code).
    reg [6:0]   rf; reg rel;
    wire        carrier_n = (!carrier_r && refr && rf != 7'd0 && rel) ? 1'b1 : carrier_r;
    always @(posedge clk) begin
        win_valid <= 1'b0;
        if (rst) begin
            n <= 0; sum <= 0; base <= 0; calibrated <= 0; carrier <= 1; cnt <= 0; seen <= 0; win_pause <= 0; rf <= 7'd0; rel <= 1'b0; low_d <= 1'b0; lrun <= 4'd0;
        end else begin
            cnt <= cnt + 4'd1; low_d <= low_c;
            lrun <= low_c ? (lrun == 4'd15 ? 4'd15 : lrun + 4'd1) : 4'd0;
            if (carrier && !carrier_n) begin rf <= 7'd96; rel <= 1'b0; end
            else begin if (rf != 7'd0) rf <= rf - 7'd1; if (!carrier && carrier_n) rel <= 1'b1; end
            if (!calibrated) begin
                sum <= sum + sample;
                n <= n + 9'd1;
                if (n == 9'd255) base <= sum_n[W+8:8];                  // sample 255 is the last calibration sample
                if (n == 9'd256) begin                                // one cycle later: thresholds, then evaluation starts with sample 257
                    t_on  <= {1'b0, base} - {1'b0, drop_on};
                    t_off <= {1'b0, base} - {1'b0, drop_off};
                    pk <= base; dcy <= 3'd0;
                    calibrated <= 1'b1;
                end
                carrier <= 1'b1;
            end else begin
                carrier <= carrier_n;
                if (track) begin
                    dcy <= dcy + 3'd1;
                    if (sample > pk) pk <= sample; else if ((frac ? dcy[1:0] == 2'd0 : dcy == 3'd0) && pk != {W{1'b0}}) pk <= pk - 1'b1;           // also decays during a pause (a few counts in 3 us): a baseline that stops following would hold the detector low for ever when the level has sagged
                    if (frac) begin t_on <= {2'b00, pk[W-1:1]}; t_off <= {2'b00, pk[W-1:1]} + {4'b0000, pk[W-1:3]}; end
                    else begin
                    t_on  <= {1'b0, pk} - {1'b0, drop_on};         // registered: one clock behind the baseline, no carry chain in the compare path
                    t_off <= {1'b0, pk} - {1'b0, drop_off};
                    end
                end
            end
            if (cnt == 4'd15) begin
                win_pause <= seen | (calibrated & ~carrier_n);
                win_valid <= 1'b1;
                seen <= 1'b0;
            end else if (calibrated & ~carrier_n)
                seen <= 1'b1;
        end
    end
endmodule
