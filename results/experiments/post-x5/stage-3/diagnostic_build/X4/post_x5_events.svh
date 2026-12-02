// Included by the Stage 1 simulation overlay only.
`define PROFILE_EVENTS(X) \
  X(cycles, 1'b1) \
  X(instructions, project_commit) \
  X(i_accesses, dut.core.ICacheAccess) \
  X(i_fills, dut.core.ICacheMiss) \
  X(d_read_accesses, dut.core.DCacheAccess && profile_d_rw[1]) \
  X(d_write_accesses, dut.core.DCacheAccess && profile_d_rw[0]) \
  X(d_read_fills, dut.core.DCacheMiss && profile_d_rw[1]) \
  X(d_write_fills, dut.core.DCacheMiss && profile_d_rw[0]) \
  X(d_unclassified_fills, dut.core.DCacheMiss && !(|profile_d_rw)) \
  X(i_line_bus_completions, profile_i_bus_ack) \
  X(d_line_bus_completions, profile_d_bus_ack) \
  X(d_writebacks, profile_d_writeback) \
  X(uncached_i_address_beats, profile_i_uncached) \
  X(uncached_d_address_beats, profile_d_uncached) \
  X(ahb_read_beats, profile_ahb_accept && !HWRITE) \
  X(ahb_write_beats, profile_ahb_accept && HWRITE) \
  X(ahb_read_transactions, profile_ahb_accept && !HWRITE && !HTRANS[0]) \
  X(ahb_write_transactions, profile_ahb_accept && HWRITE && !HTRANS[0]) \
  X(i_cache_busy, dut.core.ICacheStallF) \
  X(d_cache_busy, dut.core.DCacheStallM) \
  X(ifu_wait, profile_ifu_wait) \
  X(lsu_wait, profile_lsu_wait) \
  X(i_cache_wait, profile_ifu_wait && dut.core.ICacheStallF) \
  X(d_cache_wait, profile_lsu_wait && dut.core.DCacheStallM) \
  X(ifu_lsu_overlap, profile_ifu_wait && profile_lsu_wait) \
  X(load_use, profile_load_use) \
  X(store_load_interlock, profile_store_load) \
  X(div_busy, dut.core.DivBusyE) \
  X(branches, project_commit && dut.core.IClassM[0]) \
  X(branch_mispredicts, project_commit && dut.core.IClassM[0] && dut.core.BPWrongM) \
  X(control_mispredicts, project_commit && dut.core.BPWrongM) \
  X(redirects, dut.core.BPWrongE && !dut.core.StallE && !dut.core.FlushM) \
  X(stall_decode, dut.core.StallD) \
  X(stall_execute, dut.core.StallE) \
  X(stall_writeback, dut.core.StallW) \
  X(flush_any, dut.core.FlushD || dut.core.FlushE || dut.core.FlushM || dut.core.FlushW) \
  X(stall_flush_union, dut.core.StallD || dut.core.FlushD || dut.core.FlushE || dut.core.FlushM || dut.core.FlushW) \
  X(retire_busy, project_commit) \
  X(no_retire_lsu_only, !project_commit && profile_lsu_wait && !profile_ifu_wait) \
  X(no_retire_ifu_only, !project_commit && profile_ifu_wait && !profile_lsu_wait) \
  X(no_retire_ifu_lsu, !project_commit && profile_ifu_wait && profile_lsu_wait) \
  X(no_retire_other_global, !project_commit && dut.core.StallW && !profile_ifu_wait && !profile_lsu_wait) \
  X(no_retire_decode_wait, !project_commit && !dut.core.StallW && dut.core.StallD) \
  X(no_retire_flush, !project_commit && !dut.core.StallD && profile_flush) \
  X(no_retire_residual, !project_commit && !dut.core.StallD && !profile_flush) \
  X(xqmac8, project_commit && (InstrM & 32'hfe00707f) == 32'h0000000b) \
  X(xrequant, project_commit && (InstrM & 32'hfe00707f) == 32'h0000100b) \
  X(xlbpi, project_commit && (InstrM & 32'h0000707f) == 32'h0000002b) \
  X(xlhpi, project_commit && (InstrM & 32'h0000707f) == 32'h0000102b) \
  X(xlwpi, project_commit && (InstrM & 32'h0000707f) == 32'h0000202b) \
  X(xldpi, project_commit && (InstrM & 32'h0000707f) == 32'h0000302b) \
  X(xlbupi, project_commit && (InstrM & 32'h0000707f) == 32'h0000402b) \
  X(xlhupi, project_commit && (InstrM & 32'h0000707f) == 32'h0000502b) \
  X(xlwupi, project_commit && (InstrM & 32'h0000707f) == 32'h0000602b) \
  X(xsbpi, project_commit && (InstrM & 32'h0000707f) == 32'h0000007b) \
  X(xshpi, project_commit && (InstrM & 32'h0000707f) == 32'h0000107b) \
  X(xswpi, project_commit && (InstrM & 32'h0000707f) == 32'h0000207b) \
  X(xsdpi, project_commit && (InstrM & 32'h0000707f) == 32'h0000307b) \
  X(xdwmac8, project_commit && (InstrM & 32'hfe007fff) == 32'h0000200b)

wire [1:0] profile_d_rw = dut.core.lsu.bus.dcache.CacheRWM;
wire profile_i_bus_ack = dut.core.ifu.bus.icache.ICacheBusAck;
wire profile_d_bus_ack = dut.core.lsu.bus.dcache.DCacheBusAck;
// CacheBusAck is a data-phase signal. HWRITE is the *next* address phase.
wire profile_d_writeback = profile_d_bus_ack && !dut.core.lsu.bus.dcache.ahbcacheinterface.AHBBuscachefsm.CaptureEn;
wire profile_ahb_accept = HREADY && HTRANS[1];
wire profile_i_uncached = dut.core.IFUHREADY && dut.core.IFUHTRANS[1] &&
                         (|dut.core.ifu.bus.icache.BusRW);
wire profile_d_uncached = dut.core.LSUHREADY && dut.core.LSUHTRANS[1] &&
                         (|dut.core.lsu.bus.dcache.BusRW);
wire profile_lsu_wait = dut.core.LSUStallM && !dut.core.FlushW;
wire profile_ifu_wait = dut.core.IFUStallF && !dut.core.hzu.FlushDCause;
wire profile_decode_bubble = dut.core.StallD && !dut.core.StallE &&
                             dut.core.InstrValidD && dut.core.InstrValidE;
wire profile_load_use = profile_decode_bubble && dut.core.LoadStallD;
wire profile_store_load = profile_decode_bubble && dut.core.StoreStallD;
wire profile_flush = dut.core.FlushD || dut.core.FlushE || dut.core.FlushM || dut.core.FlushW;

`define PROFILE_DECLARE(name, expr) longint unsigned profile_total_``name = 0, profile_begin_``name = 0;
`PROFILE_EVENTS(`PROFILE_DECLARE)
`undef PROFILE_DECLARE
longint unsigned profile_read_bytes = 0, profile_write_bytes = 0;
longint unsigned profile_begin_read_bytes = 0, profile_begin_write_bytes = 0;
integer profile_fd = 0, profile_input_fd = 0, profile_unit_count = 0, profile_unit = 0;
localparam int PROFILE_MAX_UNITS = 256;
longint unsigned profile_unit_entry[PROFILE_MAX_UNITS], profile_unit_return[PROFILE_MAX_UNITS];
logic profile_active = 0, profile_in_unit = 0;
string profile_path, profile_unit_path;

initial begin
  if ($value$plusargs("PROJECT_PROFILE=%s", profile_path)) begin
    profile_fd = $fopen(profile_path, "w");
    if (profile_fd == 0) $fatal(1, "Cannot open Stage 1 event output");
    if ($value$plusargs("PROJECT_PROFILE_UNITS=%s", profile_unit_path)) begin
      profile_input_fd = $fopen(profile_unit_path, "r");
      if (profile_input_fd == 0) $fatal(1, "Cannot open Stage 1 operator map");
      if ($fscanf(profile_input_fd, "%d", profile_unit_count) != 1 ||
          profile_unit_count <= 0 || profile_unit_count > PROFILE_MAX_UNITS)
        $fatal(1, "Invalid Stage 1 operator count");
      for (int i = 0; i < profile_unit_count; i++)
        if ($fscanf(profile_input_fd, "%h %h", profile_unit_entry[i], profile_unit_return[i]) != 2)
          $fatal(1, "Invalid Stage 1 operator boundary");
      $fclose(profile_input_fd);
    end
    $fdisplay(profile_fd, "{\"units\":[");
  end
end

task automatic profile_snapshot;
`define PROFILE_SNAPSHOT(name, expr) profile_begin_``name = profile_total_``name;
  `PROFILE_EVENTS(`PROFILE_SNAPSHOT)
