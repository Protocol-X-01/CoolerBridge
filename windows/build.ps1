# Build with the Windows .NET Framework compiler and WPF reference assemblies.
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$framework=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$csc=Join-Path $framework 'csc.exe'
$out=Join-Path $PSScriptRoot '.build'
New-Item -ItemType Directory -Path $out -Force | Out-Null
& $csc /nologo /codepage:65001 /target:winexe /platform:x64 /optimize+ "/out:$out\CoolerBridge.exe" "/lib:$framework\WPF" /r:System.Windows.Forms.dll,System.Management.dll,System.Drawing.dll,WindowsBase.dll,UIAutomationClient.dll,UIAutomationTypes.dll App.cs Hardware.cs MsiPanel.cs Policy.cs Session.cs
if($LASTEXITCODE -ne 0){throw 'Application build failed'}
foreach($test in @('Checks','Probe')){
    & $csc /nologo "/out:$out\$test.exe" "/r:$out\CoolerBridge.exe" "tests\$test.cs"
    if($LASTEXITCODE -ne 0){throw 'Test build failed'}
    & "$out\$test.exe"
    if($LASTEXITCODE -ne 0){throw 'Test failed'}
}
