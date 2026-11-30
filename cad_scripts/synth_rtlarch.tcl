#
# Synthesis Synopsys RTL Architect Flow
#
source .synopsys_rtl_arch.setup

# Start run clock
set t1 [clock seconds]

# Ignore unnecessary warnings:
# intraassignment delays for nonblocking assignments are ignored
suppress_message {VER-130}
# statements in initial blocks are ignored
suppress_message {VER-281}
suppress_message {VER-173}
# Unsupported system task '$warn'
suppress_message {VER-274}
# Disable Warning:  Little argument or return value checking implemented for system task or function '$readmemh'. (VER-209)
suppress_message {VER-209}

# Enable multicore
set_host_options -max_cores $::env(MAXCORES)

# get outputDir and configDir from environment (Makefile)
set outputDir $::env(OUTPUTDIR)
set cfg $::env(CONFIGDIR)
set hdl_src "../src"
set saifpower $::env(SAIFPOWER)
set drive $::env(DRIVE)
set rtlarch_mode $::env(RTLARCH_MODE)

# Stage the CVW configuration and RTL
eval file copy -force [glob ${cfg}/*.vh] {$outputDir/hdl/}
eval file copy -force [glob ${hdl_src}/cvw.sv] {$outputDir/hdl/}
eval file copy -force [glob ${hdl_src}/*/*.sv] {$outputDir/hdl/}
eval file copy -force [glob ${hdl_src}/*/*/*.sv] {$outputDir/hdl/}

# Check if a wrapper is needed and create it (to pass parameters when cvw_t parameters are used)
set wrapper 0
if {[catch {eval exec grep "cvw_t" $outputDir/hdl/$::env(DESIGN).sv}] == 0} {
    echo "Creating wrapper"
    set wrapper 1
    # make the wrapper
    exec python3 $::env(WALLY)/synthDC/scripts/wrapperGen.py $::env(DESIGN) $outputDir/hdl
}

# Enables name mapping
if {$saifpower == 1} {
    saif_map -start
}

# Verilog files
set my_verilog_files [glob $outputDir/hdl/cvw.sv $outputDir/hdl/*.sv]

# Set toplevel
if {$wrapper == 1} {
    set my_toplevel $::env(DESIGN)wrapper
} else {
    set my_toplevel $::env(DESIGN)
}
set my_design $::env(DESIGN)

# Create the unified design library with SAED32 technology and NDM references.
set design_lib $outputDir/$my_toplevel.ndm
create_lib -technology $TECH_FILE -ref_libs $REFERENCE_LIBRARY $design_lib

# Analyze, elaborate, and link the RTL
set analyze_defs [list -define SAED32_SRAM]
analyze -f sverilog {*}$analyze_defs $my_verilog_files
elaborate $my_toplevel
set_top_module $my_toplevel

# Power Dissipation Analysis
######### OPTIONAL !!!!!!!!!!!!!!!!
if { $saifpower == 1 } {
    read_saif -input power.saif -instance_name testbench/dut/core -auto_map_names -verbose
}

# Keep scan flops out of this non-DFT PPA flow. Their incomplete nextstate
# metadata creates SQM-1046/SQM-1047 warnings and can swap synchronous inputs.
set_dont_use [get_lib_cells */SDFF*_RVT]

# Match the PVT of the selected standard-cell and SRAM timing views.
set default_corner [get_corners default]
set_process_number $PROCESS_NUMBER -corners $default_corner
set_voltage $VOLTAGE -corners $default_corner
set_temperature $TEMPERATURE -corners $default_corner

# Set reset false path
if {$drive != "INV"} {
    set_false_path -from [get_ports reset]
}
# for PPA multiplexer synthesis
if {(($::env(DESIGN) == "ppa_mux2d_1") || ($::env(DESIGN) == "ppa_mux4d_1") || ($::env(DESIGN) == "ppa_mux8d_1"))} {
    set_false_path -from {s}
}

# Set Frequency in [MHz] or period in [ns]
set my_clock_pin clk
set my_uncertainty 0.0
set my_clk_freq_MHz $::env(FREQ)
set my_period [expr 1000.0 / $my_clk_freq_MHz]

# Create clock object
set clock_port [get_ports -quiet $my_clock_pin]
if {[sizeof_collection $clock_port] > 0} {
    set my_clk $my_clock_pin
    create_clock -period $my_period $clock_port
} else {
    set my_clk vclk
    create_clock -period $my_period -name $my_clk
}
set_clock_uncertainty $my_uncertainty [get_clocks $my_clk]

# Set input pins except clock
set all_in_ex_clk [remove_from_collection [all_inputs] $clock_port]

# Setting constraints on input and output ports
if {$drive == "INV"} {
    set_driving_cell -lib_cell INVX1_RVT -pin Y $all_in_ex_clk
    set_load [load_of saed32rvt_tt1p05v25c/INVX4_RVT/A] [all_outputs]
} else {
    set_driving_cell -lib_cell DFFX1_RVT -pin Q $all_in_ex_clk
    set_load [load_of saed32rvt_tt1p05v25c/DFFX1_RVT/D] [all_outputs]
}
# Set input/output delay
set_input_delay 0.0 -max -clock $my_clk $all_in_ex_clk
set_output_delay 0.0 -max -clock $my_clk [all_outputs]
set_max_fanout 6 $all_in_ex_clk

# reads in tluplus file
read_parasitic_tech -tlup $MAX_TLU_FILE -layermap $MAP_FILE \
    -name saed32_max
read_parasitic_tech -tlup $MIN_TLU_FILE -layermap $MAP_FILE \
    -name saed32_min
set_parasitic_parameters -late_spec saed32_max -early_spec saed32_min

# Quick mode is for broad architecture sweeps.
# Full mode retains physical estimation; power is controlled by RTLARCH_POWER.
if {$rtlarch_mode == "quick"} {
    rtl_opt -initial_map_only
} elseif {$rtlarch_mode == "full"} {
    rtl_opt
    update_timing -full
    if {$RTLARCH_POWER == 1} {
        compute_metrics -power
    }
}

# PPA reports
redirect $outputDir/reports/qor.rep {report_qor}
if {$rtlarch_mode == "quick"} {
    redirect $outputDir/reports/area.rep {report_area}
} else {
    redirect $outputDir/reports/constraint_all_violators.rpt {
        report_constraint -all_violators
    }
    redirect $outputDir/reports/timing.rep {
        report_timing -capacitance -transition_time -nets -nworst 1
    }
    redirect $outputDir/reports/mindelay.rep {
        report_timing -capacitance -transition_time -nets \
            -delay_type min -nworst 1
    }
    redirect $outputDir/reports/area.rep {
        report_area -hierarchy -nosplit -physical -designware
    }
    if {$RTLARCH_POWER == 1} {
        redirect $outputDir/reports/power.rep {
            report_power -hierarchy -levels 1
        }
    }
    redirect $outputDir/reports/constraint.rep {report_constraint}
}

# end run clock and echo run time in minutes
set t2 [clock seconds]
set t [expr $t2 - $t1]
echo [format "RTL Architect runtime: %.2f minutes" [expr {$t/60}]]

quit
