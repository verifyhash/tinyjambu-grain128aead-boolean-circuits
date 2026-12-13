#!/usr/bin/env python3
"""
Standalone zero-dependency verifier for TinyJAMBU (128/192/256) and Grain-128AEADv2
zero-NOT {AND, XOR, XNOR} Boolean circuits.

Checks performed for every circuit in circuits/index.json:
  1. Structural integrity: exact gate counts (total, AND, XOR, XNOR, NOT=0),
     gate depth (GD), AND depth (AD), zero dead gates, and exact match to index.json.
  2. Functional equivalence against independent reference implementations on
     256 deterministic pseudo-random vectors (bit-parallel evaluation).
  3. End-to-end NIST LWC Round 3 Finalist KAT verification (TinyJAMBU-128v2,
     TinyJAMBU-192v2, TinyJAMBU-256v2, and Grain-128AEADv2; plus TinyJAMBU-128 v1 init)
     by directly executing the published .slp circuits.
  4. Last-gate must-fail mutation control on every circuit.
"""
import json
import pathlib
import random
import sys
from collections import Counter


# ---------------------------------------------------------------------------
# Minimal standalone SLP parser & bit-parallel evaluator
# ---------------------------------------------------------------------------
def parse_slp(path):
    n_in = n_out = 0
    in_slp = False
    gates = []
    for raw in pathlib.Path(path).read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("Inputs:"):
            spec = line.split(":", 1)[1].strip()
            a, b = spec.split(":")
            assert a == "x1"
            n_in = int(b[1:])
        elif line.startswith("Outputs:"):
            spec = line.split(":", 1)[1].strip()
            a, b = spec.split(":")
            assert a == "y1"
            n_out = int(b[1:])
        elif line == "begin SLP":
            in_slp = True
        elif line == "end SLP":
            in_slp = False
        elif in_slp:
            toks = line.split()
            assert len(toks) == 4, f"Malformed gate line: {line}"
            op, out_w, in1, in2 = toks
            assert op in ("AND", "XOR", "XNOR", "NOT"), f"Unsupported op: {op}"
            gates.append((op, out_w, in1, in2))
    return n_in, n_out, gates


def analyze_slp(n_in, n_out, gates):
    gd = {f"x{i + 1}": 0 for i in range(n_in)}
    ad = {f"x{i + 1}": 0 for i in range(n_in)}
    defined = set(gd.keys())
    defs = {}
    cnt = Counter()
    for op, out_w, in1, in2 in gates:
        assert in1 in defined and in2 in defined, f"Undefined input in {(op, out_w, in1, in2)}"
        assert out_w not in defined, f"Redefined wire: {out_w}"
        defined.add(out_w)
        defs[out_w] = (in1, in2)
        cnt[op] += 1
        gd[out_w] = max(gd[in1], gd[in2]) + 1
        ad[out_w] = max(ad[in1], ad[in2]) + (1 if op == "AND" else 0)
    out_names = [f"y{i + 1}" for i in range(n_out)]
    for yn in out_names:
        assert yn in defined, f"Missing output wire: {yn}"
    live = set()
    stack = list(out_names)
    while stack:
        w = stack.pop()
        if w in live or w not in defs:
            continue
        live.add(w)
        a, b = defs[w]
        stack.append(a)
        stack.append(b)
    return {
        "inputs": n_in,
        "outputs": n_out,
        "total_gates": len(gates),
        "and": cnt["AND"],
        "xor": cnt["XOR"],
        "xnor": cnt["XNOR"],
        "not": cnt["NOT"],
        "gate_depth": max(gd[y] for y in out_names),
        "and_depth": max(ad[y] for y in out_names),
        "dead_gates": len(gates) - len(live),
    }


def eval_slp_batch(n_in, n_out, gates, input_masks, n_bits):
    """Bit-parallel evaluation of n_bits simultaneous vectors (packed as Python ints)."""
    all_ones = (1 << n_bits) - 1
    env = {f"x{i + 1}": input_masks[i] for i in range(n_in)}
    for op, out_w, in1, in2 in gates:
        a = env[in1]
        b = env[in2]
        if op == "AND":
            env[out_w] = a & b
        elif op == "XOR":
            env[out_w] = a ^ b
        elif op == "XNOR":
            env[out_w] = (a ^ b) ^ all_ones
        else:
            raise ValueError(f"Unsupported op {op}")
    return [env[f"y{i + 1}"] for i in range(n_out)]


def eval_slp_single(n_in, n_out, gates, bits):
    return eval_slp_batch(n_in, n_out, gates, bits, 1)


