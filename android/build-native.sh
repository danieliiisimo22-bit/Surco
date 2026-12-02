#!/usr/bin/env bash
set -euo pipefail

android_dir=$(cd "$(dirname "$0")" && pwd)
build="$android_dir/build/native"
ndk="${ANDROID_NDK_HOME:?Indica la ruta al Android NDK r28c}"
toolchain="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
jobs=${SURCO_BUILD_JOBS:-$(nproc)}
mkdir -p "$build/downloads" "$build/sources" "$build/assets/licencias"

fetch() {
    local file=$1 url=$2 hash=$3
    if ! (cd "$build/downloads" && echo "$hash  $file" | sha256sum --check --status); then
        curl --fail --location --silent --show-error --retry 3 "$url" -o "$build/downloads/$file"
    fi
    (cd "$build/downloads" && echo "$hash  $file" | sha256sum --check)
    tar -xf "$build/downloads/$file" -C "$build/sources"
}

fetch ffmpeg-7.1.3.tar.xz https://ffmpeg.org/releases/ffmpeg-7.1.3.tar.xz \
    f0bf043299db9e3caacb435a712fc541fbb07df613c4b893e8b77e67baf3adbe
fetch lame-3.100.tar.gz https://deb.debian.org/debian/pool/main/l/lame/lame_3.100.orig.tar.gz \
    ddfe36cab873794038ae2c1210557ad34857a4b6bdc515785d1da9e175b1da1e
fetch quickjs-ng-0.16.0.tar.gz https://codeload.github.com/quickjs-ng/quickjs/tar.gz/refs/tags/v0.16.0 \
    c759423f2ad8f37c8f6af7778dc5324779d5274c1a21f4855e9ad948bbdf0718

lame="$build/sources/lame-3.100"
ffmpeg="$build/sources/ffmpeg-7.1.3"
quickjs="$build/sources/quickjs-0.16.0"
cp "$lame/COPYING" "$build/assets/licencias/LAME.txt"
cp "$ffmpeg/COPYING.LGPLv2.1" "$build/assets/licencias/FFmpeg.txt"
cp "$quickjs/LICENSE" "$build/assets/licencias/QuickJS-NG.txt"

for abi in arm64-v8a x86_64; do
    case "$abi" in
        arm64-v8a) arch=aarch64; triple=aarch64-linux-android;;
        x86_64) arch=x86_64; triple=x86_64-linux-android;;
    esac
    work="$build/$abi"
    output="$build/jniLibs/$abi"
    prefix="$work/lame-install"
    clang="$toolchain/${triple}29-clang"
    mkdir -p "$work/lame" "$work/ffmpeg" "$output"

    (
        cd "$work/lame"
        if [[ ! -f "$prefix/lib/libmp3lame.a" ]]; then
            CC="$clang" AR="$toolchain/llvm-ar" RANLIB="$toolchain/llvm-ranlib" \
                CFLAGS='-O2 -fPIC -Wno-error=implicit-function-declaration' \
                "$lame/configure" --host="$triple" --prefix="$prefix" \
                --disable-shared --enable-static --disable-frontend --disable-decoder \
                --disable-gtktest --disable-asm
            make -j "$jobs"
            make install
        fi
    )

    (
        cd "$work/ffmpeg"
        "$ffmpeg/configure" --target-os=android --arch="$arch" --enable-cross-compile \
            --cc="$clang" --ar="$toolchain/llvm-ar" --ranlib="$toolchain/llvm-ranlib" \
            --nm="$toolchain/llvm-nm" --strip="$toolchain/llvm-strip" \
            --extra-cflags="-I$prefix/include -fPIE" \
            --extra-ldflags="-L$prefix/lib -pie -Wl,-z,max-page-size=16384" \
            --disable-autodetect --disable-everything --disable-network --disable-x86asm \
            --disable-doc --disable-debug --disable-ffplay --disable-ffprobe --enable-ffmpeg \
            --enable-libmp3lame --enable-protocol=file,pipe --enable-indev=lavfi \
            --enable-demuxer=matroska,mov,mp3,aac --enable-muxer=mp3,ipod,null \
            --enable-decoder=aac,opus,vorbis,mp3,pcm_s16le \
            --enable-encoder=libmp3lame,aac,pcm_s16le \
            --enable-filter=aresample,aformat,anull,sine
        make -j "$jobs" ffmpeg
        "$toolchain/llvm-strip" -o "$output/libsurco_ffmpeg.so" ffmpeg
    )

    cmake -S "$quickjs" -B "$work/quickjs" -G Ninja \
        -DCMAKE_TOOLCHAIN_FILE="$ndk/build/cmake/android.toolchain.cmake" \
        -DANDROID_ABI="$abi" -DANDROID_PLATFORM=android-29 -DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON \
        -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF
    cmake --build "$work/quickjs" --target qjs_exe --parallel "$jobs"
    "$toolchain/llvm-strip" -o "$output/libsurco_qjs.so" "$work/quickjs/qjs"
done
