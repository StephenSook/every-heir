# ADR 0001: iPhone export compliance

- Status: accepted, 2026-12-02
- Applies to: the iPhone app, `com.stephensookra.everyheir`, from version 1.0 build 1

## Decision

The app declares `ITSAppUsesNonExemptEncryption` = false. It ships no encryption of its own,
so App Store Connect needs no export documentation, and availability is not limited in any
country (the French exclusion applies only to standard encryption shipped outside the
operating system, and the app ships none).

## What the binary contains

From `ios/scripts/scan-binary.sh` on the archive of version 1.0 build 1:

- One Mach-O, the app executable (21,258,432 bytes). The Relate core is linked into it
  statically from `librelate_ffi.a`. It links Foundation, libobjc, libSystem, Combine,
  CoreFoundation, SwiftUI and the Swift runtime libraries, nothing else.
- No crypto or TLS library. OpenSSL, BoringSSL, rustls, ring, aws-lc, Poly1305, AES-GCM,
  ChaCha20-Poly1305, HMAC, X25519, Ed25519, webpki, native-tls and security-framework each
  count 0, in every byte of the executable and in the dSYM's 38,821 symbols.
- Random numbers only. The `rand_chacha` 0.9.0 crate runs ChaCha12 as the `rand` crate's
  thread random generator, and the one CommonCrypto import is `CCRandomGenerateBytes`. No
  encryption, hashing or trust API (`CCCrypt`, `CCHmac`, `CC_SHA*`, `SecKey*`, `SecTrust*`) is
  imported.
- The strings `hw.optional.arm.FEAT_AES` and `hw.optional.arm.FEAT_SHA256` are Rust's standard
  library asking the CPU which features it has. They are not AES or SHA code.
- No network import (`socket`, `connect`, `getaddrinfo`, the Network framework, SSL): 0. Of
  the 41 Rust crates in the executable, none is a crypto, TLS or HTTP crate, so Relate's pull
  and push over HTTP are not part of this app.

## How the scan reads the binary, and its limit

Xcode's `nm` cannot read 217 of the 502 objects in `librelate_ffi.a`: they are LLVM bitcode
from Rust 1.99.1 (LLVM 23), newer than Xcode's LLVM ("Not an int attribute"). So the scan
does not rest on the static library. It reads what shipped: every printable run in the linked
executable (macOS `strings -a` reads only Mach-O sections, so the scan reads the whole file
instead) and the symbol table of the dSYM made at archive time. A control proves the scan can
fail: the same archive with `rustls-0.23.20` appended to the executable fails it.

## Rules that follow

- Run `ios/scripts/scan-binary.sh` on every archive before it is uploaded. It exits 1 on a
  crypto or TLS library, an encryption, hashing or trust import, a network import, or a
  second Mach-O.
- Re-open this decision, before the build is uploaded, if a scan fails, or if a Relate release
  links rustls, ring, aws-lc, OpenSSL or an HTTP stack into the app, or if the app itself
  starts to use CryptoKit, CommonCrypto encryption or the network. Encryption shipped outside
  the operating system would make the French exclusion and the export answer a new decision.

## Addendum, 2026-12-02: the app computes one SHA-256

Before it opens the bundled store, the app checks the file's SHA-256 against the one
`data/MANIFEST.sha256` pins (`StoreCheck` in `ios/EveryHeirCore`). The hash is written out in
Swift, so the app imports no hashing library: no CryptoKit, and no `CC_SHA*`, which the scan
fails on. It proves the file is the store the engine committed. It encrypts nothing, keeps
nothing secret and authenticates no one, so the answer above stays `false` and the scan rules
are unchanged. Its tests compare it with Python's `hashlib` on 204 inputs (every length from 0
to 200 bytes, the two FIPS 180-4 examples and one million "a" bytes) and on the committed store.

## Addendum, 2026-12-02: build 2, and a scan that checks the hash

Build 2 adds the three screens, two OFL fonts, and the worksheet's PDF, Print and Share. The
scan now also checks what the first addendum states, so it cannot drift from the binary: it
fails if `StoreCheck` is missing from the dSYM, if a hash crate is linked (sha1, sha2, sha3,
md-5, blake2, blake3, digest), or if CryptoKit appears in the executable. On the build 2 archive:
`StoreCheck` 20 dSYM symbols, no hash crate, CryptoKit 0, every crypto and TLS pattern 0 in the
executable and the dSYM's 45,994 symbols, `CCRandomGenerateBytes` the one CommonCrypto import,
no network import, one Mach-O. The new links are Apple system frameworks for drawing, text,
printing and sharing (CoreGraphics, CoreText, CoreTransferable, UIKit) and libc++; none
encrypts. Controls: the build 1 archive fails the `StoreCheck` check, and copies of the build 2
executable with a CryptoKit path or a `sha2` crate path appended fail theirs. The answer stays
`false`.
