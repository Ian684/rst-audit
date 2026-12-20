// Clean synchronous reset reference module
module clean_sync (
    input  wire       clk,
    input  wire       rst,
    input  wire       din_valid,
    input  wire [7:0] din,
    output reg        dout_valid,
    output reg  [7:0] dout
);
    reg [7:0] stage_data;
    reg       stage_valid;

    always @(posedge clk) begin
        if (rst) begin
            stage_valid <= 1'b0;
            stage_data  <= 8'd0;
            dout_valid  <= 1'b0;
            dout        <= 8'd0;
        end else begin
            stage_valid <= din_valid;
            stage_data  <= din;
            dout_valid  <= stage_valid;
            dout        <= stage_data;
        end
    end
endmodule
