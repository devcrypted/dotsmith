# Tests for windows/install.ps1's package selection. They run `-ListPackages`, which
# prints the winget IDs a machine would get and changes nothing, so they work on any OS
# with PowerShell (CI runs them on Linux). winget, WSL and hardening are not exercised.
#   Invoke-Pester tests/windows

BeforeAll {
    $script:Install = Join-Path $PSScriptRoot '..' '..' 'windows' 'install.ps1'
    $script:Base = (Get-Content -Raw (Join-Path $PSScriptRoot '..' '..' 'config' 'windows' 'packages.json') | ConvertFrom-Json).Sources.Packages.PackageIdentifier
    $script:Personas = Get-Content -Raw (Join-Path $PSScriptRoot '..' '..' 'config' 'windows' 'personas.json') | ConvertFrom-Json

    # Run the installer against a throwaway %ProgramData% so a real machine's answers
    # are never read or written.
    function Get-Packages {
        param([hashtable]$Params = @{}, [hashtable]$Profile, [hashtable]$Config)
        $env:ProgramData = Join-Path $TestDrive ([guid]::NewGuid())
        $dir = Join-Path $env:ProgramData 'dotsmith'
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
        if ($Profile) { $Profile | ConvertTo-Json | Set-Content (Join-Path $dir 'profile.json') }
        if ($Config) { $Config | ConvertTo-Json | Set-Content (Join-Path $dir 'config.json') }
        $out = & $script:Install -ListPackages @Params
        return , @($out)
    }
}

Describe 'package selection' {
    It 'installs only the base when no persona is selected' {
        $ids = Get-Packages
        $ids | Should -Be ($script:Base | Select-Object -Unique)
    }

    It 'adds the selected personas and lists a shared package once' {
        $ids = Get-Packages -Params @{ Persona = 'node,k8s' }
        $ids | Should -Contain 'OpenJS.NodeJS.LTS'
        $ids | Should -Contain 'Kubernetes.kubectl'
        @($ids | Where-Object { $_ -eq 'Docker.DockerDesktop' }).Count | Should -Be 1
        $ids | Should -Not -Contain 'Python.Python.3.13'
    }

    It 'uses the persona saved in the profile' {
        $ids = Get-Packages -Profile @{ personas = @('python') }
        $ids | Should -Contain 'astral-sh.uv'
    }

    It 'lets -Persona none clear a saved selection' {
        $ids = Get-Packages -Params @{ Persona = 'none' } -Profile @{ personas = @('python') }
        $ids | Should -Not -Contain 'astral-sh.uv'
    }

    It 'applies skipApps and extraApps from config.json' {
        $ids = Get-Packages -Params @{ Persona = 'node' } -Config @{ skipApps = @('Docker.DockerDesktop', 'Git.Git'); extraApps = @('Spotify.Spotify') }
        $ids | Should -Not -Contain 'Docker.DockerDesktop'
        $ids | Should -Not -Contain 'Git.Git'
        $ids | Should -Contain 'Spotify.Spotify'
        $ids | Should -Contain 'pnpm.pnpm'
    }

    It 'stops with the valid names for an unknown persona' {
        { Get-Packages -Params @{ Persona = 'nope' } } | Should -Throw '*nope*node*'
    }

    It 'installs the personas of -Preset' {
        $ids = Get-Packages -Params @{ Preset = 'fullstack-developer' }
        $ids | Should -Contain 'OpenJS.NodeJS.LTS'
        $ids | Should -Contain 'astral-sh.uv'
        $ids | Should -Not -Contain 'Kubernetes.kubectl'
    }

    It 'lets -Persona win over -Preset' {
        $ids = Get-Packages -Params @{ Preset = 'fullstack-developer'; Persona = 'k8s' }
        $ids | Should -Contain 'Kubernetes.kubectl'
        $ids | Should -Not -Contain 'OpenJS.NodeJS.LTS'
    }

    It 'follows the preset saved in the profile, and a saved persona choice wins over it' {
        (Get-Packages -Profile @{ preset = 'fullstack-developer' }) | Should -Contain 'OpenJS.NodeJS.LTS'
        $ids = Get-Packages -Profile @{ preset = 'fullstack-developer'; personas = @('k8s') }
        $ids | Should -Contain 'Kubernetes.kubectl'
        $ids | Should -Not -Contain 'OpenJS.NodeJS.LTS'
    }

    It 'lets -Preset none clear a saved preset' {
        $ids = Get-Packages -Params @{ Preset = 'none' } -Profile @{ preset = 'fullstack-developer' }
        $ids | Should -Not -Contain 'OpenJS.NodeJS.LTS'
    }

    It 'stops with the available presets for an unknown one, or one without Windows support' {
        { Get-Packages -Params @{ Preset = 'nope' } } | Should -Throw '*nope*fullstack-developer*'
        { Get-Packages -Params @{ Preset = 'minimal-server' } } | Should -Throw '*minimal-server*'
    }

    It 'never changes the machine: the profile file is not written' {
        Get-Packages -Params @{ Persona = 'node' } | Out-Null
        Test-Path (Join-Path $env:ProgramData 'dotsmith' 'profile.json') | Should -BeFalse
    }
}