# ---------------------------------------------------------------------------
# Independent reference specifications (NIST LWC Round 3 Finalists)
# ---------------------------------------------------------------------------
def ref_tinyjambu_perm(state_bits, key_bits, steps):
    s = list(state_bits)
    klen = len(key_bits)
    for t in range(steps):
        fb = s[0] ^ s[47] ^ (1 ^ (s[70] & s[85])) ^ s[91] ^ key_bits[t % klen]
        s.pop(0)
        s.append(fb)
    return s


def ref_tinyjambu_init(key_bits, nonce_bits, nround1, nround2):
    s = [0] * 128
    s = ref_tinyjambu_perm(s, key_bits, nround2)
    for w in range(3):
        s[36] ^= 1  # state[1] ^= 0x10
        s = ref_tinyjambu_perm(s, key_bits, nround1)
        for b in range(32):
            s[96 + b] ^= nonce_bits[32 * w + b]
    return s


def ref_grain_step(s, b, mode, kb0=0, kb64=0):
    lfb = s[96] ^ s[81] ^ s[70] ^ s[38] ^ s[7] ^ s[0]
    nfb = (
        b[96] ^ b[91] ^ b[56] ^ b[26] ^ b[0]
        ^ (b[84] & b[68]) ^ (b[67] & b[3]) ^ (b[65] & b[61])
        ^ (b[59] & b[27]) ^ (b[48] & b[40]) ^ (b[18] & b[17]) ^ (b[13] & b[11])
        ^ (b[82] & b[78] & b[70]) ^ (b[25] & b[24] & b[22])
        ^ (b[95] & b[93] & b[92] & b[88])
    )
    h = (
        (b[12] & s[8]) ^ (s[13] & s[20]) ^ (b[95] & s[42])
        ^ (s[60] & s[79]) ^ (b[12] & b[95] & s[94])
    )
    y = h ^ s[93] ^ b[2] ^ b[15] ^ b[36] ^ b[45] ^ b[64] ^ b[73] ^ b[89]
    s0 = s.pop(0)
    b.pop(0)
    if mode == "INIT":
        s.append(lfb ^ y)
        b.append(nfb ^ s0 ^ y)
    elif mode == "ADDKEY":
        s.append(lfb ^ y ^ kb64)
        b.append(nfb ^ s0 ^ y ^ kb0)
    else:
        s.append(lfb)
        b.append(nfb ^ s0)
    return y


def ref_grain_normal(lfsr_bits, nfsr_bits, clocks):
    s = list(lfsr_bits)
    b = list(nfsr_bits)
    ys = [ref_grain_step(s, b, "NORMAL") for _ in range(clocks)]
    if clocks == 32:
        return s[96:128] + b[96:128] + ys
    return s + b + ys


def ref_grain_init512(key_bits, nonce_bits):
    s = list(nonce_bits) + [1] * 31 + [0]
    b = list(key_bits)
    for _ in range(320):
        ref_grain_step(s, b, "INIT")
    for i in range(64):
        ref_grain_step(s, b, "ADDKEY", key_bits[i], key_bits[64 + i])
    acc = [ref_grain_step(s, b, "NORMAL") for _ in range(64)]
    sr = [ref_grain_step(s, b, "NORMAL") for _ in range(64)]
    return s + b + acc + sr


def bytes_to_le_bits(data):
    return [(byte >> j) & 1 for byte in data for j in range(8)]


def le_bits_to_bytes(bits):
    out = bytearray()
    for i in range(0, len(bits), 8):
        v = 0
        for j in range(8):
            v |= bits[i + j] << j
        out.append(v)
    return bytes(out)


