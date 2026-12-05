# Zig 0.15.1 UTCTime certificate patch

One-line patch to the Zig 0.15.1 standard library. Applied 2026-11-26 on
Keenan's machine; without it, every std-TLS certificate verification through
the sandbox egress proxy failed.

## What it patches

File: `lib/std/crypto/Certificate.zig`, function `parseTime`, the
`.utc_time` branch (line 579 in the public 0.15.1 release).

Pristine 0.15.1:

```zig
.year = @as(u16, 2000) + try parseTimeDigits(bytes[0..2], 0, 99),
```

Patched:

```zig
.year = @as(u16, if (bytes[0] >= '5') @as(u16, 1900) else @as(u16, 2000)) + try parseTimeDigits(bytes[0..2], 0, 99),
```

That is the entire patch. Verified by diffing the patched file against the
pristine 0.15.1 file from the ziglang/zig repo (tag `0.15.1`): exactly one
line differs.

## Why

X.509 UTCTime encodes the year as two digits, `YY`. RFC 5280 §4.1.2.5.1
says `YY` from 50 to 99 means 19YY, and 00 to 49 means 20YY. Zig 0.15.1's
`parseTime` ignores that rule and maps every `YY` to `2000 + YY`.

The sandbox egress proxy MITMs TLS with its own CA, and that CA issues leaf
certificates with a notBefore in **1975** (UTCTime). Under the pristine
stdlib, 1975 parses as **2075**, so every certificate looks not-yet-valid
and verification fails with `CertificateNotYetValid`. Measured at the time:
Zig read epoch 3313526400 for a date openssl reads as 1975-01-01. With the
patch, full verification (system bundle plus explicit host) passes through
the proxy.

## How to use it

Start from the public download: the official `zig-x86_64-linux-0.15.1`
tarball from ziglang.org (any mirror of the same release works; the patch
is against the release's `lib/std/crypto/Certificate.zig`).

Apply with `patch`, from the top of the extracted toolchain directory
(the directory that contains `lib/` and the `zig` binary):

```sh
cd zig-x86_64-linux-0.15.1
patch -p1 < /path/to/Certificate.zig.patch
```

Or make the one-line edit by hand: open `lib/std/crypto/Certificate.zig`,
find the `.utc_time` branch of `parseTime` (search for `parseTimeDigits(bytes[0..2], 0, 99)`),
and replace the `.year` line with the patched line above.

Verify:

```sh
grep -n "bytes\[0\] >= '5'" lib/std/crypto/Certificate.zig
```

It should print line 579 with the patched expression.

## Notes

- The patch edits the standard library in place, so it is lost whenever
  the toolchain is restored, reinstalled, or replaced. Re-apply it after
  any toolchain restore. If TLS through the proxy ever fails
  `CertificateNotYetValid` again, check this patch first.
- Never run `zig` with the working directory inside the std tree; it
  errors with "import of file outside module path".
- Scope: this fixes UTCTime years only. GeneralizedTime parsing in the
  same function was already correct and is untouched.
