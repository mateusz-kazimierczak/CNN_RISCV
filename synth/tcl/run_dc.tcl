# Adapted from cad_scripts/.synopsys_dc.setup and synth.tcl for isolated jobs.
# Keep explicit inputs, job-local caches and strict machine-readable results.
proc fatal {message} { puts "SYNTH_FATAL: $message"; exit 2 }
proc save_checkpoint {stage} {
    global job_root top
    set base $job_root/checkpoints/$stage
    write_file -format ddc -hierarchy -output $base.ddc.tmp
    write_sdc $base.sdc.tmp
    file rename -force $base.ddc.tmp $base.ddc
    file rename -force $base.sdc.tmp $base.sdc
    if {[file size $base.ddc] <= 0} { error "empty checkpoint: $stage" }
    set hash [lindex [exec sha256sum $base.ddc] 0]
    set stream [open $job_root/reports/checkpoints.tsv a]
    puts $stream "$stage\tcheckpoints/$stage.ddc\t[file size $base.ddc]\t$hash"
    close $stream
    puts "SYNTH_CHECKPOINT: $stage $hash"
}
proc verify_timing_report {path} {
    set stream [open $path r]
    set report [read $stream]; close $stream
    foreach line [split $report "\n"] {
        # TIM-134 is DC's declared pre-layout fanout-cap model, not a missing
        # clock/IO constraint. Retain it in the report; all other warnings fail.
        if {[regexp {^[ \t]*Warning:} $line] && ![regexp {\(TIM-134\)[ \t]*$} $line]} {
            error "check_timing reported missing or inconsistent constraints: $line"
        }
        if {[regexp {^[ \t]*Error:} $line]} { error "check_timing failed: $line" }
    }
}
proc hardware_blackboxes {} {
    set boxes [get_cells -hierarchical -quiet -filter "is_black_box == true"]
    foreach_in_collection cell $boxes {
        # DC represents constant nets with intrinsic pseudo-cells. These are
        # neither unresolved RTL modules nor excluded technology macros.
        if {[lsearch -exact {**logic_0** **logic_1** **logic_x** **logic_z**} [get_attribute $cell ref_name]] >= 0} {
            set boxes [remove_from_collection $boxes $cell]
        }
    }
    return $boxes
}
proc verify_constraint_report {path} {
    set stream [open $path r]
    set report [read $stream]; close $stream
    if {![regexp {Report[ \t]*:[ \t]*constraint} $report]} {
        error "missing constraint report header"
    }
    if {[regexp {\(VIOLATED\)|(^|\n)[ \t]*Error:} $report]} {
        error "constraint violations remain; inspect reports/constraints.rpt"
    }
}
proc report_closure_constraints {} {
    # Power/area optimization goals are retained in constraints_all.rpt, but
    # DC's implicit zero-leakage goal is not an electrical or timing limit.
    report_constraint -all_violators -verbose -significant_digits 6 \
        -max_delay -min_delay -max_capacitance -min_capacitance \
        -max_transition -max_fanout -cell_degradation -min_pulse_width \
        -min_period -connection_class -multiport_net -max_net_length -max_toggle_rate
}
if {[catch {
    set job_root [pwd]
    file mkdir checkpoints/automatic
    source scripts/config.tcl
    if {$drc_only_resume && ($resume_checkpoint eq "" || $compile_mode ne "compile_ultra" || $maxopt)} {
        error "DRC-only repair requires a mapped checkpoint and compile_ultra/MAXOPT=0"
    }
    set_host_options -max_cores 1
    set_app_var alib_library_analysis_path $job_root/cache/alib
    set_svf $job_root/outputs/mapped.svf
    set_app_var search_path [concat $include_dirs [get_app_var search_path]]
    if {![file readable $library]} { error "library is not readable: $library" }
    read_db $library
    set_app_var target_library [list $library]
    set_app_var synthetic_library [list dw_foundation.sldb]
    set_app_var link_library [concat [list *] $target_library $synthetic_library]
    set target_name saed32rvt_tt1p05v25c
    if {[sizeof_collection [get_libs -quiet $target_name]] != 1} {
        error "expected professor SAED32 RVT TT 1.05V 25C library was not loaded"
    }
    redirect reports/library.rpt {
        list_libs
        # report_lib rejects synthetic standard.sldb; report the target only.
        report_lib $target_name
    }
    # This small flow uses ns throughout; refuse an incompatible library unit.
    set stream [open reports/library.rpt r]
    set units [read $stream]; close $stream
    if {![regexp -nocase {time[^\n]*[:=][ \t]*1(\.0+)?[ ]*ns} $units]} {
        error "library time unit is not verified as 1 ns; inspect library.rpt"
    }
    puts "SYNTH_LIBRARY_CELLS: [sizeof_collection [get_lib_cells $target_name/*]]"
    puts "SYNTH_DC_VERSION: [get_app_var sh_product_version]"
    define_design_lib WORK -path $job_root/work
    if {$resume_checkpoint ne ""} {
        read_ddc $resume_checkpoint
    } else {
        analyze -format sverilog -define $defines $sources
        if {[llength $parameters]} {
            elaborate $top -parameters [join $parameters ,]
        } else { elaborate $top }
    }
    current_design $top
    if {![link]} { error "link failed: unresolved reference" }
    redirect reports/check_design.rpt { set design_ok [check_design] }
    if {!$design_ok} { error "check_design failed (strict policy)" }
    # DRC repair inherits the DDC's actual constraints, including clock/IO
    # loads and exceptions. Never reset/rebuild them during a repair migration.
    if {!$drc_only_resume} {
        if {$resume_checkpoint ne ""} { reset_design }
        set clkport [get_ports $clock_port]
        if {[sizeof_collection $clkport] != 1} { error "clock port must select one port" }
        create_clock -name synth_clk -period $clock_period $clkport
        set_clock_uncertainty $clock_uncertainty [get_clocks synth_clk]
        set data_inputs [remove_from_collection [all_inputs] $clkport]
        if {[sizeof_collection $data_inputs]} {
            set_input_delay $input_delay -clock synth_clk $data_inputs
        }
        set_output_delay $output_delay -clock synth_clk [all_outputs]
        if {$reset_port ne "" && [sizeof_collection [get_ports $reset_port]] != 1} {
            error "reset port must select one port"
        }
        # Match the professor's DRIVE=FLOP convention and SAED32 cell loads.
        set_driving_cell -lib_cell DFFX1_RVT -pin Q $data_inputs
        set_load [load_of $target_name/DFFX1_RVT/D] [all_outputs]
        set_max_fanout 6 $data_inputs
        if {$reset_port ne "" && $reset_false_path} {
            set_false_path -from [get_ports $reset_port]
        }
        set_fix_multiple_port_nets -all -buffer_constants
        foreach constraint $constraints { source $constraint }
    }
    if {[sizeof_collection [all_clocks]] != 1} { error "this flow requires one clock" }
    if {[get_attribute [get_clocks synth_clk] period] != $clock_period} {
        error "constraint file changed the configured clock period"
    }
    redirect reports/check_timing.rpt { check_timing }
    verify_timing_report reports/check_timing.rpt
    save_checkpoint 00-constrained
    if {$maxopt} { ungroup -all -simple_names -flatten }
    # X-2025.06 prints INFO-100 (obsolete/ignored) for this documented switch,
    # but live A/B smoke runs produce PRE_DELAY only when it is enabled.
    # Require the actual file below rather than trusting the diagnostic.
    # Keep native snapshots outside outputs/ to avoid huge routine fetches.
    set_app_var compile_checkpoint_phases true
    set incremental [expr {$resume_checkpoint ne "" && [sizeof_collection [get_cells -hierarchical -quiet -filter "is_unmapped == true"]] == 0}]
    cd $job_root/checkpoints/automatic
    if {$drc_only_resume} {
        if {!$incremental} { error "DRC-only source contains unmapped cells" }
        puts "SYNTH_REPAIR: inherited mapped design and constraints; skipping full compile"
    } elseif {$compile_mode eq "compile_ultra"} {
        if {$incremental} {
            compile_ultra -incremental -no_seq_output_inversion -no_boundary_optimization
        } elseif {$maxopt} {
            compile_ultra -retime
            optimize_registers
        } else {
            compile_ultra -no_seq_output_inversion -no_boundary_optimization
        }
    } else {
        if {$incremental} { compile -incremental_mapping } else { compile }
    }
    cd $job_root
    save_checkpoint 10-mapped
    if {$resume_checkpoint eq "" && ![file exists $job_root/checkpoints/automatic/CHECKPOINT_PRE_DELAY.ddc]} {
        error "DC did not produce its expected pre-delay recovery checkpoint"
    }
    # A dedicated final pass gives electrical design rules priority without
    # relaxing library limits, clock period, uncertainty, IO or reset exceptions.
    redirect reports/constraints_before_cleanup.rpt { report_closure_constraints }
    set_cost_priority -design_rules
    cd $job_root/checkpoints/automatic
    if {$compile_mode eq "compile_ultra"} {
        compile_ultra -incremental -only_design_rule -no_seq_output_inversion -no_boundary_optimization
    } else {
        compile -incremental_mapping -only_design_rule
    }
    cd $job_root
    save_checkpoint 15-drc
    if {![link]} { error "post-compile link failed" }
    redirect reports/check_design.rpt { set design_ok [check_design] }
    if {!$design_ok} { error "post-compile check_design failed" }
    # Check after mapping: generic arithmetic is legitimately unresolved before it.
    set boxes [hardware_blackboxes]
    foreach_in_collection cell $boxes {
        set ref [get_attribute $cell ref_name]
        if {[lsearch -exact $allowed_blackboxes $ref] < 0} { error "unexpected blackbox: $ref" }
    }
    redirect reports/check_timing.rpt { check_timing }
    verify_timing_report reports/check_timing.rpt
    redirect reports/area.rpt { report_area }
    redirect reports/reference.rpt { report_reference -hierarchy }
    redirect reports/timing.rpt { report_timing -delay_type max -max_paths 10 -input_pins -nets }
    redirect reports/qor.rpt { report_qor }
    redirect reports/constraints_all.rpt { report_constraint -all_violators -verbose }
    redirect reports/constraints.rpt { report_closure_constraints }
    verify_constraint_report reports/constraints.rpt
    set paths [get_timing_paths -delay_type max -max_paths 1]
    if {[sizeof_collection $paths] != 1} { error "no constrained max-delay path" }
    set path [index_collection $paths 0]
    # DC 2025.06 has no design-level 'area' attribute. Use the authoritative report.
    set stream [open reports/area.rpt r]
    set area_report [read $stream]; close $stream
    if {![regexp -line {^Total cell area:[ \t]+([0-9.eE+\-]+)} $area_report -> area] || !($area > 0)} {
        error "report_area did not contain positive mapped cell area"
    }
    set leaves [get_cells -hierarchical -filter "is_hierarchical == false"]
    set unmapped [get_cells -hierarchical -quiet -filter "is_unmapped == true"]
    if {[sizeof_collection $unmapped]} { error "unmapped cells remain" }
    set stream [open reports/metrics.tsv w]
    puts $stream "area\t$area"
    puts $stream "cell_count\t[sizeof_collection $leaves]"
    puts $stream "arrival_ns\t[get_attribute $path arrival]"
    puts $stream "required_ns\t[get_attribute $path required]"
    puts $stream "slack_ns\t[get_attribute $path slack]"
    puts $stream "blackbox_count\t[sizeof_collection $boxes]"
    puts $stream "drc_checked\t1"
    puts $stream "constraint_violations\t0"
    close $stream
    set stream [open reports/cells.tsv w]
    foreach_in_collection cell $leaves { puts $stream [get_attribute $cell ref_name] }
    close $stream
    write -format verilog -hierarchy -output outputs/mapped.v
    write_sdc outputs/mapped.sdc
    save_checkpoint 20-final
    set stream [open outputs/flow_complete w]; puts $stream complete; close $stream
} message]} {
    if {[info exists job_root]} { cd $job_root }
    fatal $message
}
exit 0
