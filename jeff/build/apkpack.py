"""Repack an APK with replaced / added files, zipalign-style, then sign it with APK signature scheme v1
(JAR) + v2, using an RSA key + self-signed certificate (created on first use and kept).

usage: apkpack.py <in.apk> <out.apk> <keydir> <zip name>=<file> ...   (replaces, or adds when not present)

Alignment: every stored (uncompressed) entry's data starts on a 4-byte boundary (an 0xD935 extra field,
as zipalign writes it), .so files on 16 KiB. The old v1 signature files are dropped."""
import base64, datetime, hashlib, os, struct, sys, zipfile
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives.serialization import pkcs7

SIG_FILES = ('.SF', '.RSA', '.DSA', '.EC')


def load_key(keydir):
    os.makedirs(keydir, exist_ok=True)
    kp, cp = os.path.join(keydir, 'key.pem'), os.path.join(keydir, 'cert.pem')
    if not os.path.exists(kp):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'WOTU Coco mod (Jeff Scyther Grey)')])
        now = datetime.datetime(2026, 11, 25, tzinfo=datetime.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(now)
                .not_valid_after(now + datetime.timedelta(days=365 * 30)).sign(key, hashes.SHA256()))
        open(kp, 'wb').write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                               serialization.NoEncryption()))
        open(cp, 'wb').write(cert.public_bytes(serialization.Encoding.PEM))
    key = serialization.load_pem_private_key(open(kp, 'rb').read(), None)
    cert = x509.load_pem_x509_certificate(open(cp, 'rb').read())
    return key, cert


def wrap72(line):
    """JAR manifest lines: at most 72 bytes, continued with a leading space."""
    b = line.encode()
    out = [b[:72]]
    b = b[72:]
    while b:
        out.append(b' ' + b[:71]); b = b[71:]
    return b'\r\n'.join(out) + b'\r\n'


def write_aligned(entries, out_apk):
    """entries: [(ZipInfo-like (name, date_time, compress_type, external_attr), bytes)]"""
    with zipfile.ZipFile(out_apk, 'w', allowZip64=False) as z:
        for name, dt, ct, attr, data in entries:
            zi = zipfile.ZipInfo(name, dt)
            zi.compress_type = ct
            zi.external_attr = attr
            if ct == zipfile.ZIP_STORED:
                align = 16384 if name.endswith('.so') else 4
                pos = z.fp.tell() + 30 + len(name.encode())
                pad = (-(pos + 6)) % align
                zi.extra = struct.pack('<HHH', 0xD935, 2 + pad, align) + b'\0' * pad
            z.writestr(zi, data)


def v1_sign(entries, key, cert):
    """-> the three META-INF entries' data (MANIFEST.MF, CERT.SF, CERT.RSA)."""
    man = [wrap72('Manifest-Version: 1.0'), wrap72('Created-By: 1.0 (WOTU Coco mod)'), b'\r\n']
    sf_entries = []
    for name, dt, ct, attr, data in entries:
        sec = wrap72('Name: ' + name) + wrap72('SHA-256-Digest: ' + base64.b64encode(hashlib.sha256(data).digest()).decode()) + b'\r\n'
        man.append(sec)
        sf_entries.append(wrap72('Name: ' + name) + wrap72('SHA-256-Digest: ' + base64.b64encode(hashlib.sha256(sec).digest()).decode()) + b'\r\n')
    mf = b''.join(man)
    main = man[0] + man[1] + man[2]
    sf = (wrap72('Signature-Version: 1.0') + wrap72('Created-By: 1.0 (WOTU Coco mod)')
          + wrap72('SHA-256-Digest-Manifest: ' + base64.b64encode(hashlib.sha256(mf).digest()).decode())
          + wrap72('SHA-256-Digest-Manifest-Main-Attributes: ' + base64.b64encode(hashlib.sha256(main).digest()).decode())
          + wrap72('X-Android-APK-Signed: 2') + b'\r\n' + b''.join(sf_entries))
    rsa_ = (pkcs7.PKCS7SignatureBuilder().set_data(sf).add_signer(cert, key, hashes.SHA256())
            .sign(serialization.Encoding.DER, [pkcs7.PKCS7Options.DetachedSignature, pkcs7.PKCS7Options.NoAttributes]))
    return mf, sf, rsa_


