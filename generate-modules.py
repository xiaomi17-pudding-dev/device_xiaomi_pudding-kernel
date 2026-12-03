#!/usr/bin/env python3
#
# SPDX-FileCopyrightText: The LineageOS Project
# SPDX-License-Identifier: Apache-2.0
#
"""Lay out the kernel modules of a kernel build like the stock firmware.

The placement of the stock modules (vendor_boot ramdisk or vendor_dlkm) and the
stock load lists are what the device is known to boot with, so the module
directories of this repo are derived from them (stock/, see extract-files.sh)
and filled with the modules of a kernel build (the dist directory of
//vendor/qcom/sm8850:pudding_perf_dist, see README.md):
  - a stock module that is built (same name, or renamed in RENAMES) goes where
    stock has it, in the stock load order;
  - a stock module that is not built is left out of every list (first-stage init
    fails on a listed module that is missing) and reported;
  - a module that only the build has is placed where its users are
    (vendor_ramdisk if a vendor_ramdisk module depends on it, else vendor_dlkm),
    not listed (modprobe loads it as a dependency), and reported;
  - a vendor_dlkm module may use a vendor_ramdisk module only if first stage
    loads it (vendor_ramdisk modules.load); otherwise vendor_dlkm gets a copy;
  - system_dlkm gets the modules of the GKI system_dlkm image of the build,
    with its load list. A GKI module that stock loads from vendor_dlkm (stock
    ships its own build there, e.g. zram) is loaded from system_dlkm instead and
    its system_dlkm.modules.blocklist entry is dropped; vendor_ramdisk keeps
    GKI copies where stock has them (first stage and recovery cannot load
    from system_dlkm).
Dependencies are checked: every vendor_ramdisk module must find its
dependencies in vendor_ramdisk; vendor_dlkm may also use system_dlkm and the
vendor_ramdisk modules that first stage loads.

Usage: ./generate-modules.py <dist>
Needs modinfo (kmod) and fsck.erofs (erofs-utils).
"""
import os
import shutil
import subprocess
import sys
import tempfile

MY_DIR = os.path.dirname(os.path.abspath(__file__))
STOCK = os.path.join(MY_DIR, 'stock')

# stock name -> name in the build (None: built into another module)
RENAMES = {
    'sc96281_charger.ko': 'sc96281_comp.ko',
    'mca_voter.ko': 'mca_common.ko',  # same source (mca_voter.c), other module name
}

LISTS = {
    'vendor_ramdisk': ['modules.load', 'modules.load.recovery', 'modules.blocklist'],
    'vendor_dlkm': ['modules.load', 'modules.blocklist', 'system_dlkm.modules.blocklist'],
}


def ko_files(top):
    found = {}
    for root, _, files in os.walk(top):
        if 'unstripped' in root.split(os.sep):
            continue
        for f in files:
            if f.endswith('.ko'):
                found.setdefault(f, []).append(os.path.join(root, f))
    return found


def depends(path):
    out = subprocess.run(['modinfo', '-F', 'depends', path], capture_output=True, text=True,
                         check=True).stdout.strip()
    return [d + '.ko' for d in out.split(',') if d]


def gki_image_modules(dist):
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(['fsck.erofs', '--extract=' + os.path.join(tmp, 'x'),
                        os.path.join(dist, 'system_dlkm.flatten.erofs.img')],
                       check=True, capture_output=True)
        return sorted(ko_files(tmp))


