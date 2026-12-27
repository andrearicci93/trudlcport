#!/bin/sh
# Build tools/native/trufast.so / .dylib with the C compiler of the system (cc). Optional, see trufast.c.
cd "$(dirname "$0")" || exit 1
case "$(uname -s)" in Darwin) out=trufast.dylib ;; *) out=trufast.so ;; esac
l=libdeflate/lib
exec ${CC:-cc} -O2 -std=gnu11 -fPIC -fvisibility=hidden -shared -o "$out" trufast.c $l/adler32.c $l/deflate_compress.c \
    $l/deflate_decompress.c $l/utils.c $l/zlib_compress.c $l/zlib_decompress.c $l/x86/cpu_features.c $l/arm/cpu_features.c
