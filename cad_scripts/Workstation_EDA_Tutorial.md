# Run CVW Simulation and Synthesis Flows on Workstations

This document explains how to run CVW on workstations using:

- Synopsys VCS
- Synopsys Design Compiler
- Synopsys RTL Architect
- Synopsys SAED32/28 nm libraries


## 1. Log in to the workstation and clone CVW repository

1. Connect to the EE Workstation or NTHUCAD server. Replace `<username>` with your course account.

    - EE Workstation
    
    ```
    $ ssh <username>@bigbird.ee.nthu.edu.tw -p 11922 
    ```

    ```
    ssh <username>@ws24
    ```
    
    Or choose another `ws*` workstations(CentOS7) depending on the current load.

    - NTHUCAD
    ```
    $ ssh <username>@nthucad.cs.edu.tw
    ```
    ```
    $ ssh <username>@ic53
    ```

    Or choose another `ic*` workstation depending on the current load.

2. Prepare the CVW working directory

    1. Go to the home directory and clone the CVW repository

        ```
        $ cd ~
        ```
        ```
        $ git clone --recurse-submodules https://github.com/openhwgroup/cvw.git
        ```

    2. Add the following settings to `~/.tcshrc`.

        ```
        setenv WALLY ~/cvw
        set path = ($WALLY/bin $path)
        ```

    3. Apply the settings.

        ```
        $ source ~/.tcshrc
        ```

## 2. Run Synopsys VCS

This section uses Docker to generate the required files. 
Because the workstation does not have the RISC-V GNU Toolchain, first cross-compile Hello Wally for RISC-V and generate the required simulation files in the CVW Docker container. 
Then, upload them to the workstation.

1. Use the RISC-V GNU Toolchain in Docker to compile the hello example.

    1. Start the CVW Docker container as described in the Docker installation tutorial.

    2. Go to the hello example directory, then compile the program and generate `hello.objdump`.

        ```
        $ cd $WALLY/examples/C/hello
        ```
        ```
        $ make
        ```

    3. Generate the memory file used by the CVW testbench.

        ```
        $ elf2hex hello hello.memfile
        ```

    4. Generate the function-address and function-label files.

        ```
        $ extractFunctionRadix.sh hello.objdump
        ```

    5. Confirm that all five required files exist. Upload these files to the same relative directory, `~/cvw/examples/C/hello/`, on the workstation.

        ```
        $ ls -l hello hello.memfile hello.objdump hello.objdump.addr hello.objdump.lab
        ```

2. Run the hello example with VCS on the workstation.

    1. On the workstation, confirm that the five uploaded files are present.

        ```
        $ ls -l $WALLY/examples/C/hello/hello*
        ```

    2. Create a VCS working directory.

        ```
        $ mkdir -p $WALLY/sim/vcs/wkdir/rv64gc_hello
        ```

    3. Compile and elaborate `rv64gc` CVW RTL configuration.

        ```
        $ python3 $WALLY/sim/vcs/run_vcs compile rv64gc hello --wkdir $WALLY/sim/vcs/wkdir/rv64gc_hello
        ```

    4. Run the uploaded hello program.

        ```
        $ python3 $WALLY/sim/vcs/run_vcs run rv64gc hello --wkdir $WALLY/sim/vcs/wkdir/rv64gc_hello --args "+ElfFile=$WALLY/examples/C/hello/hello +UART_LOG=1 +UART_LOG_FILE=$WALLY/examples/C/hello/uart.log"
        ```

        The simulator should print:

        > Hello Wally!  
        > 0 1 2 3 4 5 6 7 8 9

        Also, check the UART log and VCS logs if compilation or simulation fails.

        ```
        $ cat $WALLY/examples/C/hello/uart.log
        $ ls -lt $WALLY/sim/vcs/logs
        ```

## 3. Set up the cell libraries and synthesis tools on the workstation

Log in to the workstation and add the SAED32, RTL Architect, and Library Compiler settings to `~/.tcshrc`.

-   For EE Workstation, add the following
    
    ```
    setenv SAED32 /usr/cadtool/ee6455/SAED32_EDK
    source /usr/cadtool/user_setup/08-synthesis.csh
    source /usr/cadtool/user_setup/08-rtl_arch.csh
    setenv SYNOPSYS_LC_ROOT /usr/cadtool/cad/synopsys/lc/2018.06
    set path = ($SYNOPSYS_LC_ROOT/bin $path)
    ```

- For NTHUCAD, add the following
    
    ```
    setenv SAED32 /theda21_2/SAED32_EDK/SAED32_EDK_2025
    setenv SYS_RTL_ARCH /users/cad/synopsys/rtl_arch/2022.12-sp6
    set path = ($SYS_RTL_ARCH/bin $path)
    setenv SYNOPSYS_LC_ROOT /users/cad/synopsys/lc/2020.09
    set path = ($SYNOPSYS_LC_ROOT/bin $path)
    ```

    Apply the settings.

    ```
    $ source ~/.tcshrc
    ```

## 4. Run an example with Design Compiler

This section shows how to run synthesis with an RV64GC configuration.

