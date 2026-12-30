# Spec 0021: asking for Administrator, the preview, and going on after a restart. The functions are
# taken out of install.ps1 and run with fakes, so nothing here needs Windows or changes it.
#   Invoke-Pester tests/windows

BeforeAll {
    $script:Install = Join-Path $PSScriptRoot '..' '..' 'windows' 'install.ps1'
    $ast = [System.Management.Automation.Language.Parser]::ParseFile($script:Install, [ref]$null, [ref]$null)
    $wanted = 'Get-RelaunchCommand', 'Get-LinuxCommand', 'Get-PlanLine', 'Register-Resume', 'Invoke-LinuxSetup', 'Invoke-Wsl', 'Move-OldClone', 'Test-AskPersona'
    foreach ($f in $ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] }, $true)) {
        if ($wanted -contains $f.Name) { . ([scriptblock]::Create($f.Extent.Text)) }
    }
    $script:InstallUrl = $InstallUrl = 'https://dot.kamal.sh'
}

Describe 'Get-RelaunchCommand' {
    It 'downloads the installer again when it came from the web, and keeps the arguments' {
        $c = Get-RelaunchCommand -ScriptPath '' -Bound @{ Yes = [switch]$true; Persona = @('node', 'k8s'); Link = 'preset=x&wm=none' }
        $c | Should -BeLike "*irm 'https://dot.kamal.sh/windows'*"
        $c | Should -BeLike "*-Yes*"
        $c | Should -BeLike "*-Persona 'node','k8s'*"
        $c | Should -BeLike "*-Link 'preset=x&wm=none'*"
    }
    It 'runs the same file from a checkout, and a quote in a value cannot break out' {
        $c = Get-RelaunchCommand -ScriptPath "C:\it's here\install.ps1" -Bound @{ Distro = "a'; calc; '" }
        $c | Should -BeLike "& 'C:\it''s here\install.ps1'*"
        $c | Should -BeLike "*-Distro 'a''; calc; '''*"
        $errors = $null
        [void][System.Management.Automation.Language.Parser]::ParseInput($c, [ref]$null, [ref]$errors)
        $errors | Should -BeNullOrEmpty
    }
    It 'leaves out a switch that is off' {
        Get-RelaunchCommand -ScriptPath 'x.ps1' -Bound @{ SkipWsl = [switch]$false } | Should -Not -BeLike '*SkipWsl*'
    }
}

Describe 'Get-LinuxCommand' {
    It 'is the one Linux command' {
        Get-LinuxCommand | Should -Be "curl -fsSL 'https://dot.kamal.sh/linux' | bash"
    }
    It 'passes a setup link and -Yes on' {
        Get-LinuxCommand -Link 'preset=x&wm=none' -Yes | Should -Be "curl -fsSL 'https://dot.kamal.sh/linux?preset=x&wm=none' | bash -s -- --yes"
    }
}

Describe 'Get-PlanLine' {
    It 'names every part that will change' {
        $lines = Get-PlanLine -Package 'Git.Git', 'Brave.Brave' -Config -Wsl -Distro 'Ubuntu-24.04' -HardenLevel 'standard'
        $text = $lines -join "`n"
        foreach ($part in 'Git.Git', 'Brave.Brave', 'config files', 'Ubuntu-24.04', 'standard') { $text | Should -BeLike "*$part*" }
    }
    It 'leaves out what is skipped' {
        Get-PlanLine -HardenLevel 'none' | Should -BeNullOrEmpty
    }
}

Describe 'Register-Resume' {
    BeforeEach { Mock New-Item { } -ParameterFilter { $Path -like 'HKCU:*' }; Mock Set-ItemProperty { } }
    It 'runs once at sign-in, and only starts the resume step' {
        $folder = Join-Path $TestDrive 'resume'
        Register-Resume -Command "& 'x.ps1' -Resume" -Folder $folder
        Get-Content (Join-Path $folder 'resume.ps1') | Should -Be "& 'x.ps1' -Resume"
        Should -Invoke Set-ItemProperty -Times 1 -Exactly -ParameterFilter {
            $Path -eq 'HKCU:\Software\Microsoft\Windows\CurrentVersion\RunOnce' -and $Name -eq 'dotsmith' -and
            $Value -like '*-File "*resume.ps1"' -and $Value.Length -le 260
        }
    }
    It 'refuses a path Windows would silently ignore' {
        { Register-Resume -Command 'x' -Folder ('/tmp/' + 'x' * 250) } | Should -Throw '*too long*'
    }
}

