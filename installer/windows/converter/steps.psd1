# trudlcport converter - the build steps, in their order (a PowerShell data file: tables and lists only, no code).
# Read by installer\windows\Invoke-TruConverter.ps1 and the window Show-TruConverter.ps1 (converter\TruConverterChain.ps1).
# How to add your own step: docs/CONVERTER_STEPS.md. Check this file: Invoke-TruConverter.ps1 -CheckSteps
# Every Python command runs the repository's own tool as a process of its own (log, exit code, watchdog); the
# installer does not replace any of them.
#
# Placeholders: {Repo} {Work} {Game} {Dlc} {Kit} {Step} (this step's own folder in the work folder) {Tmp} {Python}
# {Ffmpeg} {Ffprobe} {Steamless} {Rad} {ExeSource} (the original exe the game check found) {Pack10} {Pack11}
# {CreditsWmv1} {CreditsWmv2} (the DLC files the check verified) and {File:<name>} (a file an earlier step Provides).
# Steps marked Todo are placeholders for parts that are not built yet; they never run and say so.
@{
    Name    = 'trudlcport converter build steps'
    Version = '1'
    Steps   = @(
        # ---- inputs ---------------------------------------------------------------------------------------------
        @{
            Id    = 'dlc-files'
            Title = 'DLC packages: md5 of pack10.000 and pack11.000'
            When  = @{ Given = @('Pack10', 'Pack11') }
            Check = @{ Md5 = @{ '{Pack10}' = '5568bcf26ff41c37eb676805bb55da93'; '{Pack11}' = '2af94eb5ab87be1b05c9c863dc2c088d' } }
            Note  = 'same values as the DLC check of the engine ($DlcFiles in Invoke-TruConverter.ps1); read only'
        }
        @{
            Id             = 'game-files'
            Title          = 'PC game files: sizes against docs/data/pc_game_files.tsv'
            Run            = @(@{ Python = 'scripts/check_inputs.py'; Arguments = @('{Game}') })
            TimeoutSeconds = 300
            Note           = 'read only; add --md5 for a full md5 check (minutes)'
        }

        # ---- tru.exe: original -> Steamless output -> port exe ---------------------------------------------------
        @{
            Id       = 'exe-source'
            Title    = 'Copy the original tru.exe into the work folder'
            Run      = @(@{ Builtin = 'CopyFile'; Arguments = @('{ExeSource}', '{Step}\source.exe') })
            Outputs  = @('source.exe')
            Provides = @{ SourceExe = 'source.exe' }
            Check    = @{ Md5 = @{ 'source.exe' = @('b36da327a320eab8b5c8464b27685840', '56d1ce2dffa62f16354063da2df44d5a', '76b4da2fd9178299065bb83412f324ef') } }
            Note     = 'the original the game check found (tru.exe or a backup): Steam v1.1, Steamless output or GOG'
        }
        @{
            Id             = 'exe-steamless'
            Title          = 'Steam exe: unpack with Steamless --quiet --realign'
            DependsOn      = @('exe-source')
            When           = @{ ExeSourceKind = 'steam' }
            Run            = @(
                @{ Builtin = 'CopyFile'; Arguments = @('{File:SourceExe}', '{Step}\tru.exe') }
                @{ Tool = 'Steamless'; Arguments = @('--quiet', '--realign', '{Step}\tru.exe') }
            )
            Outputs        = @('tru.exe.unpacked.exe')
            Provides       = @{ UnpackedExe = 'tru.exe.unpacked.exe' }
            Check          = @{ Md5 = @{ 'tru.exe.unpacked.exe' = '56d1ce2dffa62f16354063da2df44d5a' } }
            TimeoutSeconds = 300
        }
        @{
            Id        = 'exe-gog'
            Title     = 'GOG exe: normalise to the Steamless output (install_dlc.py gog_to_steamless)'
            DependsOn = @('exe-source')
            When      = @{ ExeSourceKind = 'gog' }
            Run       = @(@{ Python = 'installer/windows/tru_converter_gog_exe.py'; Arguments = @('{File:SourceExe}', '{Step}\tru.exe.unpacked.exe') })
            Outputs   = @('tru.exe.unpacked.exe')
            Provides  = @{ UnpackedExe = 'tru.exe.unpacked.exe' }
            Check     = @{ Md5 = @{ 'tru.exe.unpacked.exe' = '56d1ce2dffa62f16354063da2df44d5a' } }
        }
        @{
            Id        = 'exe-unpacked'
            Title     = 'Steamless output found: take it as it is'
            DependsOn = @('exe-source')
            When      = @{ ExeSourceKind = 'steamless' }
            Run       = @(@{ Builtin = 'CopyFile'; Arguments = @('{File:SourceExe}', '{Step}\tru.exe.unpacked.exe') })
            Outputs   = @('tru.exe.unpacked.exe')
            Provides  = @{ UnpackedExe = 'tru.exe.unpacked.exe' }
            Check     = @{ Md5 = @{ 'tru.exe.unpacked.exe' = '56d1ce2dffa62f16354063da2df44d5a' } }
        }
        @{
            Id        = 'exe-port'
            Title     = 'Port exe: large-address-aware + 3 crash guards (scripts/build_exe.sh as steps)'
            DependsOn = @('exe-steamless', 'exe-gog', 'exe-unpacked')
            Run       = @(
                @{ Python = 'scripts/make_laa.py'; Arguments = @('{File:UnpackedExe}', '{Tmp}\laa.exe') }
                @{ Python = 'tools/fmod_init_guard.py'; Arguments = @('{Tmp}\laa.exe', '{Tmp}\a.exe') }
                @{ Python = 'tools/light_tex_guard.py'; Arguments = @('{Tmp}\a.exe', '{Tmp}\b.exe') }
                @{ Python = 'tools/soundplex_guard.py'; Arguments = @('{Tmp}\b.exe', '{Step}\tru.exe') }
            )
            Outputs   = @('tru.exe')
            Provides  = @{ PortExe = 'tru.exe' }
            Check     = @{ Md5 = @{ 'tru.exe' = 'f47814ff116a4a33842bdb846bf97982' } }
            Deliver   = @{ 'tru.exe' = 'tru.exe' }
            Note      = 'md5 f47814ff = scripts/build_exe.sh with the reference unpack (docs/SETUP.md)'
        }
        # TODO: port exe with the DLC 2 title-update code (B270 exe 2b7ee74c): main builds it only as a binary
        # patch (tools/win_diag/fix_exe.py needs tru.exe.bsdiff, not on main); docs/FINDINGS.md: the catalogue rebuild
        # mode is not part of the repository. Until then exe-port delivers the build_exe.sh exe.
        @{
            Id    = 'exe-title-update'
            Title = 'Port exe: DLC 2 title-update code'
            Todo  = 'no source build on main: B270 exe only as a binary patch of a kit'
        }

        # ---- DLC files (issue #106: everything built on the player's PC, no game data in a release) -------------
        # TODO: #106 step 1 - sections identical to the player's PC archives read from patch.000 / bigfile.000
        # (recorded archive / entry / section list); the tool for players is not on main yet.
        @{
            Id    = 'dlc-pc-copy'
            Title = 'DLC files: sections copied from the PC archives'
            Todo  = '#106 step 1'
        }
        # TODO: #106 step 2 - Wave sections and .mul re-encoded from the player's Xbox files with ffmpeg; the encoder
        # must get faster first (16 min for one 19.6 MB .mul).
        @{
            Id    = 'dlc-audio'
            Title = 'DLC files: audio from the Xbox files (ffmpeg)'
            Todo  = '#106 step 2'
        }
        # #106 step 3, first part (#136): the two tables tools/mesh_convert.py reads, built from the player's PC
        # bigfile.000 by tools/mesh_tables_build.py. The tool gates both tables against docs/data/mesh_tables.json
        # itself (exit 1, nothing written, when one differs); later steps use them as {File:MeshVdecl} / {File:MeshLut}.
        @{
            Id             = 'dlc-mesh-tables'
            Title          = 'Mesh tables: vertex formats + DEC3N table from the PC game (tools/mesh_tables_build.py)'
            Run            = @(@{ Python = 'tools/mesh_tables_build.py'; Arguments = @('build', '--game', '{Game}', '--out', '{Step}', '--report', '{Step}\mesh_tables_report.json') })
            Outputs        = @('pc_vdecl_hash.pkl', 'dec3n_lut.pkl', 'mesh_tables_report.json')
            Provides       = @{ MeshVdecl = 'pc_vdecl_hash.pkl'; MeshLut = 'dec3n_lut.pkl' }
            TimeoutSeconds = 1800
            Note           = 'reads the game folder only; no fixed md5 of the .pkl files here: the tool checks the md5 of the table contents'
        }
        # TODO: #106 step 3, rest - conv_anim, mesh_convert / terrain_convert at install time (they would read the
        # mesh tables of dlc-mesh-tables).
        @{
            Id    = 'dlc-anim-mesh'
            Title = 'DLC files: animations and meshes'
            Todo  = '#106 step 3 (the mesh tables are built above)'
        }
        # TODO: #106 step 4 - menu images with tools/raw_image_convert.py; missing: taking the .raw images out of the
        # player's pack10 / pack11 and placing the results (the tool converts single files).
        @{
            Id    = 'dlc-menu-images'
            Title = 'DLC files: menu images (raw_image_convert)'
            Todo  = '#106 step 4'
        }
        # TODO: #106 step 6 - a replayable shader translator run on the player's PC.
        @{
            Id    = 'dlc-shaders'
            Title = 'DLC files: shader libraries (translator)'
            Todo  = '#106 step 6'
        }
        # TODO: putting the DLC files together into mods\ (what the kit's bsdiff patches did, B1..B270 conversion +
        # tools/build_chain.py with docs/data/chain/, B271 and later) is not runnable for players yet; it needs #106
        # steps 1-6.
        @{
            Id    = 'dlc-assemble'
            Title = 'DLC files: build mods\ from the parts above'
            Todo  = '#106 steps 1-6 (no kit any more)'
        }
        @{
            Id             = 'kit-check'
            Title          = 'Release kit (if one is given with -KitDir): install_dlc.py --check'
            Optional       = $true
            When           = @{ Given = @('Kit', 'Dlc', 'Game') }
            Run            = @(@{ Python = 'scripts/install_dlc.py'; Arguments = @('--game', '{Game}', '--dlc', '{Dlc}', '--kit', '{Kit}', '--check') })
            TimeoutSeconds = 3600
            Note           = 'read only; kits are withdrawn (#106), this checks an old kit a player still has'
        }

        # ---- end credits (needed to finish each DLC) -------------------------------------------------------------
        @{
            Id             = 'credits-dlc1'
            Title          = 'End credits DLC 1: credits_DLC1.bik (ffmpeg + RAD Video Tools)'
            Optional       = $true
            When           = @{ Given = @('CreditsWmv1', 'Ffmpeg', 'Ffprobe', 'Rad') }
            Run            = @(@{ Python = 'scripts/credits_convert.py'; Arguments = @('--dlc', '1', '{CreditsWmv1}', '-o', '{Step}', '--work', '{Tmp}', '--ffmpeg', '{Ffmpeg}', '--ffprobe', '{Ffprobe}', '--rad', '{Rad}') })
            Outputs        = @('credits_DLC1.bik')
            Deliver        = @{ 'credits_DLC1.bik' = 'movies\credits_DLC1.bik' }
            TimeoutSeconds = 7200
            Note           = 'RAD versions differ, so no fixed md5: credits_convert.py checks the movie itself (exit 0)'
        }
        @{
            Id             = 'credits-dlc2'
            Title          = 'End credits DLC 2: credits_DLC2.bik (ffmpeg + RAD Video Tools)'
            Optional       = $true
            When           = @{ Given = @('CreditsWmv2', 'Ffmpeg', 'Ffprobe', 'Rad') }
            Run            = @(@{ Python = 'scripts/credits_convert.py'; Arguments = @('--dlc', '2', '{CreditsWmv2}', '-o', '{Step}', '--work', '{Tmp}', '--ffmpeg', '{Ffmpeg}', '--ffprobe', '{Ffprobe}', '--rad', '{Rad}') })
            Outputs        = @('credits_DLC2.bik')
            Deliver        = @{ 'credits_DLC2.bik' = 'movies\credits_DLC2.bik' }
            TimeoutSeconds = 7200
        }

        # ---- game folder (only with -Install / -Apply, after one confirmation) ----------------------------------
        @{
            Id    = 'install'
            Title = 'Install into the game folder (replaced files kept with a time suffix)'
            Phase = 'install'
            Run   = @(@{ Builtin = 'Install' })
        }
        @{
            Id        = 'install-verify'
            Title     = 'Check the installed files against the install record'
            Phase     = 'install'
            DependsOn = @('install')
            Run       = @(@{ Builtin = 'VerifyInstall' })
        }
        @{
            Id        = 'install-verify-upstream'
            Title     = 'Same check with scripts/install_dlc.py --verify'
            Phase     = 'install'
            Optional  = $true
            DependsOn = @('install')
            Run       = @(@{ Python = 'scripts/install_dlc.py'; Arguments = @('--game', '{Game}', '--verify') })
        }
    )
}
