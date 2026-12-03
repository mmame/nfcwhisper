// SPI slave, mode 0, 16-bit words, MSB first. All logic runs in the 13.56 MHz clock domain (SCK/CS/MOSI are
// synchronised), so SCK must stay below about clk/6 (2.2 MHz). Own design.
// First word after CS falls = command: 00xx xxxx xxxx xxxx  FIFO read: every following word returns one FIFO word (0 if empty)
//                                      01aa aaaa ---- ----  register read: the next word returns {8'h00, reg[a]}
//                                      10aa aaaa dddddddd   register write (the next word is a new command: writes can follow each other inside one chip select)
module spi_slave (
    input  wire        clk,
    input  wire        rst,
    input  wire        cs_n_i,
    input  wire        sck_i,
    input  wire        mosi_i,
    output reg         miso,
    output reg         fifo_rd,
    input  wire [15:0] fifo_dout,
    input  wire        fifo_empty,
    output reg         reg_wr,
    output reg  [5:0]  reg_waddr,
    output reg  [7:0]  reg_wdata,
    output wire [5:0]  reg_raddr,
    input  wire [7:0]  reg_rdata
);
    reg [1:0] cs_s, sck_s, mosi_s;
    reg       sck_p;
    always @(posedge clk) begin
        cs_s <= {cs_s[0], cs_n_i}; sck_s <= {sck_s[0], sck_i}; mosi_s <= {mosi_s[0], mosi_i}; sck_p <= sck_s[1];
    end
    wire cs   = cs_s[1];
    wire sck  = sck_s[1];
    wire rise = sck & ~sck_p;
    wire fall = ~sck & sck_p;

    reg [15:0] rx, txsr;
    reg [3:0]  bc;
    reg [1:0]  phase;                  // 0 command, 1 FIFO stream, 2 done
    reg        pend_pop;               // the word loaded into txsr comes from the FIFO head: pop it only when the master starts clocking it out (first rising edge of the next word).
                                       // Popping at load time lost one word per burst: after the last word the slave fetched the next one, chip select rose and that word was gone.
    wire [15:0] rxw = {rx[14:0], mosi_s[1]};
    assign reg_raddr = rxw[13:8];

    always @(posedge clk) begin
        fifo_rd <= 1'b0; reg_wr <= 1'b0;
        if (rst || cs) begin
            bc <= 0; phase <= 0; txsr <= 0; miso <= 1'b0; pend_pop <= 1'b0;
        end else begin
            if (rise) begin
                rx <= rxw; bc <= bc + 4'd1;
                if (bc == 4'd0 && pend_pop) begin fifo_rd <= 1'b1; pend_pop <= 1'b0; end
                if (bc == 4'd15) begin
                    case (phase)
                        2'd0: case (rxw[15:14])
                            2'b00: begin phase <= 2'd1; txsr <= fifo_empty ? 16'h0000 : fifo_dout; pend_pop <= ~fifo_empty; end
                            2'b01: begin phase <= 2'd2; txsr <= {8'h00, reg_rdata}; end
                            2'b10: begin phase <= 2'd0; reg_wr <= 1'b1; reg_waddr <= rxw[13:8]; reg_wdata <= rxw[7:0]; txsr <= 16'h0000; end
                            default: begin phase <= 2'd2; txsr <= 16'h0000; end
                        endcase
                        2'd1: begin txsr <= fifo_empty ? 16'h0000 : fifo_dout; pend_pop <= ~fifo_empty; end
                        default: txsr <= 16'h0000;
                    endcase
                end
            end
            if (fall) begin miso <= txsr[15]; txsr <= {txsr[14:0], 1'b0}; end
        end
    end
endmodule
