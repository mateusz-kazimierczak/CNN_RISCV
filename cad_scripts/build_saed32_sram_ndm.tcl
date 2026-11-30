# Build a SAED32 SRAM NDM reference library from the supplied LEF and DB.

set LIB_NAME saed32sram_base_frame_timing
# -- following is for EE Workstation --#
set TECH_FILE $::env(SAED32)/tech/milkyway/saed32nm_1p9m_mw.tf

# -- NTHUCAD server (ic53): uncomment this and comment EE setting --#
# set TECH_FILE $::env(SAED32)/tech/tf/saed32nm_1p9m.tf
# -----------------------------------#

set LEF_FILE $::env(SAED32)/lib/sram/lef/saed32sram.lef
set DB_FILE $::env(SAED32)/lib/sram/db_nldm/saed32sram_tt1p05v25c.db
set OUTPUT_DIR $::env(WALLY)/synthDC/lib/ndm
set OUTPUT_NDM $OUTPUT_DIR/$LIB_NAME.ndm

foreach input_file [list $TECH_FILE $LEF_FILE $DB_FILE] {
    if {![file exists $input_file]} {
        error "Required SRAM library input not found: $input_file"
    }
}

file mkdir $OUTPUT_DIR

create_workspace -flow normal -technology $TECH_FILE $LIB_NAME
read_lef $LEF_FILE
read_db $DB_FILE
check_workspace
commit_workspace -output $OUTPUT_NDM

echo "Created SRAM NDM: $OUTPUT_NDM"
exit

