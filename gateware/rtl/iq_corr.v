// I/Q correlator for the 847.5 kHz subcarrier. One window = 16 samples (one subcarrier period at 13.56 MHz).
// Own design (see docs/gateware-spec.md). Output amp = |I| + |Q| per window, 'valid' pulses for one clock.
module iq_corr #(
    parameter W = 10                // sample width
) (
    input  wire         clk,
    input  wire         rst,
    input  wire [W-1:0] sample,     // unsigned ADC code, one per clock
    output reg  [W+4:0] amp,        // |I|+|Q| of the last complete window
    output reg          valid,
    output reg signed [W+4:0] i_out, // signed I and Q of the last complete window (valid together with 'amp')
    output reg signed [W+4:0] q_out
);
    reg [3:0] cnt;
    reg signed [W+4:0] acc_i, acc_q;
    wire signed [W+1:0] s = {2'b00, sample};
    // reference squares over cnt = 0..15 : I = +1 for 0..7, -1 for 8..15 ; Q = I delayed by 4 samples
    wire i_pos = ~cnt[3];
    wire q_pos = (cnt[3] ^ cnt[2]);
    wire signed [W+4:0] ni = i_pos ? acc_i + s : acc_i - s;
    wire signed [W+4:0] nq = q_pos ? acc_q + s : acc_q - s;
    wire [W+4:0] ai = ni[W+4] ? -ni : ni;
    wire [W+4:0] aq = nq[W+4] ? -nq : nq;

    always @(posedge clk) begin
        valid <= 1'b0;
        if (rst) begin
            cnt <= 4'd0; acc_i <= 0; acc_q <= 0; amp <= 0; i_out <= 0; q_out <= 0;
        end else begin
            if (cnt == 4'd15) begin
                amp   <= ai + aq;
                i_out <= ni; q_out <= nq;
                valid <= 1'b1;
                acc_i <= 0; acc_q <= 0;
            end else begin
                acc_i <= ni; acc_q <= nq;
            end
            cnt <= cnt + 4'd1;
        end
    end
endmodule