`undef PROFILE_SNAPSHOT
  profile_begin_read_bytes = profile_read_bytes;
  profile_begin_write_bytes = profile_write_bytes;
endtask

task automatic profile_write_row(input bit total);
  $fwrite(profile_fd, "{");
`define PROFILE_WRITE(name, expr) \
  $fwrite(profile_fd, "\"%s\":%0d,", `"name`", profile_total_``name - (total ? 64'd0 : profile_begin_``name));
  `PROFILE_EVENTS(`PROFILE_WRITE)
`undef PROFILE_WRITE
  $fwrite(profile_fd, "\"ahb_read_bytes\":%0d,\"ahb_write_bytes\":%0d}",
          profile_read_bytes - (total ? 64'd0 : profile_begin_read_bytes),
          profile_write_bytes - (total ? 64'd0 : profile_begin_write_bytes));
endtask

always @(posedge clk) begin
  // Derive edges from the same predicate/PCs as project_monitor.svh without
  // reading its procedural active flag from a concurrent posedge block.
  if (!reset && profile_fd != 0) begin
    if (project_commit && PCM == project_entry) profile_active = 1;
    if (project_commit && PCM == project_return) begin
      profile_active = 0;
      if (profile_in_unit || profile_unit != profile_unit_count)
        $fatal(1, "Incomplete Stage 1 operator sequence");
      $fwrite(profile_fd, "],\"total\":");
      profile_write_row(1);
      $fdisplay(profile_fd, ",\"geometry\":{\"i_ways\":%0d,\"i_sets\":%0d,\"i_line_bytes\":%0d,\"d_ways\":%0d,\"d_sets\":%0d,\"d_line_bytes\":%0d,\"ahb_bits\":%0d,\"ram_bytes\":%0d,\"ram_base\":%0d,\"ram_latency\":%0d,\"bpred\":%0d}}",
                dut.core.ifu.bus.icache.icache.NUMWAYS, dut.core.ifu.bus.icache.icache.NUMSETS,
                dut.core.ifu.bus.icache.icache.LINELEN/8,
                dut.core.lsu.bus.dcache.dcache.NUMWAYS, dut.core.lsu.bus.dcache.dcache.NUMSETS,
                dut.core.lsu.bus.dcache.dcache.LINELEN/8, P.AHBW,
                P.UNCORE_RAM_RANGE+1, P.UNCORE_RAM_BASE, P.RAM_LATENCY, P.BPRED_SUPPORTED);
      $fclose(profile_fd);
      profile_fd = 0;
    end
    if (profile_active) begin
      if (project_commit && profile_unit < profile_unit_count) begin
        if (profile_in_unit && PCM == profile_unit_return[profile_unit]) begin
          if (profile_unit != 0) $fwrite(profile_fd, ",\n");
          profile_write_row(0);
          profile_unit++;
          profile_in_unit = 0;
        end
        if (profile_unit < profile_unit_count && PCM == profile_unit_entry[profile_unit]) begin
          if (profile_in_unit) $fatal(1, "Nested Stage 1 top-level operator");
          profile_snapshot();
          profile_in_unit = 1;
        end
      end
`define PROFILE_INCREMENT(name, expr) profile_total_``name += 64'(expr);
      `PROFILE_EVENTS(`PROFILE_INCREMENT)
`undef PROFILE_INCREMENT
      if (profile_ahb_accept) begin
        if (HWRITE) profile_write_bytes += 64'd1 << HSIZE;
        else profile_read_bytes += 64'd1 << HSIZE;
      end
    end
  end
end
`undef PROFILE_EVENTS
