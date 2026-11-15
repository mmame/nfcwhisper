// Type B reader edge detector (10 % ASK). The AC-coupled chain lets long low levels decay, so the reader frame is
// reported as edge events (time, direction); NRZ reconstruction happens downstream.
// d = x[n] - x[n-12]. Idle calibration over samples 24..255 gives the noise peak; first edge sets the working threshold.
// `unlock` (a type A pause was recognised by proto_detect): the threshold goes back to the noise based start value and the next edge may set it again. Without this a type A pause
// (a huge step) as the first edge would put the threshold far too high for the 10 % steps of a later type B frame. The pause is recognised after its falling edge; the rising edge of the
// same pause (and the edges of the next pauses) must not set the threshold again, so no edge may set it for 255 samples (`nolock`) after an unlock.
// An edge sets the working threshold only if it is at least four times the start threshold (`big`): the small steps of the 847.5 kHz subcarrier of a type A answer must not lower
// the threshold to a value at which the ringing after every real edge of a later type B frame is reported as edges.
module reader_b_edge #(
    parameter W = 10
) (
    input  wire         clk,
    input  wire         rst,
    input  wire [W-1:0] sample,
    input  wire         unlock,
    output reg          edge_valid,
    output reg          edge_dir,      // 1 = rising (carrier level goes up)
    output reg  [15:0]  edge_time,     // sample counter at the edge (extremum time - 6)
    output reg          calibrated
);
    localparam MARGIN = 8;
    reg [W-1:0] ram [0:15];                // delay line x[n-12] in a block RAM (read first), saves 120 flip-flops
    reg [3:0]   ptr;
    reg [W-1:0] dl_out;
    integer j;
    initial begin for (j = 0; j < 16; j = j + 1) ram[j] = 0; dl_out = 0; end
    reg [15:0]  n;
    reg [W:0]   noise, thr;
    reg [1:0]   st;                    // 0 idle, 1 measure, 2 dead
    reg [5:0]   cnt;
    reg [W:0]   best;
    reg         bdir;
    reg [15:0]  tbest;
    reg         first;
    reg  [7:0]  nolock;
    integer k;
    wire signed [W+1:0] d  = $signed({2'b00, sample}) - $signed({2'b00, dl_out});
    wire [W:0]          ad = d[W+1] ? -d[W:0] : d[W:0];
    wire                gt = ad > best;
    wire [W:0]          best_n  = gt ? ad : best;
    wire                bdir_n  = gt ? ~d[W+1] : bdir;
    wire [15:0]         tbest_n = gt ? n : tbest;
    wire [W:0]          noise_n = (n >= 24 && n <= 255 && ad > noise) ? ad : noise;
    wire [W:0]          nm      = noise_n + MARGIN;
    wire [W:0]          thr0    = {noise, 1'b0} + MARGIN;                    // start threshold after the calibration
    wire                big     = ({2'b00, best_n} >= {thr0, 2'b00});         // an edge may set the working threshold only if it is at least four times the start threshold
    always @(posedge clk) begin                // block RAM port: read the old value, write the new sample (no reset on the RAM or its output)
        dl_out <= ram[ptr];
        ram[ptr] <= sample;
    end
    always @(posedge clk) begin
        edge_valid <= 1'b0;
        if (rst) begin
            ptr <= 0;
            n <= 0; noise <= 0; thr <= {(W+1){1'b1}}; st <= 0; cnt <= 0; best <= 0; bdir <= 0; tbest <= 0;
            first <= 1; nolock <= 0; calibrated <= 0; edge_dir <= 0; edge_time <= 0;
        end else begin
            ptr <= (ptr == 4'd10) ? 4'd0 : ptr + 4'd1;
            n <= n + 16'd1;
            noise <= noise_n;
            if (!calibrated) begin
                if (n == 16'd255) begin calibrated <= 1'b1; thr <= {noise_n, 1'b0} + MARGIN; end
            end else begin
                case (st)
                    0: if (ad > thr) begin
                           st <= 1; cnt <= 6'd0; best <= ad; bdir <= ~d[W+1]; tbest <= n;
                       end
                    1: begin
                           best <= best_n; bdir <= bdir_n; tbest <= tbest_n; cnt <= cnt + 6'd1;
                           if (cnt == 6'd23) begin
                               edge_valid <= 1'b1; edge_dir <= bdir_n; edge_time <= tbest_n - 16'd6;
                               if (first && nolock == 8'd0 && big) begin
                                   first <= 1'b0;
                                   thr <= ((best_n >> 1) > nm) ? (best_n >> 1) : nm;
                               end
                               st <= 2;
                           end
                       end
                    default: begin
                           cnt <= cnt + 6'd1;
                           if (cnt == 6'd39) st <= 0;
                       end
                endcase
                if (nolock != 8'd0) nolock <= nolock - 8'd1;
                if (unlock) begin thr <= thr0; first <= 1'b1; nolock <= 8'd255; end
            end
        end
    end
endmodule
