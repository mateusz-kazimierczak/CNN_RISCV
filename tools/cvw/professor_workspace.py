"""Stage course-provided native DC/RTL Architect flows beside frozen project RTL."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"professor script changed; inspect adaptation of {old!r}")
    return text.replace(old, new, 1)


def install_professor_flow(output, configuration, period):
    """Copies only project code; technology DB/LEF/NDM files stay on the server."""
    work = output / "synthDC"
    scripts = work / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    original = ROOT / "cad_scripts"
    names = (".synopsys_dc.setup", ".synopsys_rtl_arch.setup", "synth.tcl", "synth_rtlarch.tcl",
             "build_saed32_stdcell_ndm.tcl", "build_saed32_sram_ndm.tcl")
    provenance = {}
    for name in names:
        raw = (original / name).read_bytes()
        text = raw.decode()
        if name == ".synopsys_dc.setup":
            text = replace_once(text, "set cache_write  ~", "set cache_write $::env(OUTPUTDIR)/cache")
            text = replace_once(text, 'set link_library "$target_library $synthetic_library"',
                                'set link_library "* $target_library $synthetic_library"')
        if name == ".synopsys_rtl_arch.setup":
            text = replace_once(text, '    set REFERENCE_LIBRARY [list $STDCELL_NDM]',
                                '    if {[info exists ::env(CAD_STDCELL_NDM)]} { set STDCELL_NDM $::env(CAD_STDCELL_NDM) }\n    set REFERENCE_LIBRARY [list $STDCELL_NDM]')
        if name in ("synth.tcl", "synth_rtlarch.tcl"):
            text = replace_once(text, 'set my_uncertainty 0.0', 'set my_uncertainty $::env(CAD_UNCERTAINTY_NS)')
            text = text.replace('set_input_delay 0.0 -max', 'set_input_delay $::env(CAD_IO_DELAY_NS) -max')
            text = text.replace('set_output_delay 0.0 -max', 'set_output_delay $::env(CAD_IO_DELAY_NS) -max')
            # Preserve package-first source order without reading cvw.sv twice.
            text = replace_once(text, 'set my_verilog_files [glob $outputDir/hdl/cvw.sv $outputDir/hdl/*.sv]',
                                'set my_verilog_files [concat [list $outputDir/hdl/cvw.sv] [lsearch -all -inline -not -exact [lsort [glob $outputDir/hdl/*.sv]] $outputDir/hdl/cvw.sv]]')
            text = replace_once(text, '\nquit', '\n# Return to the checked project entry point.')
        target = work / name if name.startswith('.') else scripts / name
        target.write_text(text)
        provenance[name] = {"provided_sha256": hashlib.sha256(raw).hexdigest(),
                            "adapted_sha256": hashlib.sha256(text.encode()).hexdigest()}
    wrapper = (ROOT / ".deps/cvw/synthDC/scripts/wrapperGen.py").read_text()
    wrapper = replace_once(wrapper, 'open(fin_path)', 'open(fin_path, encoding="utf-8")')
    wrapper = replace_once(wrapper, 'open(wrapperPath, "w")', 'open(wrapperPath, "w", encoding="utf-8")')
    (scripts / "wrapperGen.py").write_text(wrapper)
    (scripts / "project_entry.tcl").write_text('''# Native professor-flow qualification; not the automated DC collector.
if {[catch {
    source scripts/$::env(CAD_FLOW_SCRIPT)
    foreach name {area.rep qor.rep timing.rep} {
        if {![file exists $outputDir/reports/$name] || [file size $outputDir/reports/$name] == 0} {
            error "missing $name; use RTLARCH_MODE=full for final evidence"
        }
    }
} message]} {
    puts "COURSE_FLOW_FATAL: $message"
    exit 2
}
puts "COURSE_FLOW_COMPLETE"
quit
''')
    (work / "environment.csh").write_text('''# From the workspace root: setenv WALLY "$cwd"; source synthDC/environment.csh
setenv SAED32 /usr/cadtool/ee6455/SAED32_EDK
source /usr/cadtool/user_setup/08-synthesis.csh 2025.06
source /usr/cadtool/user_setup/08-rtl_arch.csh 2022.12-sp6
setenv SYNOPSYS_LC_ROOT /usr/cadtool/cad/synopsys/lc/2018.06
set path = ($SYNOPSYS_LC_ROOT/bin $WALLY/bin $path)
rehash
''')
    (work / "Makefile").write_text('''# Project adapter for the professor's supplied native flows.
export DESIGN := wallypipelinedcore
export CONFIG := ''' + configuration + '''
export FREQ ?= ''' + str(1000.0 / period) + '''
export TECH ?= saed32
export MAXCORES ?= 1
export MAXOPT ?= 0
export DRIVE := FLOP
export USESRAM := 0
export WIDTH := 32
export SAIFPOWER := 0
export RTLARCH_MODE := full
export CAD_UNCERTAINTY_NS := 0.1
export CAD_IO_DELAY_NS := 1.0
RUN_STAMP := $(shell date -u +%Y%m%dT%H%M%SZ)
export OUTPUTDIR ?= runs/$(CONFIG)_$(RUN_STAMP)
export CONFIGDIR := $(OUTPUTDIR)/config
DC_TOPOGRAPHICAL = $(if $(filter saed32psyn,$(TECH)),-topographical_mode,)
.PHONY: prepare dc rtlarch stdcellndm sramndm
prepare:
\t@test -n "$(WALLY)"
\t@test ! -e "$(OUTPUTDIR)" || { echo 'Select a fresh OUTPUTDIR'; exit 1; }
\tmkdir -p $(OUTPUTDIR)/hdl $(CONFIGDIR) $(OUTPUTDIR)/reports $(OUTPUTDIR)/mapped $(OUTPUTDIR)/unmapped $(OUTPUTDIR)/cache $(OUTPUTDIR)/tmp
\tcp $(WALLY)/config/shared/*.vh $(CONFIGDIR)/
\tcp $(WALLY)/config/$(CONFIG)/config.vh $(CONFIGDIR)/
dc: export CAD_FLOW_SCRIPT := synth.tcl
dc: prepare
\tTMPDIR=$(abspath $(OUTPUTDIR))/tmp dc_shell -no_home_init $(DC_TOPOGRAPHICAL) -f scripts/project_entry.tcl >$(OUTPUTDIR)/dc.log 2>&1
\t@grep COURSE_FLOW_COMPLETE $(OUTPUTDIR)/dc.log
rtlarch: export CAD_FLOW_SCRIPT := synth_rtlarch.tcl
rtlarch: prepare
\tTMPDIR=$(abspath $(OUTPUTDIR))/tmp rtl_shell -64bit -f scripts/project_entry.tcl >$(OUTPUTDIR)/rtlarch.log 2>&1
\t@grep COURSE_FLOW_COMPLETE $(OUTPUTDIR)/rtlarch.log
stdcellndm:
\tmkdir -p lib/ndm
\ticc2_lm_shell -f scripts/build_saed32_stdcell_ndm.tcl >lib/ndm/stdcell-build.log 2>&1
\t@test -d lib/ndm/saed32rvt.ndm
\t@grep 'Created standard-cell NDM' lib/ndm/stdcell-build.log
sramndm:
\tmkdir -p lib/ndm
\ticc2_lm_shell -f scripts/build_saed32_sram_ndm.tcl >lib/ndm/sram-build.log 2>&1
\t@test -d lib/ndm/saed32sram_base_frame_timing.ndm
\t@grep 'Created SRAM NDM' lib/ndm/sram-build.log
''')
    (work / "professor-provenance.json").write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n")
