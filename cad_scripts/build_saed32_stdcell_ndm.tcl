set saed32 $::env(SAED32)

set tech_file "$saed32/tech/milkyway/saed32nm_1p9m_mw.tf"
set lef_file "$saed32/lib/stdcell_rvt/lef/saed32nm_rvt_1p9m.lef"
set db_file "$saed32/lib/stdcell_rvt/db_nldm/saed32rvt_tt1p05v25c.db"

# Create output directory
file mkdir lib/ndm

# Create library workspace
create_workspace saed32rvt -technology $tech_file -flow normal

# Import physical and timing libraries
read_lef $lef_file
read_db $db_file

# Check and generate NDM
check_workspace
commit_workspace -output lib/ndm/saed32rvt.ndm

echo "Created standard-cell NDM: lib/ndm/saed32rvt.ndm"
exit