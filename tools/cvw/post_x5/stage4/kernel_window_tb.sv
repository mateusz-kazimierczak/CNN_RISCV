// SPDX-License-Identifier: Apache-2.0
// Real CV-Wally SoC, its caches, privilege/trap machinery and AHB RAM.
// Architectural test programs check their own results; the host observes exit.
`include "config.vh"
import cvw::*;
module kernel_window_tb;
  `include "parameter-defs.vh"
  logic clk = 0, reset_ext = 1, reset;
  logic ExternalStall;
  logic [P.AHBW-1:0] HRDATAEXT = '0;
  logic HREADYEXT = 1, HRESPEXT = 0, HSELEXT;
  logic HCLK, HRESETn, HWRITE, HMASTLOCK, HREADY;
  logic [P.PA_BITS-1:0] HADDR;
  logic [P.AHBW-1:0] HWDATA;
  logic [P.XLEN/8-1:0] HWSTRB;
  logic [2:0] HSIZE, HBURST;
  logic [3:0] HPROT;
  logic [1:0] HTRANS;
  logic [31:0] GPIOOUT, GPIOEN;
  logic UARTSout, SPIOut, SPICLK, SDCCmd, SDCCLK;
  logic [3:0] SPICS, SDCCS, PWMGPIO;
  string image;
  longint unsigned cycles = 0, retired = 0, tohost;
  longint unsigned entry[64], caller, start_cycle, start_retired, qmac, requant;
  int selected = -1;
  logic host_read_w = 0;
  wire commit = dut.core.InstrValidM && !dut.core.StallW && !dut.core.FlushW;
  wire [63:0] store_value = {{(64-P.XLEN){1'b0}}, dut.core.ieu.dp.WriteDataM};


  wire project_commit = commit;
  wire [P.XLEN-1:0] PCM = dut.core.PCM;
  wire [31:0] InstrM = dut.core.InstrM;
  longint unsigned project_entry, project_return;
  initial if (!$value$plusargs("MAIN_ENTRY=%h", project_entry) ||
              !$value$plusargs("MAIN_RETURN=%h", project_return)) $fatal(1, "missing main boundaries");
  `include "events.svh"
  longint unsigned postload, poststore, bank[9];
  function automatic integer project_bank_index(input logic [31:0] bits);
  project_bank_index = -1;
  if ((bits & 32'hfe007fff) == 32'h0000200b) project_bank_index = 0;
  for (int pair_index = 0; pair_index < 4; pair_index++) begin
    if ((bits & 32'hfff07fff) == (32'h0000300b | (32'(pair_index) << 25)))
      project_bank_index = pair_index + 1;
    if ((bits & 32'hfffff07f) == (32'h0000400b | (32'(pair_index) << 25)))
      project_bank_index = pair_index + 5;
  end
endfunction
  wallypipelinedsoc #(P) dut(
    .clk, .reset_ext, .reset, .ExternalStall,
    .HRDATAEXT, .HREADYEXT, .HRESPEXT, .HSELEXT,
    .HCLK, .HRESETn, .HADDR, .HWDATA, .HWSTRB, .HWRITE, .HSIZE,
    .HBURST, .HPROT, .HTRANS, .HMASTLOCK, .HREADY,
    .TIMECLK(clk), .GPIOIN(32'b0), .GPIOOUT, .GPIOEN,
    .UARTSin(1'b1), .UARTSout, .SPIIn(1'b0), .SPIOut, .SPICS, .SPICLK,
    .SDCIn(1'b0), .SDCCmd, .SDCCS, .SDCCLK, .PWMGPIO
  );
  always #5 clk = !clk;
  assign ExternalStall = 0;
  initial begin
    if (!$value$plusargs("IMAGE=%s", image) || !$value$plusargs("TOHOST=%h", tohost) ||
        !$value$plusargs("RETURN=%h", caller)) $fatal(1, "missing arguments");
    foreach (entry[i])
      if (!$value$plusargs($sformatf("ENTRY%0d=%%h",i), entry[i])) entry[i] = 0;
    $readmemh(image, dut.uncoregen.uncore.ram.ram.memory.ram.RAM);
    repeat (8) @(negedge clk);
    reset_ext = 0;
  end
  // Same explicit HTIF console acknowledgement as the baseline monitor. Only
  // mailbox loads are acknowledged; no register/operand/result is supplied by
  // the oracle. This also supports unmodified compiler kernel replay drivers.
  always @(posedge clk) begin
    if (reset) host_read_w <= 0;
    else if (!dut.core.StallW)
      host_read_w <= commit && dut.core.lsu.IEUAdrM == P.XLEN'(tohost) && dut.core.lsu.MemRWM[1];
    #1;
    if (host_read_w) force dut.core.ReadDataW = '0;
    else release dut.core.ReadDataW;
  end
  always @(posedge clk) if (!reset) begin
    cycles++;
    if (cycles >= 2000000000) $fatal(1, "cycle limit");
    if (dut.core.TrapM && !dut.core.StallW) $fatal(1, "unexpected trap");
    if (commit) begin
      if (selected >= 0 && dut.core.PCM == caller) begin
        $display("WINDOW slot=%0d cycles=%0d instructions=%0d qmac=%0d requant=%0d",
                 selected, cycles-start_cycle, retired-start_retired, qmac, requant);
        $write("CUSTOM slot=%0d postload=%0d poststore=%0d bank=", selected, postload, poststore);
        foreach (bank[i]) $write("%0d ", bank[i]);
        $display("");
        selected = -1;
      end
      foreach (entry[i]) if (entry[i] != 0 && dut.core.PCM == entry[i]) begin
        if (selected >= 0) $fatal(1, "nested kernel");
        selected = i;
        start_cycle = cycles;
        start_retired = retired;
        postload = 0; poststore = 0; foreach (bank[j]) bank[j] = 0;
        qmac = 0;
        requant = 0;
      end
      if (selected >= 0) begin
        if (InstrM[6:0] == 7'h2b) begin
          if (InstrM[14:12] > 6 || (InstrM[11:7] != 0 && InstrM[11:7] == InstrM[19:15])) $fatal(1, "illegal postload");
          postload++;
        end
        if (InstrM[6:0] == 7'h7b) begin
          if (InstrM[14:12] > 3) $fatal(1, "illegal poststore");
          poststore++;
        end
        if (project_bank_index(InstrM) >= 0) bank[project_bank_index(InstrM)]++;
        else if (InstrM[6:0] == 7'h0b &&
                 (InstrM & 32'hfe00707f) != 32'h0000000b &&
                 (InstrM & 32'hfe00707f) != 32'h0000100b) $fatal(1, "unknown custom encoding");
        case (dut.core.InstrM & 32'hfe00707f)
          32'h0000000b: qmac++;
          32'h0000100b: requant++;
          default: ;
        endcase
      end
      retired++;
      if (dut.core.lsu.MemRWM[0] && dut.core.lsu.IEUAdrM == tohost) begin
        if (store_value[63:48] == 16'h0101) $write("%c",store_value[7:0]);
        else if (store_value[0]) begin
          if (store_value != 1 || selected >= 0) $fatal(1, "bad exit");
          $display("RTL_EXIT_PASS");
          $finish;
        end
      end
    end
  end
endmodule
