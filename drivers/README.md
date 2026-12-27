# Optional GF63 driver snapshot

The [MSI-EC upstream project](https://github.com/MControlSuite/msi-ec) documents driver support and installation. This directory preserves the build inputs shipped with the local Threshold 1.4.2-1 package. The effective DKMS version is **0.13.112**. Two historical upstream provenance files have different commit references. The [file hashes](sources.sha256) identify this exact local snapshot. The bundled [GPL license](msi-ec-0.13.112/LICENSE) applies to the driver. The broad uninstaller from the package is omitted.

If the existing driver already works, leave it alone. This optional procedure is for a fresh installation of the **same verified GF63** where the stock driver lacks the firmware match. Confirm the hardware and firmware independently first. Never force a firmware ID or disable signature checks. Check for existing package or DKMS ownership, install the kernel's matching headers, compiler and DKMS through your distribution, and use the local module signing process if required. Installing an out-of-tree driver changes which module is selected during boot.

Run from the repository root after reviewing the files and making a backup. Stop if that source tree or DKMS entry is already present.

```sh
(cd drivers/msi-ec-0.13.112 && sha256sum --strict -c ../sources.sha256)
dkms status
uname -r
sudo install -d -m 755 /usr/src/msi-ec-0.13.112
sudo install -m 644 drivers/msi-ec-0.13.112/* /usr/src/msi-ec-0.13.112/
sudo dkms add msi-ec/0.13.112
sudo dkms build msi-ec/0.13.112 -k "$(uname -r)"
sudo dkms install msi-ec/0.13.112 -k "$(uname -r)"
dkms status msi-ec/0.13.112
modinfo -n msi_ec
```

Verify the original module backup and the selected module before arranging startup. If needed, create a new `/etc/modules-load.d/coolerbridge.conf` containing only `msi-ec`. Do not overwrite an existing file. After reboot check the module, firmware identity, switch, and service logs. Check again after kernel changes. The local offline Arch build emitted a deprecated CLEAN warning and built an unsigned module in the chroot. A successful build cannot establish boot-time acceptance.

To revert this specific installation, disable the service first and remove only the startup entry you created. Run `sudo dkms remove msi-ec/0.13.112 -k "$(uname -r)"` for the kernel you installed it on. Verify restoration of the stock module using its saved digest and `modinfo` before rebooting. Retain the source while any registered kernel still needs it.
