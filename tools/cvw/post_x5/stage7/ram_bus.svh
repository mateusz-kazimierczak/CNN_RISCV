// Passive observation at the uncore RAM AHB slave. Samples the address and
// previous data phases independently on the same rising HCLK edge.
integer s7_trace = 0;
string s7_trace_path;
initial begin
  if ($value$plusargs("STAGE7_TRACE=%s", s7_trace_path)) begin
    s7_trace = $fopen(s7_trace_path, "w");
    if (s7_trace == 0) $fatal(1, "Stage 7 trace could not be opened");
    $fdisplay(s7_trace, "accept,complete,address,write,htrans,hburst,hsize,strobe,value");
  end
end
longint unsigned s7_edge = 0, s7_start = 0, s7_wait = 0, s7_wbytes = 0;
logic s7_active = 0, s7_pending = 0, s7_write = 0;
logic [P.PA_BITS-1:0] s7_addr;
logic [1:0] s7_trans;
logic [2:0] s7_burst, s7_size;
wire s7_ram_accept = dut.uncoregen.uncore.ram.ram.initTrans;

always @(posedge HCLK) begin
  if (!HRESETn) begin
    s7_pending = 0;
    s7_active = 0;
    s7_wait = 0;
    s7_wbytes = 0;
  end else begin
    if (project_commit && PCM == project_entry) s7_active = 1;
    if (project_commit && PCM == project_return && s7_active) begin
      s7_active = 0;
      $display("STAGE7 RAM wait_edges=%0d committed_write_strobe_bytes=%0d", s7_wait, s7_wbytes);
    end
    if (s7_pending && !HREADY && s7_active) s7_wait++;
    if (HREADY) begin
      if (s7_pending && s7_write && s7_active) s7_wbytes += 64'($countones(HWSTRB));
      if (s7_trace != 0 && s7_pending)
        $fdisplay(s7_trace, "%0d,%0d,%x,%0d,%0d,%0d,%0d,%x,%x",
                  s7_start, s7_edge, s7_addr, s7_write, s7_trans, s7_burst,
                  s7_size, HWSTRB, s7_write ? HWDATA : dut.uncoregen.uncore.HREADRam);
      s7_pending = s7_ram_accept;
      s7_write = HWRITE;
      if (s7_trace != 0 && s7_ram_accept) begin
        s7_start = s7_edge;
        s7_addr = HADDR;
        s7_trans = HTRANS;
        s7_burst = HBURST;
        s7_size = HSIZE;
      end
    end
  end
  if (s7_trace != 0) s7_edge++;
end
