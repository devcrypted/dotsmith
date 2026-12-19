# Tests for windows/ssh.ps1 (spec 0017). The script is dot-sourced, which defines its functions
# and returns before anything on the machine changes, so these run on any OS with PowerShell.
#   Invoke-Pester tests/windows

BeforeAll {
    $script:Script = Join-Path $PSScriptRoot '..' '..' 'windows' 'ssh.ps1'
    . $script:Script
}

Describe 'which key this machine gets' {
    It 'generates a separate GitHub-only key by default' {
        $plan = Get-SshPlan -SshDir 'C:\u\.ssh'
        $plan.Mode | Should -Be 'generate'
        $plan.Name | Should -Be 'id_ed25519_github'
        $plan.Refused | Should -BeFalse
    }
    It 'refuses to install the master key unless -AllowMaster is given' {
        $plan = Get-SshPlan -SshDir 'C:\u\.ssh' -FromFile 'D:\keys\id_ed25519'
        $plan.Refused | Should -BeTrue
        $plan.Reason | Should -Match '-AllowMaster'
        $plan.Reason | Should -Match 'untrusted'
    }
    It 'installs the master key with -AllowMaster, under its usual name' {
        $plan = Get-SshPlan -SshDir 'C:\u\.ssh' -FromFile 'D:\keys\id_ed25519' -AllowMaster
        $plan.Mode | Should -Be 'existing'
        $plan.Refused | Should -BeFalse
        $plan.Name | Should -Be 'id_ed25519'
    }
    It 'never overwrites a key that is already there, unless -Force' {
        (Get-SshPlan -SshDir 'C:\u\.ssh' -KeyExists).Mode | Should -Be 'present'
        (Get-SshPlan -SshDir 'C:\u\.ssh' -KeyExists -FromFile 'x' -AllowMaster).Mode | Should -Be 'present'
        (Get-SshPlan -SshDir 'C:\u\.ssh' -KeyExists -Force).Mode | Should -Be 'generate'
    }
    It 'takes the name given' {
        (Get-SshPlan -SshDir 'C:\u\.ssh' -Name 'id_work').Name | Should -Be 'id_work'
    }
}

Describe 'permissions use icacls, owner only' {
    It 'removes inherited rights and grants only the user' {
        $args1 = Get-AclArgument -Path 'C:\u\.ssh\id_ed25519' -User 'PC\ada'
        $args1[0] | Should -Be 'C:\u\.ssh\id_ed25519'
        $args1 | Should -Contain '/inheritance:r'
        $args1 | Should -Contain '/grant:r'
        ($args1 -join ' ') | Should -Match 'PC\\ada:\(F\)'
        ($args1 -join ' ') | Should -Not -Match 'Everyone|Users|Authenticated'
    }
    It 'covers what is inside the folder' {
        (Get-AclArgument -Path 'C:\u\.ssh' -User 'PC\ada' -Directory) -join ' ' | Should -Match '\(OI\)\(CI\)F'
    }
}

Describe 'the OpenSSH agent' {
    It 'is set to start automatically and started' {
        $steps = Get-AgentStep
        $steps | Should -Contain 'Set-Service ssh-agent -StartupType Automatic'
        $steps | Should -Contain 'Start-Service ssh-agent'
    }
}

Describe 'the ssh config block' {
    It 'is added once, keeps other text, and can be run again' {
        $config = Join-Path $TestDrive 'config'
        Set-Content $config "Host work`n    User ada`n"
        Set-ConfigBlock -Path $config -Name 'id_ed25519_github' | Should -BeTrue
        Set-ConfigBlock -Path $config -Name 'id_ed25519_github' | Should -BeFalse
        $text = Get-Content $config -Raw
        $text | Should -Match 'Host work'
        ([regex]::Matches($text, '# >>> dotsmith ssh >>>')).Count | Should -Be 1
        $text | Should -Match 'AddKeysToAgent yes'
        $text | Should -Match 'IdentityFile ~/.ssh/id_ed25519_github'
    }
}

Describe 'a dry run' {
    It 'changes nothing' {
        $dir = Join-Path $TestDrive 'dry' '.ssh'
        & $script:Script -DryRun -SshDir $dir *> $null
        Test-Path $dir | Should -BeFalse
    }
    It 'says what it would do' {
        $dir = Join-Path $TestDrive 'dry2' '.ssh'
        $out = & $script:Script -DryRun -SshDir $dir 6>&1 | Out-String
        $out | Should -Match 'would'
    }
}