def norm(ko):
    # module names use '_' and '-' interchangeably
    return ko.replace('-', '_')


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    dist = sys.argv[1]
    rep = []

    built = ko_files(dist)
    dup = {k: v for k, v in built.items()
           if len(v) > 1 and len({open(p, 'rb').read() for p in v}) > 1}
    if dup:
        rep.append('## Modules with differing copies in the dist (first one used)')
        rep += [f'- {k}: {", ".join(v)}' for k, v in sorted(dup.items())]
    built = {k: v[0] for k, v in built.items()}
    by_norm = {norm(k): k for k in built}

    gki_load = [ln.strip() for ln in open(os.path.join(dist, 'system_dlkm.modules.load'))
                if ln.strip()]
    gki = set(gki_image_modules(dist))
    missing = sorted({os.path.basename(m) for m in gki_load} - gki)
    if missing:
        sys.exit('GKI load list names modules that are not in the image: ' + ' '.join(missing))

    def built_for(stock_name):
        n = RENAMES.get(stock_name, stock_name)
        return n if n in built else None

    sets = {}
    gki_moved = set()
    for part in LISTS:
        stock_kos = open(os.path.join(STOCK, part, 'modules.txt')).read().split()
        sets[part] = {built_for(k) for k in stock_kos} - {None}
        if part == 'vendor_dlkm':
            gki_moved = sets[part] & gki
            sets[part] -= gki
        not_built = [k for k in stock_kos if built_for(k) is None]
        rep.append(f'## {part}: stock {len(stock_kos)}, here {len(sets[part])}, '
                   f'not built {len(not_built)}')
        rep.append(' '.join(not_built) or '(none)')
    rep.append('## GKI modules that stock loads from vendor_dlkm, loaded from system_dlkm')
    rep.append(' '.join(sorted(gki_moved)) or '(none)')

    deps = {k: depends(p) for k, p in built.items()}

    # modules loaded by first stage (normal boot: the load list and its dependencies), the only
    # vendor_ramdisk modules vendor_dlkm can use
    first_stage = set()
    todo = [built_for(os.path.basename(ln.strip()))
            for ln in open(os.path.join(STOCK, 'vendor_ramdisk', 'modules.load')) if ln.strip()]
    while todo:
        m = todo.pop()
        if m is None or m in first_stage:
            continue
        first_stage.add(m)
        todo += [by_norm.get(norm(d), d) for d in deps.get(m, [])]

    # dependency closure
    pulled = {}
    unresolved = []
    changed = True
    while changed:
        changed = False
        for part in LISTS:
            for m in sorted(sets[part]):
                for d in deps[m]:
                    d = by_norm.get(norm(d), d)
                    if d in sets[part]:
                        continue
                    if part == 'vendor_dlkm' and (d in gki or d in first_stage):
                        continue
                    if d not in built:
                        unresolved.append(f'{part}/{m} needs {d}')
                        continue
                    sets[part].add(d)
                    pulled.setdefault(d, set()).add(part)
                    changed = True
    if unresolved:
        sys.exit('Unresolved dependencies:\n' + '\n'.join(sorted(set(unresolved))))
    rep.append(f'## Added as dependencies ({len(pulled)})')
    rep += [f'- {k} -> {", ".join(sorted(v))}' for k, v in sorted(pulled.items())]
    unused = sorted(set(built) - sets['vendor_ramdisk'] - sets['vendor_dlkm'] - gki)
    rep.append(f'## Built but not shipped ({len(unused)}): no stock module needs them')
    rep.append(' '.join(unused) or '(none)')

    for part, names in LISTS.items():
        d = os.path.join(MY_DIR, part)
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        for m in sorted(sets[part]):
            shutil.copy2(built[m], d)
        for ln in names:
            kept, dropped, seen = [], [], set()
            for raw in open(os.path.join(STOCK, part, ln)).read().splitlines():
                if not raw.strip():
                    continue
                if ln.endswith('blocklist'):
                    words = raw.split()
                    if (ln.startswith('system_dlkm') and len(words) == 2
                            and by_norm.get(norm(words[1]) + '.ko') in gki_moved):
                        dropped.append(words[1])
                        continue
                    kept.append(raw)  # blocking an absent module is harmless
                    continue
                n = built_for(os.path.basename(raw.strip()))
                if part == 'vendor_dlkm' and n in gki_moved:
                    continue  # loaded from system_dlkm
                if n is None or n not in sets[part]:
                    dropped.append(os.path.basename(raw.strip()))
                elif n not in seen:
                    seen.add(n)
                    kept.append(n)
            with open(os.path.join(d, ln), 'w') as f:
                f.write('\n'.join(kept) + '\n')
            if dropped:
                rep.append(f'## {part}/{ln}: {len(kept)} kept, {len(dropped)} left out')
                rep.append(' '.join(dropped))

    d = os.path.join(MY_DIR, 'system_dlkm')
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    for m in sorted(gki):
        shutil.copy2(built[m], d)
    with open(os.path.join(d, 'modules.load'), 'w') as f:
        f.write('\n'.join(gki_load) + '\n')
    rep.append(f'## system_dlkm: {len(gki)} GKI modules, {len(gki_load)} in modules.load')

    print('\n'.join(rep))


if __name__ == '__main__':
    main()