1. Use the updated `.synopsys_dc.setup` in our provided scripts/ folder and replace the original `.synopsys_dc.setup` in `synthDC`. This setup file adds the SAED32 cell and technology libraries. Also, the `scripts/synth.tcl` replace `synth.tcl` in `synthDC/scripts`.
**NOTE** The EE Workstation and NTHUCAD use different versions of the SAED32 library, so select the library paths that match the workstation you are using. 
For NTHUCAD, please comment the EE settings and uncomment the corresponding NTHUCAD settings in `.synopsys_dc.setup`. Do not enable both blocks.

2. Open `synthDC/scripts/wrapperGen.py` and change lines 24 and 66 as follows:

    ```
    with open(fin_path, encoding="utf-8") as fin:
    ```

    ```
    with open(wrapperPath, "w", encoding="utf-8") as fout:
    ```

3. Replace the `rundc` target near line 86 of `synthDC/Makefile`.

    ```
    rundc:
    ifneq ($(filter $(TECH),tsmc28psyn saed32psyn),)
    		dc_shell-xg-t -64bit -topographical_mode -f scripts/$(NAME).tcl | tee $(OUTPUTDIR)/$(NAME).out
    else
    		dc_shell-xg-t -64bit -f scripts/$(NAME).tcl | tee $(OUTPUTDIR)/$(NAME).out
    endif
    ```
    
