/// The check the app runs before it opens a bundled store: the file's SHA-256 must equal the
/// one data/MANIFEST.sha256 pins for its path (data/every-heir.rl, or data/rules-only.rl for a
/// family a person enters). It proves the file is the store the engine built and committed. It
/// encrypts nothing.
///
/// SHA-256 (FIPS 180-4) is written out here so the app imports no hashing or crypto library:
/// the export-compliance scan (ios/scripts/scan-binary.sh) fails on a CommonCrypto hashing
/// import, and docs/adr/0001-ios-export-compliance.md records why this hash does not change the
/// app's answer.
public enum StoreCheck {
    /// The path the manifest names the bundled store by.
    public static let storePath = "data/every-heir.rl"

    /// The path the manifest names the rules-only store by: the rules and no family, the store a
    /// person's own family is entered into.
    public static let rulesOnlyPath = "data/rules-only.rl"

    /// The manifest's lines as path to SHA-256, in the `sha256sum` format the engine writes
    /// (64 lowercase hex digits, two spaces, the path). Nil if any non-empty line is not in it,
    /// or a path is named twice.
    public static func manifest(_ text: String) -> [String: String]? {
        var out: [String: String] = [:]
        for line in text.split(separator: "\n", omittingEmptySubsequences: true) {
            let parts = line.split(separator: " ", maxSplits: 2, omittingEmptySubsequences: false)
            guard parts.count == 3, parts[1].isEmpty, isDigest(parts[0]), !parts[2].isEmpty,
                out[String(parts[2])] == nil
            else { return nil }
            out[String(parts[2])] = String(parts[0])
        }
        return out
    }

    /// Nil when the bytes are the store the manifest pins for `path`; otherwise why they are not.
    public static func verify(_ bytes: [UInt8], manifest text: String, path: String = storePath) -> Reason? {
        guard let pinned = manifest(text) else {
            return Reason("store_not_verified", "the store's manifest could not be read")
        }
        guard let want = pinned[path] else {
            return Reason("store_not_verified", "the manifest does not name \(path)")
        }
        let got = sha256Hex(bytes)
        guard got == want else {
            return Reason(
                "store_not_verified",
                "the bundled store's SHA-256 is \(got), and the manifest pins \(want)")
        }
        return nil
    }

    private static func isDigest(_ s: Substring) -> Bool {
        s.utf8.count == 64 && s.utf8.allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
    }

    // MARK: - SHA-256

    public static func sha256Hex(_ message: [UInt8]) -> String {
        let digits = Array("0123456789abcdef".utf8)
        var out: [UInt8] = []
        out.reserveCapacity(64)
        for byte in sha256(message) {
            out.append(digits[Int(byte >> 4)])
            out.append(digits[Int(byte & 0x0f)])
        }
        return String(decoding: out, as: UTF8.self)
    }

    public static func sha256(_ message: [UInt8]) -> [UInt8] {
        var h = initial
        var block = [UInt32](repeating: 0, count: 64)
        var padded = message
        padded.append(0x80)
        while padded.count % 64 != 56 { padded.append(0) }
        let bits = UInt64(message.count) &* 8
        for shift in stride(from: 56, through: 0, by: -8) {
            padded.append(UInt8(truncatingIfNeeded: bits >> UInt64(shift)))
        }
        var start = 0
        while start < padded.count {
            for i in 0..<16 {
                let j = start + i * 4
                block[i] =
                    UInt32(padded[j]) << 24 | UInt32(padded[j + 1]) << 16
                    | UInt32(padded[j + 2]) << 8 | UInt32(padded[j + 3])
            }
            for i in 16..<64 {
                let a = block[i - 15]
                let b = block[i - 2]
                let s0 = rotr(a, 7) ^ rotr(a, 18) ^ (a >> 3)
                let s1 = rotr(b, 17) ^ rotr(b, 19) ^ (b >> 10)
                block[i] = block[i - 16] &+ s0 &+ block[i - 7] &+ s1
            }
            var a = h[0]
            var b = h[1]
            var c = h[2]
            var d = h[3]
            var e = h[4]
            var f = h[5]
            var g = h[6]
            var hh = h[7]
            for i in 0..<64 {
                let t1 = hh &+ (rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25)) &+ ((e & f) ^ (~e & g))
                    &+ rounds[i] &+ block[i]
                let t2 = (rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22)) &+ ((a & b) ^ (a & c) ^ (b & c))
                hh = g
                g = f
                f = e
                e = d &+ t1
                d = c
                c = b
                b = a
                a = t1 &+ t2
            }
            h[0] = h[0] &+ a
            h[1] = h[1] &+ b
            h[2] = h[2] &+ c
            h[3] = h[3] &+ d
            h[4] = h[4] &+ e
            h[5] = h[5] &+ f
            h[6] = h[6] &+ g
            h[7] = h[7] &+ hh
            start += 64
        }
        return h.flatMap { word in
            [UInt8(word >> 24), UInt8((word >> 16) & 0xff), UInt8((word >> 8) & 0xff), UInt8(word & 0xff)]
        }
    }

    private static func rotr(_ x: UInt32, _ n: UInt32) -> UInt32 { (x >> n) | (x << (32 - n)) }

    /// The first 32 bits of the fractional parts of the square roots of the first 8 primes.
    private static let initial: [UInt32] = [
0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
    ]

    /// The first 32 bits of the fractional parts of the cube roots of the first 64 primes.
    private static let rounds: [UInt32] = [
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
        0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
        0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
        0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
        0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
        0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
        0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
        0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
    ]
}
