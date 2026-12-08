# device_xiaomi_pudding-kernel

Kernel prebuilts for the **Xiaomi 17** (`pudding`, Snapdragon 8 Elite Gen 5 / SM8850, platform
`canoe`), used by the `pudding` device tree. This branch carries **Linux 6.18**:
- the GKI kernel, its GKI modules and all vendor modules, **built from source** in one build
  (see [Kernel and modules](#kernel-and-modules-built-from-source));
- the device trees (DTB/DTBO), taken from the stock firmware (the DTBs with one fixup for 6.18).

## Source firmware
The device trees (apart from the DTB fixup listed under [Contents](#contents)) and the stock
module placement (`stock/`) are taken from the official Xiaomi fastboot ROM
**HyperOS OS3.0.335.0.XPCEUXM** (EEA global, build 20260929):

`pudding_eea_global_images_OS3.0.335.0.XPCEUXM_20260929.0000.00_17.0_eea_af0aef5577.tgz`
(sha256 `cc9129729b64e46cfc245c4dc20d8ec25887feae7bc61e89b256393fa7124fa8`)

Its kernel is `6.12.69-android16-6-gc8366273ff73-ab15162216-4k`. The stock vendor modules are
built against that kernel and do not load on 6.18; none of them is used here.

## Contents
| Path | From | Notes |
|---|---|---|
| `kernel` | Built from source | Uncompressed ARM64 `Image`, 4K pages: `6.18.32-android17-5-g552762b0c506-4k` |
| `dtb/NN_dtbdump_<model>.dtb` | `vendor_boot.img` | The 12 DTBs of the stock blob, one file each; `BOARD_PREBUILT_DTBIMAGE_DIR` concatenates them in name order. `extract-files.sh` sets `arm,max-msg-size = <128>` on `qcom,cpucp-scmi` in each: Linux 6.18 limits an SCMI mailbox channel to 104 bytes without it, and the CPUCP vendor protocol uses 128-byte messages |
| `dtbo.img` | `dtbo.img` | DT table only (2 entries); AVB footer and padding removed |
| `vendor_ramdisk/` | Built from source, placed by `generate-modules.py` | First stage and recovery modules; `modules.load`, `modules.load.recovery`, `modules.blocklist` |
| `vendor_dlkm/` | Built from source, placed by `generate-modules.py` | `modules.load`, `modules.blocklist`, `system_dlkm.modules.blocklist` |
| `system_dlkm/` | Built from source | The GKI modules of the build's `system_dlkm` image, with its `modules.load` |
| `stock/` | `vendor_boot.img` ramdisk, `vendor_dlkm` partition | Names of the stock modules (`modules.txt`) and the stock load lists and blocklists, input of `generate-modules.py` |
| `kernel-headers/` | Kernel sources, see below | Installed kernel UAPI headers for the Qualcomm HALs built from source |
| `pudding-kernel.mk`, `Android.bp`, `init/` | This repo | Product settings that belong to this kernel, see [Low power modes](#low-power-modes) |

Generated files (`modules.dep`, `modules.alias`, `modules.softdep`, …) are not stored; the
build regenerates them with `depmod`.

Boot image facts the device tree must match: boot header v4, vendor_boot page size 4096,
LZ4 (legacy) ramdisks, dedicated A/B `recovery` partition.

## Use
Add this repo to your local manifest (see
[local_manifests_pudding](https://github.com/xiaomi17-pudding-dev/local_manifests_pudding))
at `device/xiaomi/pudding-kernel`. The device tree only names the directory; the common
tree's [`kernel/kernel-platform.mk`](https://github.com/xiaomi17-pudding-dev/device_xiaomi_sm8850-common/blob/lineage-24.0/kernel/kernel-platform.mk)
sets up the kernel headers, `dtb/`, `dtbo.img` and the three module sets from it:

```make
# BoardConfig.mk (before including BoardConfigCommon.mk)
KERNEL_PREBUILT_DIR := device/xiaomi/pudding-kernel

# device.mk
PRODUCT_COPY_FILES += device/xiaomi/pudding-kernel/kernel:kernel
$(call inherit-product-if-exists, device/xiaomi/pudding-kernel/pudding-kernel.mk)
```

`kernel` and all `*.ko` must come from the **same** build (see below).

## Low power modes
On Linux 6.18 the processor sometimes does not wake up from the processor-wide power
collapse (`cluster-pd2` state `D0`, PSCI `0x0200c354`) when it was entered from runtime idle
and only the CPU timer can end it; the watchdog then resets the phone. `pudding-kernel.mk`
installs `init.lpm.pudding.rc` (odm), which disables that state for runtime idle through
`/sys/devices/system/cpu/qcom_lpm/cluster-pd2/D0/disable`. System suspend still enters it:
the `qcom-cluster-lpm` governor of this kernel refuses a disabled state only in runtime idle,
so the SoC keeps its deepest sleep in standby. CPU power collapse and cluster retention stay
enabled.

## Kernel and modules (built from source)
Sources:

| Path in the kernel platform | Repository | Branch |
|---|---|---|
| `common` | [android_kernel_common](https://github.com/xiaomi17-pudding-dev/android_kernel_common) | `pudding/android17-6.18` (`552762b0c506`) |
| `vendor/qcom/sm8850` | [android_kernel_qcom_sm8850](https://github.com/xiaomi17-pudding-dev/android_kernel_qcom_sm8850) | `pudding/android17-6.18-xiaomi` (`87c7d80de493`) |
| `vendor/qcom/sm8850-modules` | [android_kernel_qcom_sm8850-modules](https://github.com/xiaomi17-pudding-dev/android_kernel_qcom_sm8850-modules) | `pudding/android17-6.18-xiaomi` (`8dc28712e307`) |
| `vendor/qcom/sm8850-devicetrees` | [LineageOS/android_kernel_qcom_sm8850-devicetrees](https://github.com/LineageOS/android_kernel_qcom_sm8850-devicetrees) | `lineage-24.0` (`297ae98`) |

`android_kernel_common` is ACK tag `android17-6.18-2026-09_r16` (`f9eb3c39baea`) with two fixes
on top: `iommu/of` stops parsing `iommu-addresses` when the translation fails (the CDSP
FastRPC region of the stock device tree otherwise crashes the kernel), and the AMBA bus gets
system sleep callbacks (without them the CoreSight devices are marked active after a system
resume while their clocks are off). The two SM8850 forks
are the LineageOS SM8850 kernel repositories (CodeLinaro `KERNEL.PLATFORM.5.0`) ported to
android17-6.18, with the Xiaomi drivers of pudding on top.
The Kleaf target is `//vendor/qcom/sm8850:pudding_perf_dist`.

In a LineageOS or PixelOS tree the Kleaf kernel platform comes from the manifest snippet
`snippets/kernel-6.18.xml` (`kernel/platform/kernel-6.18`). A local manifest adds the rest
(`pudding` is the remote of the local manifests in
[local_manifests_pudding](https://github.com/xiaomi17-pudding-dev/local_manifests_pudding);
the LineageOS remote is `github` in LineageOS and `lineageos` in PixelOS):

```xml
<manifest>
  <include name="manifests/snippets/kernel-6.18.xml" />
  <remove-project name="kernel/common" path="kernel/platform/kernel-6.18/common" />
  <project path="kernel/platform/kernel-6.18/common"
           name="android_kernel_common" remote="pudding" revision="pudding/android17-6.18" />
  <!-- the kernel-6.18 snippet has no mkbootimg; the Qualcomm boot image rules need it -->
  <project path="kernel/platform/kernel-6.18/tools/mkbootimg" name="platform/system/tools/mkbootimg"
           revision="2405c2f60447a01a9e5a34a6fcd10fa826efa7d8" upstream="main-kernel-2026" remote="aosp" />
  <project path="kernel/platform/kernel-6.18/vendor/qcom/sm8850"
           name="android_kernel_qcom_sm8850" remote="pudding" revision="pudding/android17-6.18-xiaomi" />
  <project path="kernel/platform/kernel-6.18/vendor/qcom/sm8850-modules"
           name="android_kernel_qcom_sm8850-modules" remote="pudding" revision="pudding/android17-6.18-xiaomi" />
  <project path="kernel/platform/kernel-6.18/vendor/qcom/sm8850-devicetrees"
           name="LineageOS/android_kernel_qcom_sm8850-devicetrees" remote="lineageos" revision="lineage-24.0" />
</manifest>
```

Then build (from the top of the Android tree) and lay out the modules:

```bash
python3 vendor/lineage/build/tools/kernel_kleaf_manifest.py 6.18 > /tmp/kernel-manifest.xml
cd kernel/platform/kernel-6.18
tools/bazel run --cpu=arm64 --repo_manifest="$PWD:/tmp/kernel-manifest.xml" --config=stamp \
    --//build/kernel/kleaf:allow_ddk_unsafe_headers \
    //vendor/qcom/sm8850:pudding_perf_dist -- --destdir=/tmp/pudding-dist
cp /tmp/pudding-dist/Image <this repo>/kernel
<this repo>/generate-modules.py /tmp/pudding-dist
```

`generate-modules.py` (needs `modinfo` and `fsck.erofs`) fills `vendor_ramdisk/`,
`vendor_dlkm/` and `system_dlkm/` and prints a report:
- every stock module that is built goes where stock has it, in the stock load order
  (`stock/`); stock modules that are not built are left out of the lists and reported
  (HyperOS performance and telemetry modules, drivers of chips pudding does not have);
- modules that only this build has are placed next to their users and loaded as
  dependencies;
- GKI modules come from the build's `system_dlkm` image; `zram` and `zsmalloc`, which stock
  loads from its own `vendor_dlkm` build, are loaded from `system_dlkm` (and no longer
  blocklisted there);
- the script stops on a module whose dependencies are not in reach (first stage: only
  `vendor_ramdisk`).

The build signs the GKI modules with a key it generates, and the kernel only trusts that key,
so always copy `Image` and all modules of one build together.

## Kernel headers
The Qualcomm HALs that LineageOS builds from source include kernel UAPI headers of the
Qualcomm drivers (for example `display/media/mmm_color_fmt.h`, `audio/linux/msm_audio.h`).
LineageOS generates them with `make headers_install` in `TARGET_KERNEL_SOURCE`;
`kernel-headers/Makefile` provides that target and copies the installed headers.

They are the UAPI headers of the same build: `pudding_perf_kernel-uapi-headers.tar.gz` of the
dist (`common` and `vendor/qcom/sm8850`), then every `*/include/uapi` directory of
`vendor/qcom/sm8850-modules`, installed with the kernel's own `scripts/headers_install.sh`
(later files replace earlier ones of the same name):

```bash
cd kernel/platform/kernel-6.18
mkdir -p /tmp/headers/scripts
gcc -O2 -o /tmp/headers/scripts/unifdef common/scripts/unifdef.c
tar -C /tmp/headers -xzf /tmp/pudding-dist/pudding_perf_kernel-uapi-headers.tar.gz
cd vendor/qcom/sm8850-modules
for d in $(find . -type d -path '*/include/uapi' -not -path './.git/*' | sort); do
  (cd "$d" && find . -name '*.h') | while read -r f; do
    mkdir -p "/tmp/headers/usr/include/$(dirname "$f")"
    objtree=/tmp/headers sh ../../../common/scripts/headers_install.sh "$d/$f" "/tmp/headers/usr/include/$f"
  done
done
find <this repo>/kernel-headers -mindepth 1 ! -name Makefile -delete
cp -a /tmp/headers/usr/include/. <this repo>/kernel-headers/
```

The LineageOS rule only tracks `Makefile`, `include/` and `arch/` of `TARGET_KERNEL_SOURCE`,
so after updating the headers remove
`out/soong/.intermediates/vendor/lineage/build/soong/generated_kernel_includes` once to have
them regenerated.

## Updating to a new firmware
`extract-files.sh` recreates `dtb/`, `dtbo.img` and `stock/` from an unpacked fastboot ROM:
`vendor_boot.img` and `dtbo.img` anywhere below the dump, the `vendor_dlkm` partition
extracted as `<dump>/vendor_dlkm` (`lpunpack` for `super.img`, `fsck.erofs --extract` for
the partition). Run it from the synced Android tree (it uses AOSP
`system/tools/mkbootimg/unpack_bootimg.py`; needs `python3`, `lz4`, `cpio` and `fdtput`):

```bash
cd device/xiaomi/pudding-kernel
./extract-files.sh <dump>
git status   # review: dtb/, dtbo.img and stock/
```

Then run `generate-modules.py` again on the current kernel build and update the firmware
name and checksum in this README.

## License
The kernel and all modules are GPL-2.0 (sources above). `generate-modules.py`,
`extract-files.sh` and the product files (`pudding-kernel.mk`, `Android.bp`, `init/`) are
Apache-2.0.
