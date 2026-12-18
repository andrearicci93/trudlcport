# Third-party code in TruPhotoMode

| File | What | Source | Licence |
|---|---|---|---|
| `stb_image_write.h` | PNG encoder (v1.19), compiled into `TruPhotoMode.cpp` with `STBI_WRITE_NO_STDIO` | https://github.com/nothings/stb, file `stb_image_write.h` at commit `6b5799bae8a1fe3792691ef4b72ae26434c3e799` | dual: MIT or public domain (Unlicense), the licence text is at the end of the file; MIT is compatible with the plugin's MIT licence |

The file is unchanged: SHA-256 `5d89edc8bffd848f3e138b2a1dbec67aadbed591894bde16ade7c83dc233af9b`. To update it, take
the file at a newer commit, record the commit and the hash here, and run `extras/photomode/test/capture_png.cmd`.