4. Add the SAED32 SRAM mappings required by the `syn_sram_rv64gc_noAtomic` example to the following wrapper files in `src/generic/mem`.

    **Note**: These SRAM mappings correspond to the memories used by the `syn_sram_rv64gc_noAtomic` configuration in this tutorial. 
    Other CVW configurations may use different memory widths or depths and may require additional SRAM mappings.

    1. ram1p1rwbe_64x44.sv

    ```
    `ifdef SAED32_SRAM
        logic [47:0] DPad;
        logic [47:0] QPad;

        assign DPad = {4'b0, D};
        assign Q = QPad[43:0];
        genvar i;
        for (i = 0; i < 6; i++) begin : sram_byte
            SRAM1RW64x8 sramIP(
            .A(A), .CE(CLK), .WEB(WEB | BWEB[i*8]), .OEB(1'b0), .CSB(CEB),
            .I(DPad[i*8 +: 8]), .O(QPad[i*8 +: 8]));
        end
    `else
        TS1N28HPCPSVTB64X44M4SW sramIP(.CLK, .CEB, .WEB, .A, .D, .BWEB, .Q);
    `endif
    ```

    2. ram1p1rwbe_64x128.sv
    
    ```
    `ifdef SAED32_SRAM
        // Use one 64x8 macro per byte to preserve byte-write enables.
        genvar i;
        for (i = 0; i < 16; i++) begin : sram_byte
            SRAM1RW64x8 sramIP(
            .A(A), .CE(CLK), .WEB(WEB | BWEB[i*8]), .OEB(1'b0), .CSB(CEB),
            .I(D[i*8 +: 8]), .O(Q[i*8 +: 8]));
        end
    `else
        TS1N28HPCPSVTB64X128M4SW sramIP(.CLK, .CEB, .WEB, .A, .D, .BWEB, .Q);
    `endif
    ```

    3. ram2p1r1wbe_64x32.sv

    ```
    `ifdef SAED32_SRAM
    genvar i;
    for (i = 0; i < 16; i++) begin : sram_lane
        logic [3:0] O1, O2;

        SRAM2RW64x4 sramIP (
        .A1   (AA),
        .A2   (AB),
        .CE1  (CLKA),
        .CE2  (CLKB),
        .WEB1 (WEBA | ~(|BWEBA[i*2 +: 2])),
        .WEB2 (WEBB | ~(|BWEBB[i*2 +: 2])),
        .OEB1 (1'b0),
        .OEB2 (1'b0),
        .CSB1 (CEBA),
        .CSB2 (CEBB),
        .I1   ({2'b0, DA[i*2 +: 2]}),
        .I2   ({2'b0, DB[i*2 +: 2]}),
        .O1   (O1),
        .O2   (O2)
        );

        assign QA[i*2 +: 2] = O1[1:0];
        assign QB[i*2 +: 2] = O2[1:0];
    end
    `else
    TSDN28HPCPA64X32M4MW sramIP(.CLKA, .CLKB, .CEBA, .CEBB, .WEBA, .WEBB,
        .AA, .AB, .DA, .DB, .BWEBA, .BWEBB, .QA, .QB);
    `endif
    ```
    
    4. ram2p1r1wbe_1024x68.sv

    ```
    `ifdef SAED32_SRAM
    // Eight depth banks and three width slices form a 1024x96 physical memory.
    logic [95:0] DAPad, DBPad, BWEBAPad, BWEBBPad;
    logic [95:0] QABank [0:7];
    logic [95:0] QBBank [0:7];
    logic [95:0] QAPad, QBPad;
    logic [2:0]  AABankQ, ABBankQ;

    assign DAPad     = {28'b0, DA};
    assign DBPad     = {28'b0, DB};
    assign BWEBAPad  = {28'b0, BWEBA};
    assign BWEBBPad  = {28'b0, BWEBB};
    assign QAPad     = QABank[AABankQ];
    assign QBPad     = QBBank[ABBankQ];
    assign QA        = QAPad[67:0];
    assign QB        = QBPad[67:0];

    always_ff @(posedge CLKA)
        if (!CEBA) AABankQ <= AA[9:7];
    always_ff @(posedge CLKB)
        if (!CEBB) ABBankQ <= AB[9:7];
    
    genvar bank, slice;
    for (bank = 0; bank < 8; bank++) begin : depth_bank
        localparam logic [2:0] BANK_ID = bank;
        for (slice = 0; slice < 3; slice++) begin : width_slice
        SRAM2RW128x32 sramIP(
            .A1(AA[6:0]), .A2(AB[6:0]), .CE1(CLKA), .CE2(CLKB),
            .WEB1(WEBA | ~(|BWEBAPad[slice*32 +: 32])),
            .WEB2(WEBB | ~(|BWEBBPad[slice*32 +: 32])),
            .OEB1(1'b0), .OEB2(1'b0),
            .CSB1(CEBA | (AA[9:7] != BANK_ID)),
            .CSB2(CEBB | (AB[9:7] != BANK_ID)),
            .I1(DAPad[slice*32 +: 32]), .I2(DBPad[slice*32 +: 32]),
            .O1(QABank[bank][slice*32 +: 32]),
            .O2(QBBank[bank][slice*32 +: 32]));
        end
    end
    `else
    TSDN28HPCPA1024X68M4MW sramIP(.CLKA, .CLKB, .CEBA, .CEBB, .WEBA, .WEBB,
        .AA, .AB, .DA, .DB, .BWEBA, .BWEBB, .QA, .QB);
    `endif
    ```

5. Run synthesis and check the results.

    ```
    $ cd $WALLY/synthDC
    ```
    ```
    $ make synth DESIGN=wallypipelinedcore CONFIG=syn_sram_rv64gc_noAtomic TECH=saed32psyn FREQ=1000 USESRAM=1 MAXOPT=1 SAIFPOWER=0
    ```

    `USESRAM=1` documents that this example uses SRAM macros. In the Design Compiler flow, the selected `syn_sram` configuration controls SRAM instantiation.

    The synthesis reports will be saved under `synthDC/runs`.

## 5. Run an example with RTL Architect

1. Place `build_saed32_stdcell_ndm.tcl`, `build_saed32_sram_ndm.tcl`, and `synth_rtlarch.tcl` in `synthDC/scripts`.

**NOTE** For NTHUCAD, please comment the EE settings and uncomment the corresponding NTHUCAD settings in `build_saed32_sram_ndm.tcl`. Do not enable both blocks.


2. Add RTL Architect setting in `synthDC/Makefile`.

    Add the following variable in line 24 after `export WIDTH ?= 32`

    ```
    export RTLARCH_MODE ?= full
    ```

    Next, add the following targets after `synth: mkdirecs configs rundc # clean` near line 86. 
    
    ```
    rtlarch: mkdirecs configs runrtlarch

    stdcellndm:
	    @mkdir -p lib/ndm
	    icc2_lm_shell -f scripts/build_saed32_stdcell_ndm.tcl | tee lib/ndm/build_saed32_stdcell_ndm.out

    sramndm:
	    @mkdir -p lib/ndm
	    icc2_lm_shell -f scripts/build_saed32_sram_ndm.tcl | tee lib/ndm/build_saed32_sram_ndm.out
    
    runrtlarch:
	    rtl_shell -64bit -f scripts/$(NAME)_rtlarch.tcl | tee $(OUTPUTDIR)/$(NAME).rtlarch.out

    ```

3. Place `.synopsys_rtl_arch.setup` in the `synthDC` directory.

4. Enter the `synthDC` directory.

    ```
    $ cd $WALLY/synthDC
    ```

5. Generate the NDM reference libraries. On EE Workstation, first build the standard-cell NDM from the RVT LEF and TT DB. Confirm Workspace check succeeded! and Created standard-cell NDM. **On NTHUCAD, use the supplied standard-cell NDM and skip this command.**

    ```
    $ make stdcellndm
    ```

    Generate the SRAM NDM reference library.

    ```
    $ make sramndm
    ```

    The SAED32 library may produce duplicate timing-arc warnings and `VDD` or `VSS` direction-mismatch messages. The NDM build is successful if the log reports `Fixed direction mismatches`, `Workspace check succeeded!`, and `Created SRAM NDM`.

6. Run the full RTL Architect flow.

    ```
    $ make rtlarch DESIGN=wallypipelinedcore CONFIG=syn_sram_rv64gc_noAtomic TECH=saed32 FREQ=1000 USESRAM=1 SAIFPOWER=0 RTLARCH_MODE=full
    ```

    `USESRAM=1` adds the generated SRAM NDM to the RTL Architect reference-library list. `RTLARCH_MODE=full` runs physical estimation and generates timing and area reports.

    Check the synthesis results in `synthDC/runs/*/reports`.