Describe 'Invoke-LinuxSetup' {
    BeforeEach {
        $script:calls = [Collections.Generic.List[string]]::new()
        $script:uids = [Collections.Generic.Queue[string]]::new()
        function global:wsl.exe {
            $script:calls.Add($args -join ' ')
            $global:LASTEXITCODE = 0
            if ($args -contains '--list') { return "U`0b`0u`0n`0t`0u`0-24.04" }
            if ($args -contains 'id') { return $script:uids.Dequeue() }
        }
        Mock Invoke-Wsl { $script:calls.Add($Arguments); return 0 }
        Mock Write-Host { }
        Mock Write-Warning { }
    }
    AfterEach { Remove-Item Function:\wsl.exe -ErrorAction SilentlyContinue }

    It 'starts the Linux installer straight away when Ubuntu has a user' {
        $script:uids.Enqueue('1000')
        Invoke-LinuxSetup -Distro 'Ubuntu-24.04' -Command 'the command' | Should -BeTrue
        $script:calls[-1] | Should -BeLike '*-- bash -c "the command"'
        @($script:calls | Where-Object { $_ -eq '-d Ubuntu-24.04' }).Count | Should -Be 0
    }
    It 'lets you create the Ubuntu user first' {
        $script:uids.Enqueue('0'); $script:uids.Enqueue('1000')
        Invoke-LinuxSetup -Distro 'Ubuntu-24.04' -Command 'the command' | Should -BeTrue
        $script:calls | Should -Contain '-d Ubuntu-24.04'
        $script:calls[-1] | Should -BeLike '*-- bash -c "the command"'
    }
    It 'stops with the command to run when there is still no user' {
        $script:uids.Enqueue('0'); $script:uids.Enqueue('0')
        Invoke-LinuxSetup -Distro 'Ubuntu-24.04' -Command 'the command' | Should -BeFalse
        @($script:calls | Where-Object { $_ -like '*the command*' }).Count | Should -Be 0
        Should -Invoke Write-Warning -ParameterFilter { $Message -like '*the command*' }
    }
    It 'reports a Linux setup that failed' {
        $script:uids.Enqueue('1000')
        Mock Invoke-Wsl { return 2 }
        Invoke-LinuxSetup -Distro 'Ubuntu-24.04' -Command 'c' | Should -BeFalse
        Should -Invoke Write-Warning -ParameterFilter { $Message -like '*c*' }
    }
    It 'installs the distro when the restart came before it' {
        $script:uids.Enqueue('1000')
        [void](Invoke-LinuxSetup -Distro 'Ubuntu-26.04' -Command 'c')
        $script:calls | Should -Contain '--install --distribution Ubuntu-26.04 --no-launch'
    }
}

Describe 'Move-OldClone' {
    BeforeEach {
        $script:root = Join-Path $TestDrive ([guid]::NewGuid()) 'dotfiles'
        New-Item -ItemType Directory -Force -Path $script:root | Out-Null
        Push-Location $script:root
        git init -q; git config user.name Ada; git config user.email ada@example.com
        'x' | Set-Content config.yaml
        git add -A; git commit -q -m one
        Pop-Location
        Mock Write-Host { }
    }
    It 'renames a clone in the older layout when everything in it is pushed' {
        git -C $script:root update-ref refs/remotes/origin/main HEAD
        Move-OldClone $script:root | Should -BeTrue
        Test-Path $script:root | Should -BeFalse
        @(Get-ChildItem (Split-Path $script:root) -Filter 'dotfiles.old-*').Count | Should -Be 1
    }
    It 'keeps one with unpushed commits or edits where it is' {
        Mock Write-Warning { }
        Move-OldClone $script:root | Should -BeFalse
        git -C $script:root update-ref refs/remotes/origin/main HEAD
        'y' | Set-Content (Join-Path $script:root 'config.yaml')
        Move-OldClone $script:root | Should -BeFalse
        Test-Path $script:root | Should -BeTrue
        Should -Invoke Write-Warning -Times 2 -Exactly
    }
}

Describe 'Test-AskPersona' {
    It 'asks when the command picked nothing' {
        Test-AskPersona -Bound @{ } | Should -BeTrue
        Test-AskPersona -Bound @{ Setup = $true } | Should -BeTrue
        Test-AskPersona -Bound @{ Preset = 'none' } | Should -BeTrue
    }
    It 'does not ask again what the command already says' {
        Test-AskPersona -Bound @{ Preset = 'fullstack-developer' } | Should -BeFalse
        Test-AskPersona -Bound @{ Persona = @('node') } | Should -BeFalse
        Test-AskPersona -Bound @{ Persona = @('none') } | Should -BeFalse
    }
}

Describe 'install.ps1 as a whole' {
    It 'previews with -Plan, changing nothing and needing no Administrator' {
        $env:ProgramData = Join-Path $TestDrive ([guid]::NewGuid())
        $out = & $script:Install -Plan -Persona node 6>&1 | Out-String
        $out | Should -BeLike '*OpenJS.NodeJS.LTS*'
        $out | Should -BeLike '*Ubuntu-24.04*'
        $out | Should -BeLike '*Nothing was changed*'
        Test-Path (Join-Path $env:ProgramData 'dotsmith') | Should -BeFalse
    }
}