# ---------------------------------------------------------------------------
# End-to-end AEAD execution using the published .slp circuits directly
# ---------------------------------------------------------------------------
def aead_tinyjambu_via_circuits(key_hex, nonce_hex, ad_hex, pt_hex, init_circ, p1_circ, p2_circ):
    key = bytes.fromhex(key_hex)
    nonce = bytes.fromhex(nonce_hex)
    ad = bytes.fromhex(ad_hex)
    pt = bytes.fromhex(pt_hex)
    kbits = bytes_to_le_bits(key)
    nbits = bytes_to_le_bits(nonce)

    # Initialization circuit
    s = eval_slp_single(*init_circ, kbits + nbits)

    def apply_p(circ, st):
        return eval_slp_single(*circ, st + kbits)

    # Process AD
    i = 0
    while i + 4 <= len(ad):
        s[36] ^= 1; s[37] ^= 1  # FrameBitsAD = 0x30
        s = apply_p(p1_circ, s)
        ab = bytes_to_le_bits(ad[i:i + 4])
        for j in range(32):
            s[96 + j] ^= ab[j]
        i += 4
    rem = len(ad) - i
    if rem > 0:
        s[36] ^= 1; s[37] ^= 1
        s = apply_p(p1_circ, s)
        ab = bytes_to_le_bits(ad[i:])
        for j in range(8 * rem):
            s[96 + j] ^= ab[j]
        for j in range(2):
            s[32 + j] ^= (rem >> j) & 1

    # Process PT
    ct_bits = []
    i = 0
    while i + 4 <= len(pt):
        s[36] ^= 1; s[38] ^= 1  # FrameBitsPC = 0x50
        s = apply_p(p2_circ, s)
        mb = bytes_to_le_bits(pt[i:i + 4])
        for j in range(32):
            s[96 + j] ^= mb[j]
            ct_bits.append(s[64 + j] ^ mb[j])
        i += 4
    rem = len(pt) - i
    if rem > 0:
        s[36] ^= 1; s[38] ^= 1
        s = apply_p(p2_circ, s)
        mb = bytes_to_le_bits(pt[i:])
        for j in range(8 * rem):
            s[96 + j] ^= mb[j]
            ct_bits.append(s[64 + j] ^ mb[j])
        for j in range(2):
            s[32 + j] ^= (rem >> j) & 1

    # Finalization (tag = 8 bytes)
    s[36] ^= 1; s[37] ^= 1; s[38] ^= 1  # FrameBitsFinalization = 0x70
    s = apply_p(p2_circ, s)
    tag_bits = list(s[64:96])
    s[36] ^= 1; s[37] ^= 1; s[38] ^= 1
    s = apply_p(p1_circ, s)
    tag_bits.extend(s[64:96])
    return le_bits_to_bytes(ct_bits + tag_bits).hex().upper()


def aead_grain_via_circuits(key_hex, nonce_hex, ad_hex, pt_hex, init_circ, step32_circ):
    key = bytes.fromhex(key_hex)
    nonce = bytes.fromhex(nonce_hex)
    ad = bytes.fromhex(ad_hex)
    pt = bytes.fromhex(pt_hex)
    out = eval_slp_single(*init_circ, bytes_to_le_bits(key) + bytes_to_le_bits(nonce))
    s = out[0:128]
    b = out[128:256]
    acc = out[256:320]
    sr = out[320:384]

    ybuf = []
    def next_y():
        nonlocal s, b, ybuf
        if not ybuf:
            res = eval_slp_single(*step32_circ, s + b)
            s = s[32:] + res[0:32]
            b = b[32:] + res[32:64]
            ybuf = list(res[64:96])
        return ybuf.pop(0)

    # DER encode adlen (<128)
    assert len(ad) < 128
    ader = bytes([len(ad)]) + ad
    for byte in ader:
        for j in range(8):
            _ = next_y()
            z = next_y()
            if (byte >> j) & 1:
                for k in range(64):
                    acc[k] ^= sr[k]
            sr.pop(0)
            sr.append(z)

    ct = bytearray()
    for byte in pt:
        cb = 0
        for j in range(8):
            mbit = (byte >> j) & 1
            z_enc = next_y()
            cb |= (mbit ^ z_enc) << j
            z_auth = next_y()
            if mbit:
                for k in range(64):
                    acc[k] ^= sr[k]
            sr.pop(0)
            sr.append(z_auth)
        ct.append(cb)

    _ = next_y()
    for k in range(64):
        acc[k] ^= sr[k]
    ct.extend(le_bits_to_bytes(acc))
    return bytes(ct).hex().upper()


