// Intentionally buggy module demonstrating RDC, mixed polarity, mixed style, and missing reset
module buggy_rdc_top (
    input  wire       clk,
    input  wire       rst_a,
    input  wire       rst_b_n,
    input  wire       in_valid,
    output reg        out_valid
);
    reg dom_a_reg;
    reg dom_b_reg;
    reg orphan_state;

    // Domain A: active-high synchronous reset
    always @(posedge clk) begin
        if (rst_a) begin
            dom_a_reg <= 1'b0;
        end else begin
            dom_a_reg <= in_valid;
        end
    end

    // Domain B: active-low async reset, fed by dom_a_reg -> RDC + mixed polarity!
    always @(posedge clk or negedge rst_b_n) begin
        if (!rst_b_n) begin
            dom_b_reg <= 1'b0;
            out_valid <= 1'b0;
        end else begin
            dom_b_reg <= dom_a_reg;
            out_valid <= dom_b_reg;
        end
    end

    // Unreset control register
    always @(posedge clk) begin
        orphan_state <= in_valid;
    end

    // Same rst_a used asynchronously -> mixed style!
    reg style_mix_reg;
    always @(posedge clk or posedge rst_a) begin
        if (rst_a) begin
            style_mix_reg <= 1'b0;
        end else begin
            style_mix_reg <= in_valid;
        end
    end
endmodule
