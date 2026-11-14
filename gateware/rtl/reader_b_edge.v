// Type B reader edge detector (10 % ASK). The AC-coupled chain lets long low levels decay, so the reader frame is
// reported as edge events (time, direction); NRZ reconstruction happens downstream.
// d = x[n] - x[n-12]. Idle calibration over samples 24..255 gives the noise peak; first edge sets the working threshold.
module reader_b_edge #(
    parameter W = 10
) (
    input  wire         clk,
    input  wire         rst,
    input  wire [W-1:0] sample,
    output reg          edge_valid,
    output reg          edge_dir,      // 1 = rising (carrier level goes up)
    output reg  [15:0]  edge_time,     // sample counter at the edge (extremum time - 6)
    output reg          calibrated
);
    localparam MARGIN = 8;
    reg [W-1:0] dl [0:11];
    reg [15:0]  n;
    reg [W:0]   noise, thr;
    reg [1:0]   st;                    // 0 idle, 1 measure, 2 dead
    reg [5:0]   cnt;
    reg [W:0]   best;
    reg         bdir;
    reg [15:0]  tbest;
    reg         first;
    integer k;
    wire signed [W+1:0] d  = $signed({2'b00, sample}) - $signed({2'b00, dl[11]});
    wire [W:0]          ad = d[W+1] ? -d[W:0] : d[W:0];
    wire                gt = ad > best;
    wire [W:0]          best_n  = gt ? ad : best;
    wire                bdir_n  = gt ? ~d[W+1] : bdir;
    wire [15:0]         tbest_n = gt ? n : tbest;
    wire [W:0]          noise_n = (n >= 24 && n <= 255 && ad > noise) ? ad : noise;
    wire [W:0]          nm      = noise_n + MARGIN;
    always @(posedge clk) begin
        edge_valid <= 1'b0;
        if (rst) begin
            for (k = 0; k < 12; k = k + 1) dl[k] <= 0;
            n <= 0; noise <= 0; thr <= {(W+1){1'b1}}; st <= 0; cnt <= 0; best <= 0; bdir <= 0; tbest <= 0;
            first <= 1; calibrated <= 0; edge_dir <= 0; edge_time <= 0;
        end else begin
            dl[0] <= sample;
            for (k = 1; k < 12; k = k + 1) dl[k] <= dl[k-1];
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
                               if (first) begin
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
            end
        end
    end
endmodule
