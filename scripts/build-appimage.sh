#!/usr/bin/env bash
# Build a native type 2 AppImage without installing anything into the system Python.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
arch=$(uname -m)
case "$(uname -s)-$arch" in
    Linux-x86_64)
        sha=1a91044063c2735208e347ff19a35e5a2d1650e4a2f2a7b63fbd4a4218bd6ece ;;
    Linux-aarch64)
        sha=68b6ac11a472c37b24cef3560ab8765641293be1ad4730d03aa3d5125fc4e784 ;;
    *) echo "Build on Linux x86_64 or aarch64." >&2; exit 1 ;;
esac
for tool in uv curl sha256sum tar; do
    command -v "$tool" >/dev/null || { echo "Missing build tool: $tool" >&2; exit 1; }
done

mkdir -p dist
stage=$(mktemp -d "$root/dist/.appimage.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
app=$stage/deli.AppDir
src=$stage/source
mkdir -p "$app/usr/bin" "$app/usr/lib" "$src"

# uruntime includes mksquashfs and falls back to extraction on hosts without FUSE.
runtime=$stage/runtime
if [[ -n ${DELI_APPIMAGE_RUNTIME:-} ]]; then
    cp "$DELI_APPIMAGE_RUNTIME" "$runtime"
else
    curl -fsSL --retry 3 -o "$runtime" \
        "https://github.com/VHSgunzo/uruntime/releases/download/v0.8.5/uruntime-appimage-squashfs-$arch"
fi
printf '%s  %s\n' "$sha" "$runtime" | sha256sum --check -
chmod 755 "$runtime"

# Use uv's relocatable CPython. Never copy the build host's installed packages.
uv python install --no-bin 3.13
python=$(uv python find --no-project --managed-python --no-python-downloads 3.13)
prefix=$("$python" -IB -c 'import sys; print(sys.base_prefix)')
stdlib=$app/usr/lib/python3.13
cp -L "$prefix/bin/python3.13" "$app/usr/bin/python3"
cp -a "$prefix"/lib/libpython3*.so* "$app/usr/lib/"
tar -C "$prefix/lib" --exclude=site-packages --exclude=__pycache__ -cf - python3.13 |
    tar -C "$app/usr/lib" -xf -
# Build the regular wheel in a clean tree, away from reports, credentials and old builds.
cp -a pyproject.toml README.md LICENSE deli "$src/"
packages=$stdlib/site-packages
uv pip install --python "$python" --target "$packages" --link-mode copy "$src"
# Generated console scripts and local installation metadata contain build machine paths.
rm -rf -- "${packages:?}/bin" "$packages"/deli-*.dist-info/direct_url.json
install -m755 scripts/appimage/AppRun "$app/AppRun"
install -m644 scripts/appimage/deli.desktop "$app/deli.desktop"
install -m644 deli/templates/logo.svg "$app/deli.svg"
ln -s deli.svg "$app/.DirIcon"
ln -s ../../AppRun "$app/usr/bin/deli"

version=$("$app/usr/bin/python3" -IB -c 'from deli import __version__; print(__version__)')
name=deli-$version-$arch.AppImage
"$runtime" --appimage-mksquashfs "$app" "$stage/fs" -noappend -all-root -no-xattrs \
    -no-progress -comp zstd -b 1M
cat "$runtime" "$stage/fs" > "$stage/$name"
chmod 755 "$stage/$name"
# Test the final artifact without requiring FUSE or access to the source tree.
(
    cd "$stage"
    export APPIMAGE_EXTRACT_AND_RUN=1 TMPDIR="$stage"
    "./$name" --version | grep -Fx "deli $version"
    "./$name" --help >/dev/null
    sha256sum "$name" > "$name.sha256"
)
mv -f "$stage/$name" "$stage/$name.sha256" dist/
echo "Built dist/$name and dist/$name.sha256"