def lp(b): return struct.pack('<I', len(b)) + b


def eocd_find(d):
    i = d.rfind(b'PK\x05\x06')
    assert i >= 0 and i >= len(d) - 22 - 65535
    return i


def v2_sign(apk, key, cert):
    d = open(apk, 'rb').read()
    e = eocd_find(d)
    cd_off, = struct.unpack_from('<I', d, e + 16)
    cd_size, = struct.unpack_from('<I', d, e + 12)
    assert cd_off + cd_size == e
    s1, s3, s4 = d[:cd_off], d[cd_off:e], bytearray(d[e:])
    def chunks(b):
        return [b[i:i + 1048576] for i in range(0, len(b), 1048576)]
    cs = [c for part in (s1, s3, bytes(s4)) for c in chunks(part)]   # (s4 with the CD offset as it is now)
    dg = b''.join(hashlib.sha256(b'\xa5' + struct.pack('<I', len(c)) + c).digest() for c in cs)
    top = hashlib.sha256(b'\x5a' + struct.pack('<I', len(cs)) + dg).digest()
    ALG = 0x0103                                                  # RSASSA-PKCS1-v1_5 with SHA2-256
    certder = cert.public_bytes(serialization.Encoding.DER)
    signed = lp(lp(struct.pack('<I', ALG) + lp(top))) + lp(lp(certder)) + lp(b'')
    sig = key.sign(signed, padding.PKCS1v15(), hashes.SHA256())
    pub = key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    signer = lp(signed) + lp(lp(struct.pack('<I', ALG) + lp(sig))) + lp(pub)
    value = lp(lp(signer))
    pair = struct.pack('<QI', 4 + len(value), 0x7109871a) + value
    size = len(pair) + 8 + 16
    block = struct.pack('<Q', size) + pair + struct.pack('<Q', size) + b'APK Sig Block 42'
    struct.pack_into('<I', s4, 16, cd_off + len(block))
    open(apk, 'wb').write(s1 + block + s3 + bytes(s4))
    return top


def main():
    src, out, keydir = sys.argv[1:4]
    repl = dict(a.split('=', 1) for a in sys.argv[4:])
    key, cert = load_key(keydir)
    zin = zipfile.ZipFile(src)
    entries, seen = [], set()
    for info in zin.infolist():
        n = info.filename
        if n.startswith('META-INF/') and (n.endswith(SIG_FILES) or n == 'META-INF/MANIFEST.MF'):
            continue
        if n in repl and repl[n] == "":
            seen.add(n)
            continue
        data = open(repl[n], 'rb').read() if n in repl else zin.read(n)
        entries.append((n, info.date_time, info.compress_type, info.external_attr, data)); seen.add(n)
    for n, f in repl.items():
        if n not in seen:
            entries.append((n, (2026, 11, 25, 0, 0, 0), zipfile.ZIP_STORED, 0, open(f, 'rb').read()))
    mf, sf, rs = v1_sign(entries, key, cert)
    dt = (2026, 11, 25, 0, 0, 0)
    # the signature files go first, where JarInputStream (streaming readers) expects the manifest
    entries = [('META-INF/MANIFEST.MF', dt, zipfile.ZIP_DEFLATED, 0, mf), ('META-INF/CERT.SF', dt, zipfile.ZIP_DEFLATED, 0, sf),
               ('META-INF/CERT.RSA', dt, zipfile.ZIP_DEFLATED, 0, rs)] + entries
    write_aligned(entries, out)
    v2_sign(out, key, cert)
    print('signed', out, len(entries), 'entries; cert sha256', hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest())


if __name__ == '__main__':
    main()