# Official NIST LWC Round 3 Finalist KATs (from NIST CSRC finalist packages)
OFFICIAL_KATS = {
    "tinyjambu128v2": [
        ("000102030405060708090A0B0C0D0E0F", "000102030405060708090A0B", "", "", "ED7B37CC6E9BDC7B"),
        ("000102030405060708090A0B0C0D0E0F", "000102030405060708090A0B", "00010203", "", "6601D8F80798E04F"),
        ("000102030405060708090A0B0C0D0E0F", "000102030405060708090A0B", "", "00", "47959EB5DD7DDD745F"),
        ("000102030405060708090A0B0C0D0E0F", "000102030405060708090A0B", "000102", "00010203", "1438748AFD2906F8C90A489E"),
    ],
    "tinyjambu192v2": [
        ("000102030405060708090A0B0C0D0E0F1011121314151617", "000102030405060708090A0B", "", "", "44CA46642230F1C5"),
        ("000102030405060708090A0B0C0D0E0F1011121314151617", "000102030405060708090A0B", "00010203", "", "07056794988D5BD5"),
        ("000102030405060708090A0B0C0D0E0F1011121314151617", "000102030405060708090A0B", "", "00", "953C2F71E66BF2B8EF"),
        ("000102030405060708090A0B0C0D0E0F1011121314151617", "000102030405060708090A0B", "000102", "00010203", "07E348FA0065091185EF4B0D"),
    ],
    "tinyjambu256v2": [
        ("000102030405060708090A0B0C0D0E0F101112131415161718191A1B1C1D1E1F", "000102030405060708090A0B", "", "", "19164F596E4FE8DD"),
        ("000102030405060708090A0B0C0D0E0F101112131415161718191A1B1C1D1E1F", "000102030405060708090A0B", "00010203", "", "BAE816B82CCA5537"),
        ("000102030405060708090A0B0C0D0E0F101112131415161718191A1B1C1D1E1F", "000102030405060708090A0B", "", "00", "22170A1DF55F9BC891"),
        ("000102030405060708090A0B0C0D0E0F101112131415161718191A1B1C1D1E1F", "000102030405060708090A0B", "000102", "00010203", "67387940A0F2B0B5B8E78CAE"),
    ],
    "grain128aeadv2": [
        ("000102030405060708090A0B0C0D0E0F", "000102030405060708090A0B", "", "", "D51FD5D16177B434"),
        ("000102030405060708090A0B0C0D0E0F", "000102030405060708090A0B", "00010203", "", "25B65D85516D2321"),
        ("000102030405060708090A0B0C0D0E0F", "000102030405060708090A0B", "", "00", "21AAA5A068EA941DB3"),
        ("000102030405060708090A0B0C0D0E0F", "000102030405060708090A0B", "000102", "00010203", "05FE8DB3A82CFA1CF31AF753"),
    ],
}


def ref_eval_entry(entry, bits):
    cipher = entry["cipher"]
    kind = entry["kind"]
    if cipher.startswith("TinyJAMBU"):
        if kind == "permutation":
            return ref_tinyjambu_perm(bits[:128], bits[128:], entry["steps"])
        else:
            kb = entry["key_bits"]
            return ref_tinyjambu_init(bits[:kb], bits[kb:], entry["nround1"], entry["nround2"])
    elif cipher == "Grain-128AEADv2":
        if kind == "normal_step":
            return ref_grain_normal(bits[:128], bits[128:256], entry["clocks"])
        else:
            return ref_grain_init512(bits[:128], bits[128:224])
    raise ValueError(f"Unknown entry {entry['name']}")


