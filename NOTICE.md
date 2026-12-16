# Notices

Tandem is built on **Freefall** (https://github.com/walidboulanouar/freefall).

```
MIT License
Copyright (c) 2026 Freefall contributors
```

The full MIT text is in [LICENSES/Freefall-MIT.txt](LICENSES/Freefall-MIT.txt). It must ship with
every build (installer, zip or MSI) and be shown on the app's About screen.

Other components bundled in a build keep their own licenses and their texts must ship too:

| Component | License | Where |
|---|---|---|
| Rust crates of the Windows client | MIT / Apache-2.0 (keep NOTICE files) | generate with `cargo about generate` in `clients/` |
| Python packages of the brain | various (MIT, BSD, Apache-2.0) | generate with `pip-licenses --with-license-file` |
| CPython runtime (Windows build) | Python Software Foundation License | python.org embeddable zip |
| NVIDIA Parakeet speech model (if offered) | CC BY 4.0, credit NVIDIA | model card |
| Whisper (if offered) | MIT | openai/whisper |

"Claude" and "Claude Code" are Anthropic trademarks, used here only to say that Tandem works with
the user's own Claude Code install.
