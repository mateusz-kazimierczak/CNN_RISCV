// Stage 11 passive observer. All timestamps use rising core/AHB clock edges.
`define S11DC dut.core.lsu.bus.dcache.dcache
localparam integer S11SETS = P.DCACHE_WAYSIZEINBYTES * 8 / P.DCACHE_LINELENINBITS;
longint unsigned s11_time = 0, s11_ram_start = 0;
integer s11_fd = 0, s11_unit = 0, s11_count = 0, s11_limit = 8192;
integer s11_owner = -1;
logic s11_active = 0, s11_missed = 0;
logic [3:0] s11_fillway = 0;
logic s11_ram_write = 0;
logic [P.PA_BITS-1:0] s11_ram_address = 0;
logic [2:0] s11_ram_size = 0;
string s11_name;
initial begin
  if ($value$plusargs("PROJECT_PROFILE=%s", s11_name)) begin
    s11_fd = $fopen({s11_name, ".trace"}, "w");
    if (s11_fd == 0) $fatal(1, "Stage 11 trace open failed");
    $fdisplay(s11_fd, "G %0d 4 64 %0d", S11SETS, P.RAM_LATENCY);
  end
end
// Read the actual tag, valid, dirty and replacement arrays at entry.
// Constant way indices preserve synthesizer-independent hierarchical access.
`define S11WAY(w) $fwrite(s11_fd, " %0d %0d %0x", `S11DC.CacheWays[w].ValidBits[set], `S11DC.CacheWays[w].DirtyBits[set], `S11DC.CacheWays[w].CacheTagMem.ram.RAM[set]);
task automatic s11_snapshot;
  for (int set = 0; set < S11SETS; set++) begin
    $fwrite(s11_fd, "S %0d %0d %0d", s11_unit, set, `S11DC.vict.cacheLRU.LRUMemory[set]);
    `S11WAY(0)
    `S11WAY(1)
    `S11WAY(2)
    `S11WAY(3)
    $fwrite(s11_fd, "\n");
  end
endtask
`undef S11WAY
always @(posedge clk) begin
  if (!reset && s11_fd != 0) begin
    if (s11_active && project_commit && PCM == profile_unit_return[s11_unit]) begin
      $fdisplay(s11_fd, "E %0d %0d %0d", s11_unit, s11_time, s11_count);
      s11_active = 0;
      s11_unit++;
    end
    if (!s11_active && s11_unit < profile_unit_count && project_commit &&
        PCM == profile_unit_entry[s11_unit]) begin
      s11_active = 1;
      s11_count = 0;
      s11_limit = (s11_unit == 36 || s11_unit == 37 || s11_unit == 58) ? 20000000 : 8192;
      $fdisplay(s11_fd, "U %0d %0d %0d", s11_unit, s11_time, s11_limit);
      s11_snapshot();
    end
    if (s11_owner >= 0 && HREADY) begin
      $fdisplay(s11_fd, "B %0d %0d %0d %0x %0d %0d", s11_owner, s11_ram_start,
                s11_time, s11_ram_address, s11_ram_write, s11_ram_size);
      s11_owner = -1;
    end
    if (s11_active && s11_count < s11_limit && dut.uncoregen.uncore.ram.ram.initTrans) begin
      s11_owner = s11_unit; s11_ram_address = HADDR;
      s11_ram_write = HWRITE; s11_ram_size = HSIZE; s11_ram_start = s11_time;
    end
    if (dut.core.DCacheMiss) begin
      s11_missed = 1;
      s11_fillway = `S11DC.VictimWay;
    end
    if (dut.core.DCacheAccess) begin
      if (s11_active && s11_count < s11_limit) begin
        $fdisplay(s11_fd, "A %0d %0d %0x %0x %0x %0d %0d %0d %0x %0d",
                  s11_unit, s11_time, PCM, InstrM, `S11DC.PAdr, dut.core.lsu.LSUSizeM,
                  profile_d_rw[0], s11_missed, s11_missed ? s11_fillway : `S11DC.HitWay, project_commit);
      end
      if (s11_active) s11_count++;
      s11_missed = 0;
    end
  end
  s11_time++;
end
`undef S11DC