Describe 'hardening level' {
    BeforeAll {
        # -ListHarden prints what harden.ps1 would be called with, then exits.
        function Get-Harden([hashtable]$Profile) {
            $env:ProgramData = Join-Path $TestDrive ([guid]::NewGuid())
            $dir = Join-Path $env:ProgramData 'dotsmith'
            New-Item -ItemType Directory -Force -Path $dir | Out-Null
            if ($Profile) { $Profile | ConvertTo-Json | Set-Content (Join-Path $dir 'profile.json') }
            return (& $script:Install -ListHarden -Yes | Out-String | ConvertFrom-Json)
        }
    }

    It 'is standard on a first run without answers (never aggressive)' {
        (Get-Harden).level | Should -Be 'standard'
    }

    It 'reads an old harden yes/no answer as standard or none' {
        (Get-Harden @{ harden = $true }).level | Should -Be 'standard'
        (Get-Harden @{ harden = $false }).level | Should -Be 'none'
    }

    It 'passes the aggressive keep answers on as -Keep' {
        $h = Get-Harden @{ hardenLevel = 'aggressive'; keepBluetooth = $true; keepHello = $true; keepRemote = $false; keepPrinting = $false }
        $h.level | Should -Be 'aggressive'
        @($h.keep) | Should -Be @('bluetooth', 'hello')
    }

    It 'never writes the profile' {
        Get-Harden | Out-Null
        Test-Path (Join-Path $env:ProgramData 'dotsmith' 'profile.json') | Should -BeFalse
    }
}

Describe 'setup links (spec 0014)' {
    It 'takes personas from a link like -Persona' {
        $fromLink = Get-Packages -Params @{ Link = 'personas=node' }
        $fromFlag = Get-Packages -Params @{ Persona = 'node' }
        $fromLink | Should -Be $fromFlag
    }

    It 'lets a typed -Persona win over the link' {
        $both = Get-Packages -Params @{ Link = 'personas=node'; Persona = 'none' }
        $both | Should -Be (Get-Packages -Params @{ Persona = 'none' })
    }

    It 'refuses a link with characters a setup link never has' {
        { Get-Packages -Params @{ Link = 'personas=$(whoami)' } } | Should -Throw '*never has*'
    }
}

Describe 'one local folder (spec 0019)' {
    It 'moves an old %ProgramData%\dotfiles to dotsmith once and never over an existing one' {
        $env:ProgramData = Join-Path $TestDrive ([guid]::NewGuid())
        $old = Join-Path $env:ProgramData 'dotfiles'
        New-Item -ItemType Directory -Force -Path $old | Out-Null
        '{"role":"server"}' | Set-Content (Join-Path $old 'profile.json')
        & $script:Install -ListPackages | Out-Null
        Test-Path (Join-Path $env:ProgramData 'dotsmith' 'profile.json') | Should -BeTrue
        Test-Path $old | Should -BeFalse
        # a second old folder must not replace the new one
        New-Item -ItemType Directory -Force -Path $old | Out-Null
        '{"role":"desktop"}' | Set-Content (Join-Path $old 'profile.json')
        & $script:Install -ListPackages | Out-Null
        (Get-Content (Join-Path $env:ProgramData 'dotsmith' 'profile.json') -Raw) | Should -Match 'server'
        Test-Path $old | Should -BeTrue
    }
}
