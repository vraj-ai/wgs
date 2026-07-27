# Bundled native assemblies

## `NvAPIWrapper.Net.dll`

Third-party open-source binary. **Not a secret.** Bundled deliberately so that
`wgo` can read and write NVIDIA Driver Settings Registry (DRS) entries without
requiring the user to install anything from NuGet — see
[ADR 0003](../../../CONTEXT/adr/0003-nvidia-settings-via-nvapiwrapper-pythonnet.md).

| Field | Value |
| --- | --- |
| Project | [falahati/NvAPIWrapper](https://github.com/falahati/NvAPIWrapper) |
| NuGet package id | `NvAPIWrapper.Net` |
| Version | `0.8.1.101` |
| Source URL | `https://api.nuget.org/v3-flatcontainer/nvapiwrapper.net/0.8.1.101/nvapiwrapper.net.0.8.1.101.nupkg` |
| Package SHA256 | `69AFE9073D22634B0FF40B7ADF80030D31B0B27BF8513D660BBA827097924B8E` |
| Extracted from | `lib/netstandard2.0/NvAPIWrapper.dll` |
| Bundled as | `NvAPIWrapper.Net.dll` |
| DLL SHA256 | `B1A320D22B2A33A32A17EBE8AC3192F35EAB0F4AAED8ED6ECFAE99B0D0DA98EB` |
| DLL size | 467,968 bytes |
| License | MIT (Copyright © Soroush Falahati) |
| Targets NVAPI | R410 |

### Why the filename differs from the upstream assembly

The NuGet **package id** is `NvAPIWrapper.Net`, but the **assembly** inside it is
named `NvAPIWrapper.dll`. ADR 0003, `pyproject.toml`, and `wgo/gpu/nvapi.py` all
refer to `NvAPIWrapper.Net.dll`, so the file is bundled under the package-id name.
This is safe: the loader uses path-based `clr.AddReference(<absolute path>)`, which
resolves to `Assembly.LoadFrom`. Assembly identity comes from the manifest, not the
filename, and NvAPIWrapper has no non-BCL dependencies to resolve by simple name.
Verified live — `import NvAPIWrapper` and `from NvAPIWrapper.DRS import
DriverSettingsSession` both succeed against the renamed file.

### Why `netstandard2.0` and not `net45`

The package ships `lib/net45/` and `lib/netstandard2.0/`. We bundle
`netstandard2.0` because it loads under **both** .NET Framework 4.7.2+ (the runtime
ADR 0003 requires) and modern .NET, so it works whichever CLR `pythonnet` hosts.
`net45` is .NET Framework only.

### Not bundled

`nvapi64.dll` is NVIDIA proprietary and ships with the graphics driver. We never
redistribute it. If it is absent, `wgo.gpu.nvapi` degrades per **INV-FAIL-NVAPI**.

### Reproducing this file

```powershell
$url = "https://api.nuget.org/v3-flatcontainer/nvapiwrapper.net/0.8.1.101/nvapiwrapper.net.0.8.1.101.nupkg"
Invoke-WebRequest -Uri $url -OutFile nvapiwrapper.nupkg -UseBasicParsing
Expand-Archive nvapiwrapper.nupkg -DestinationPath nvapiwrapper
Copy-Item nvapiwrapper\lib\netstandard2.0\NvAPIWrapper.dll src\wgo\native\NvAPIWrapper.Net.dll
Get-FileHash src\wgo\native\NvAPIWrapper.Net.dll -Algorithm SHA256
```