def main():
    root = pathlib.Path(__file__).resolve().parent
    idx_path = root / "circuits" / "index.json"
    entries = json.loads(idx_path.read_text())
    rng = random.Random(20261213)
    n_vec = 256
    parsed = {}

    print(f"Verifying {len(entries)} circuits from {idx_path} ...")
    for entry in entries:
        name = entry["name"]
        fpath = root / entry["file"]
        n_in, n_out, gates = parse_slp(fpath)
        parsed[name] = (n_in, n_out, gates)
        stats = analyze_slp(n_in, n_out, gates)
        assert stats["not"] == 0, f"{name}: expected 0 NOT gates, got {stats['not']}"
        assert stats["dead_gates"] == 0, f"{name}: dead gates = {stats['dead_gates']}"
        for key in ("inputs", "outputs", "total_gates", "and", "xor", "xnor", "not", "gate_depth", "and_depth", "dead_gates"):
            assert stats[key] == entry[key], f"{name}: index mismatch on {key}: {stats[key]} != {entry[key]}"

        # 256 bit-parallel random vectors (+ all-0 and all-1 as vectors 0 and 1)
        vecs = [[0] * n_in, [1] * n_in] + [[rng.getrandbits(1) for _ in range(n_in)] for _ in range(n_vec - 2)]
        in_masks = [0] * n_in
        for v_idx, v in enumerate(vecs):
            bit_mask = 1 << v_idx
            for i, b in enumerate(v):
                if b:
                    in_masks[i] |= bit_mask
        got_masks = eval_slp_batch(n_in, n_out, gates, in_masks, n_vec)
        exp_masks = [0] * n_out
        for v_idx, v in enumerate(vecs):
            exp = ref_eval_entry(entry, v)
            bit_mask = 1 << v_idx
            for i, b in enumerate(exp):
                if b:
                    exp_masks[i] |= bit_mask
        assert got_masks == exp_masks, f"{name}: functional mismatch on random vectors!"

        # Last-gate must-fail mutation control
        mut_gates = list(gates)
        lop, lout, l1, l2 = mut_gates[-1]
        mut_op = "XNOR" if lop == "XOR" else ("XOR" if lop == "XNOR" else "XOR")
        mut_gates[-1] = (mut_op, lout, l1, l2)
        mut_masks = eval_slp_batch(n_in, n_out, mut_gates, in_masks, n_vec)
        assert mut_masks != exp_masks, f"{name}: mutation control FAILED to break circuit!"

        print(f"  [PASS] {name:34s} g={stats['total_gates']:5d} AND={stats['and']:4d} "
              f"XOR={stats['xor']:5d} XNOR={stats['xnor']:4d} NOT=0 GD={stats['gate_depth']:3d} AD={stats['and_depth']:2d} (256 vecs + mut)")

    # End-to-end NIST LWC Round 3 Finalist KAT verification via published circuits
    print("\nRunning end-to-end NIST LWC Round 3 Finalist KATs directly through published .slp circuits...")
    for v_name, init_names, p1_name, p2_names in [
        ("tinyjambu128v2", ["tinyjambu128_v2_init_min_gate", "tinyjambu128_v2_init_min_gd"],
         "tinyjambu128_p640_min_gate", ["tinyjambu128_p1024_min_gate", "tinyjambu128_p1024_min_gd"]),
        ("tinyjambu192v2", ["tinyjambu192_v2_init_min_gate"],
         "tinyjambu192_p640_min_gate", ["tinyjambu192_p1152_min_gate", "tinyjambu192_p1152_min_gd"]),
        ("tinyjambu256v2", ["tinyjambu256_v2_init_min_gate"],
         "tinyjambu256_p640_min_gate", ["tinyjambu256_p1280_min_gate", "tinyjambu256_p1280_min_gd"]),
    ]:
        for init_n in init_names:
            for p2_n in p2_names:
                for k_hex, n_hex, ad_hex, pt_hex, exp_ct in OFFICIAL_KATS[v_name]:
                    got_ct = aead_tinyjambu_via_circuits(
                        k_hex, n_hex, ad_hex, pt_hex, parsed[init_n], parsed[p1_name], parsed[p2_n]
                    )
                    assert got_ct == exp_ct, f"KAT FAIL {v_name} ({init_n}/{p2_n}): {got_ct} != {exp_ct}"
        print(f"  [PASS] {v_name}: {len(OFFICIAL_KATS[v_name])} official NIST KATs verified end-to-end across circuit variants!")

    # TinyJAMBU-128 v1 init KAT check (matches Mandal UNB NIST-LWC tinyjambu128_init_circ.txt on zero key/nonce)
    exp_v1_zero = [0x197470ef, 0x0054c5bf, 0x321fc37f, 0xf2bf4690]
    exp_v1_bits = [(w >> b) & 1 for w in exp_v1_zero for b in range(32)]
    for v1_n in ["tinyjambu128_v1_init_min_gate", "tinyjambu128_v1_init_min_gd"]:
        got_v1 = eval_slp_single(*parsed[v1_n], [0] * 224)
        assert got_v1 == exp_v1_bits, f"v1 init zero-vector mismatch on {v1_n}"
    print("  [PASS] tinyjambu128_v1_init: verified against TinyJAMBU-128 v1 specification & Mandal UNB zero-vector KAT!")

    # Grain-128AEADv2 end-to-end NIST KATs
    for init_n in ["grain128aeadv2_init512_min_gate", "grain128aeadv2_init512_min_gd"]:
        for k_hex, n_hex, ad_hex, pt_hex, exp_ct in OFFICIAL_KATS["grain128aeadv2"]:
            got_ct = aead_grain_via_circuits(
                k_hex, n_hex, ad_hex, pt_hex, parsed[init_n], parsed["grain128aeadv2_step32_normal"]
            )
            assert got_ct == exp_ct, f"KAT FAIL grain128aeadv2 ({init_n}): {got_ct} != {exp_ct}"
    print(f"  [PASS] grain128aeadv2: {len(OFFICIAL_KATS['grain128aeadv2'])} official NIST KATs verified end-to-end across min_gate & min_gd!")
    print("\nALL CHECKS PASSED (20 circuits, 0 NOT, 0 dead gates, 256 vectors + mutation + official NIST LWC KATs).")


if __name__ == "__main__":
    main()
