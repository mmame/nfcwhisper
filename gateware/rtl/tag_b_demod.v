// Type B tag demodulator (BPSK on the 847.5 kHz subcarrier), driven by the per-window I/Q values of iq_corr and the tick of tag_a_det.
// Own design; integer model: model/tagb2.py (demod_hw). Per 16-sample window:
//   IDLE   -> first window with subcarrier (tick)            -> BURST
//   BURST  -> skip 2 windows, add I/Q of the next 6 windows to the reference vector, then shift both components right (one shift per clock)
//             until both fit 5 bit signed (-16..15); rr = |ref|^2, threshold T = (rr << s) >> 4 (s = number of shifts);
//             the next 3 windows are dropped while this runs (at most about 40 clocks)
//   SOF    -> d = I*Iref + Q*Qref per window; first window with d < -T = start of the SOF (ETU grid starts here)
//   DATA   -> the I/Q vectors of 8 windows (1 ETU) are summed; DIFFERENTIAL detection: bit = previous bit if the dot product of this ETU's vector with the
//             previous ETU's vector (reduced to 5 bit signed) is >= 0, else the inverted bit; the first ETU is compared with the burst reference
//             (logic 1). No absolute phase reference, so any slow rotation caused by a sample-clock offset cancels (model: 0 errors up to 5000 ppm).
//   end    -> two consecutive windows without subcarrier flush the partial byte and return to IDLE
// A burst has to last at least 12 windows (the standard asks for much more). One window is 16 clocks; the ETU-end calculation (about 25 clocks) runs in parallel to the
// accumulation of the next ETU. Arithmetic is kept simple for the AGM router: no variable shifts, no signed comparisons (see gateware/README.md).
module tag_b_demod (
    input  wire               clk,
    input  wire               rst,
    input  wire               win_valid,     // pulse: wi/wq of a finished window
    input  wire signed [14:0] wi,
    input  wire signed [14:0] wq,
    input  wire               tick_valid,    // one clock after win_valid (tag_a_det output)
    input  wire               tick,
    input  wire               hold,          // reader activity (decaying AC-coupling transients look like a subcarrier): ignore ticks
    output reg                sof_ev,        // pulse: SOF found, sof_win = window index of ETU 0 (modulo 512)
    output reg  [8:0]         sof_win,
    output reg                bit_ev,        // pulse: one ETU decided (about 25 clocks after the end of its last window)
    output reg                bit_val,
    output reg                end_ev,        // pulse: subcarrier gone, end_nb bits (right-aligned) of a partial byte in end_acc
    output reg  [3:0]         end_nb,
    output reg  [7:0]         end_acc
);
    localparam IDLE = 3'd0, BURST = 3'd1, SKIP = 3'd2, SOF = 3'd3, DATA = 3'd4;
    localparam P_WAIT = 3'd0, P_MULT = 3'd1, P_STEP = 3'd2, P_L1 = 3'd3, P_RMULT = 3'd4, P_L2 = 3'd5;
    localparam E_IDLE = 3'd0, E_LOAD = 3'd1, E_MULT = 3'd2, E_NORM = 3'd3, E_END = 3'd4;

    reg [2:0]  state, ph, eph;
    reg [8:0]  wcnt;
    reg signed [14:0] wi_q, wq_q;
    reg        tk_q;
    reg [3:0]  cnt;
    reg [1:0]  skipw;
    reg signed [17:0] ir, qr;
    reg [3:0]  s, s_cnt;
    reg signed [21:0] thr;
    reg [1:0]  low;
    reg [3:0]  wc, nb;
    reg [7:0]  acc;
    // differential detection
    reg signed [17:0] vi, vq;                 // running sum of the current ETU
    reg signed [17:0] ev_i, ev_q;             // finished ETU vector (being processed)
    reg        prev_bit, bit_c, end_pend;

    // multiplier, LSB first, one product of a with a 5 bit signed b in 5 clocks; two products are added: acc = a0*b0 + a1*b1, b0 = ir_s, b1 = qr_s
    //   mode 0: a0 = wi_q, a1 = wq_q (SOF search)   mode 1: a0 = ir_s, a1 = qr_s (reference energy, b = ir_s/qr_s)   mode 2: a0 = ev_i, a1 = ev_q (ETU end)
    reg signed [4:0]  ir_s, qr_s;
    reg signed [21:0] a_sh, m_acc;
    reg [2:0]  m_k;
    reg [1:0]  m_mode;
    reg        m_p, m_run, m_done;
    wire signed [4:0] m_b = m_p ? qr_s : ir_s;
    wire       sub = (m_k == 3'd4);                                  // the sign bit has a negative weight
    wire signed [21:0] addend = m_b[m_k] ? a_sh : 22'sd0;
    wire signed [22:0] sum_x = {m_acc, 1'b1} + {(addend ^ {22{sub}}), sub};   // m_acc +/- addend in one adder
    wire signed [21:0] a1_sel = (m_mode == 2'd0) ? {{7{wq_q[14]}}, wq_q} :
                                (m_mode == 2'd1) ? {{17{qr_s[4]}}, qr_s} : {{4{ev_q[17]}}, ev_q};

    wire signed [17:0] ir_n = ir + {{3{wi_q[14]}}, wi_q};
    wire signed [17:0] qr_n = qr + {{3{wq_q[14]}}, wq_q};
    wire big   = (ir[17:4] != {14{ir[17]}}) || (qr[17:4] != {14{qr[17]}});         // reference outside -16..15
    wire big_e = (ev_i[17:4] != {14{ev_i[17]}}) || (ev_q[17:4] != {14{ev_q[17]}}); // ETU vector outside -16..15

    wire signed [21:0] d    = m_acc;
    wire signed [21:0] dpt  = d + thr;                       // d < -thr  <=>  d + thr < 0
    wire [1:0] low_n = tk_q ? 2'd0 : ((low == 2'd3) ? 2'd3 : low + 2'd1);
    wire [3:0] wc_n  = wc + 4'd1;
    wire [3:0] cnt_n = cnt + 4'd1;
    wire signed [17:0] vi_n = vi + {{3{wi_q[14]}}, wi_q};
    wire signed [17:0] vq_n = vq + {{3{wq_q[14]}}, wq_q};

    always @(posedge clk) begin
        sof_ev <= 1'b0; bit_ev <= 1'b0; end_ev <= 1'b0; m_done <= 1'b0;
        if (m_run) begin
            m_acc <= sum_x[22:1];
            if (sub) begin
                if (!m_p) begin                                  // second product
                    m_p <= 1'b1; m_k <= 3'd0; a_sh <= a1_sel;
                end else begin m_run <= 1'b0; m_done <= 1'b1; end
            end else begin
                m_k <= m_k + 3'd1; a_sh <= a_sh <<< 1;
            end
        end
        if (rst) begin
            state <= IDLE; ph <= P_WAIT; eph <= E_IDLE; wcnt <= 0; cnt <= 0; skipw <= 0; ir <= 0; qr <= 0;
            s <= 0; s_cnt <= 0; ir_s <= 0; qr_s <= 0; thr <= 0; low <= 0; wc <= 0; nb <= 0; acc <= 0;
            vi <= 0; vq <= 0; ev_i <= 0; ev_q <= 0; prev_bit <= 1; bit_c <= 0; end_pend <= 0;
            m_run <= 0; m_acc <= 0; m_k <= 0; m_p <= 0; m_mode <= 0; a_sh <= 0; tk_q <= 0; wi_q <= 0; wq_q <= 0;
            sof_win <= 0; bit_val <= 0; end_nb <= 0; end_acc <= 0;
        end else begin
            if (win_valid) begin wi_q <= wi; wq_q <= wq; wcnt <= wcnt + 9'd1; end
            if (tick_valid && skipw != 2'd0) begin
                skipw <= skipw - 2'd1;                        // window dropped while the reference is being set up
                if (skipw == 2'd1) state <= SOF;
            end
            case (ph)
                P_WAIT: if (tick_valid && skipw == 2'd0) begin
                    tk_q <= tick & ~hold;
                    if (state == SOF) begin
                        a_sh <= {{7{wi_q[14]}}, wi_q}; m_acc <= 22'sd0; m_k <= 3'd0; m_p <= 1'b0; m_mode <= 2'd0; m_run <= 1'b1; ph <= P_MULT;
                    end else ph <= P_STEP;
                end
                P_MULT: if (m_done) ph <= P_STEP;
                P_STEP: begin
                    ph <= P_WAIT;
                    case (state)
                        IDLE: if (tk_q) begin state <= BURST; cnt <= 4'd1; ir <= 0; qr <= 0; end
                        BURST: if (!tk_q) state <= IDLE;
                               else begin
                                   cnt <= cnt_n;
                                   if (cnt_n > 4'd2 && cnt_n <= 4'd8) begin ir <= ir_n; qr <= qr_n; end
                                   if (cnt_n == 4'd8) begin state <= SKIP; skipw <= 2'd3; ph <= P_L1; s <= 4'd0; end
                               end
                        SOF, DATA: begin
                            low <= low_n;
                            if (low_n >= 2'd2) begin
                                if (state == DATA) begin
                                    if (eph == E_IDLE) begin end_ev <= 1'b1; end_nb <= nb; end_acc <= acc; nb <= 0; acc <= 0; end
                                    else end_pend <= 1'b1;                   // the last ETU is still being processed
                                end
                                state <= IDLE;
                            end else if (state == SOF) begin
                                if (dpt[21]) begin
                                    state <= DATA; sof_ev <= 1'b1; sof_win <= wcnt - 9'd1;
                                    vi <= {{3{wi_q[14]}}, wi_q}; vq <= {{3{wq_q[14]}}, wq_q}; wc <= 4'd1; nb <= 0; acc <= 0; prev_bit <= 1'b1;
                                end
                            end else begin
                                if (wc_n == 4'd8) begin                      // ETU complete: hand the vector to the ETU-end sequence
                                    ev_i <= vi_n; ev_q <= vq_n; vi <= 0; vq <= 0; wc <= 0; eph <= E_LOAD;
                                end else begin vi <= vi_n; vq <= vq_n; wc <= wc_n; end
                            end
                        end
                        default: ;
                    endcase
                end
                P_L1: begin                                   // shift the reference vector until it fits 5 bit signed
                    if (big) begin
                        ir <= ir >>> 1; qr <= qr >>> 1; s <= s + 4'd1;
                    end else begin
                        ir_s <= ir[4:0]; qr_s <= qr[4:0];
                        a_sh <= {{17{ir[4]}}, ir[4:0]};          // reference mode: acc = ir_s^2 + qr_s^2
                        m_acc <= 22'sd0; m_k <= 3'd0; m_p <= 1'b0; m_mode <= 2'd1; m_run <= 1'b1; ph <= P_RMULT; low <= 0;
                    end
                end
                P_RMULT: if (m_done) begin thr <= m_acc; s_cnt <= s; ph <= P_L2; end
                P_L2: begin                                   // thr = (rr << s) >> 4, one shift per clock
                    if (s_cnt != 4'd0) begin thr <= thr <<< 1; s_cnt <= s_cnt - 4'd1; end
                    else begin thr <= thr >>> 4; ph <= P_WAIT; end
                end
                default: ph <= P_WAIT;
            endcase

            // ETU-end sequence (differential decision), runs in parallel to the window handling
            case (eph)
                E_LOAD: begin
                    a_sh <= {{4{ev_i[17]}}, ev_i}; m_acc <= 22'sd0; m_k <= 3'd0; m_p <= 1'b0; m_mode <= 2'd2; m_run <= 1'b1; eph <= E_MULT;
                end
                E_MULT: if (m_done) begin
                    bit_c <= m_acc[21] ? ~prev_bit : prev_bit;                // dot product >= 0: same bit as before
                    eph <= E_NORM;
                end
                E_NORM: begin
                    if (big_e) begin
                        ev_i <= ev_i >>> 1; ev_q <= ev_q >>> 1;
                    end else begin
                        ir_s <= ev_i[4:0]; qr_s <= ev_q[4:0]; prev_bit <= bit_c;
                        bit_ev <= 1'b1; bit_val <= bit_c;
                        if (nb == 4'd7) begin nb <= 0; acc <= 0; end
                        else begin nb <= nb + 4'd1; acc <= {acc[6:0], bit_c}; end
                        eph <= end_pend ? E_END : E_IDLE;
                    end
                end
                E_END: begin
                    end_ev <= 1'b1; end_nb <= nb; end_acc <= acc; nb <= 0; acc <= 0; end_pend <= 1'b0; eph <= E_IDLE;
                end
                default: ;
            endcase
        end
    end
endmodule
