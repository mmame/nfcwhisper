// Protocol detector (detection only): tells from the reader side of the field whether ISO 14443 type A or type B is on the air. Own design.
// It only observes what the existing detectors report and counts evidence, it does not change what the packer sends (the decision is made by the RP2040).
//   type A evidence: a short pause, i.e. `car` (reader_a_det, 1 = carrier) stays low for A_MIN .. A_MAX samples (about 0.6 .. 7 us; ISO 14443-2 type A pauses are 2 .. 3 us)
//   type B evidence: the start of frame / end of frame of the reader: a long low level of 10 .. 11 etu (1280 .. 1408 samples), seen
//                    either as `car` low for B_MIN .. B_MAX samples (strong field: the 10 % steps cross the pause threshold) or as two consecutive
//                    reader_b_edge events (falling, then rising) that are B_MIN .. B_MAX samples apart (normal case, no pause threshold needed)
// Counters saturate at 255 and are cleared by `rst` (re-arm). They are kept in Gray code so that the register file in the 81 MHz domain can read them
// through a plain 2 flip-flop synchroniser without ever seeing a torn value (only one bit changes per count).
// Model of the rules: model/proto_detect_model.py.
module proto_detect #(
    parameter A_MIN = 8,
    parameter A_MAX = 96,
    parameter B_MIN = 1100,
    parameter B_MAX = 1600
) (
    input  wire        clk,
    input  wire        rst,
    input  wire        cal,         // both reader detectors calibrated (the first 256 samples after reset are idle carrier)
    input  wire        car,         // reader_a_det: 1 = carrier present, 0 = pause
    input  wire        ev_v,        // reader_b_edge event
    input  wire        ev_d,        // 1 = rising
    input  wire [15:0] ev_t,        // sample counter at the edge
    output reg  [7:0]  a_gray,      // type A evidence count, Gray code
    output reg  [7:0]  b_gray,      // type B evidence count, Gray code
    output reg         seen_a,
    output reg         seen_b,
    output reg         last_b       // 1 = the latest evidence was type B, 0 = type A
);
    reg         car_q;
    reg  [10:0] lw;                 // number of consecutive samples with car low (saturates)
    reg  [7:0]  a_bin, b_bin;
    reg         fall_v;
    reg  [15:0] t_fall;
    wire [15:0] dt = ev_t - t_fall;
    wire        low_end  = cal & ~car_q & car;                                     // car rises: lw is the width of the low period that just ended
    wire        a_hit    = low_end & (lw >= A_MIN) & (lw <= A_MAX);
    wire        b_hit_c  = low_end & (lw >= B_MIN) & (lw <= B_MAX);
    wire        b_hit_e  = cal & ev_v & ev_d & fall_v & (dt >= B_MIN) & (dt <= B_MAX);
    wire        b_hit    = b_hit_c | b_hit_e;
    always @(posedge clk) begin
        if (rst) begin
            car_q <= 1'b1; lw <= 11'd0; a_bin <= 8'd0; b_bin <= 8'd0; a_gray <= 8'd0; b_gray <= 8'd0;
            seen_a <= 1'b0; seen_b <= 1'b0; last_b <= 1'b0; fall_v <= 1'b0; t_fall <= 16'd0;
        end else begin
            car_q <= car;
            if (car) lw <= 11'd0;
            else if (lw != 11'h7FF) lw <= lw + 11'd1;
            if (cal & ev_v) begin
                if (!ev_d) begin fall_v <= 1'b1; t_fall <= ev_t; end
                else fall_v <= 1'b0;
            end
            if (a_hit && a_bin != 8'hFF) a_bin <= a_bin + 8'd1;
            if (b_hit && b_bin != 8'hFF) b_bin <= b_bin + 8'd1;
            a_gray <= a_bin ^ {1'b0, a_bin[7:1]};
            b_gray <= b_bin ^ {1'b0, b_bin[7:1]};
            if (a_hit) seen_a <= 1'b1;
            if (b_hit) seen_b <= 1'b1;
            if (b_hit) last_b <= 1'b1; else if (a_hit) last_b <= 1'b0;
        end
    end
endmodule
