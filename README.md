# TinyJAMBU (128/192/256) & Grain-128AEADv2 Zero-NOT Boolean Circuits

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25145267.svg)](https://doi.org/10.5281/zenodo.25145267)

Explicit zero-`NOT` straight-line Boolean circuits over the two-input basis `{AND, XOR, XNOR}` for two NIST Lightweight Cryptography (LWC) Round 3 Finalist families:

1. **TinyJAMBU (Version 2 Finalist & Version 1 Initialization)** — all keyed permutations (`P_640`, `P_1024`, `P_1152`, `P_1280` across 128-, 192-, and 256-bit keys) and full key+nonce initializations (`TinyJAMBU-128/192/256 v2`, plus `TinyJAMBU-128 v1` for direct 1-to-1 comparison against the published UNB NIST-LWC circuit).
2. **Grain-128AEADv2 (Finalist)** — the complete 512-clock initialization (`320 INIT + 64 ADDKEY + 128 NORMAL` producing the 128-bit LFSR, 128-bit NFSR, 64-bit accumulator, and 64-bit authentication shift register) and `NORMAL`-mode 32-clock and 128-clock state-update/pre-output blocks.

Every circuit contains **`0 NOT` gates** and **`0` dead gates**, and is verified bit-for-bit against the official NIST LWC Round 3 Finalist Known Answer Tests (KATs), 256 random vectors per circuit, and a last-gate mutation control.

---

## Highlights & Prior-Art Comparison

### 1. TinyJAMBU-128 v1 Initialization vs. Published UNB NIST-LWC Circuit

Kalikinkar Mandal's UNB NIST-LWC Boolean circuit repository publishes `tinyjambu128_init_circ.txt` (CBMC-GC, Bristol format), which computes the 224-input (`key[128] || nonce[96]`) to 128-output (`state[128]`) TinyJAMBU-128 v1 initialization (`P_1024 + 3 * P_384`, 2,176 NLFSR steps). Neither `usnistgov/Circuits` nor the Bristol Fashion MPC-Circuits repository lists TinyJAMBU or Grain-128AEAD circuits.

| Circuit / Source | Basis | Total Gates | AND | XOR | XNOR | NOT (INV) | GD | AD |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Mandal UNB NIST-LWC (`tinyjambu128_init_circ.txt`, CBMC-GC) [3] | `{AND, XOR, INV}` | 11,696 | 2,118 | 8,422 | 0 | 1,156 | 277 | 50 |
| **`tinyjambu128_v1_init_min_gate` (this release)** | `{AND, XOR, XNOR}` | **10,599** (`-9.4%`) | 2,118 | 6,446 | 2,035 | **0** | **120** (`-56.7%`) | 50 |
| **`tinyjambu128_v1_init_min_gd` (this release)** | `{AND, XOR, XNOR}` | 12,990 | 2,118 | 9,269 | 1,603 | **0** | **104** (`-62.5%`) | 50 |

Key structural observations on TinyJAMBU:
- **Zero-`NOT` `XNOR` representation:** Each NLFSR step $x_{128+t} = x_t \oplus x_{t+47} \oplus \overline{(x_{t+70} \land x_{t+85})} \oplus x_{t+91} \oplus k_{t \bmod K}$ absorbs the NAND complement into a single `XNOR` gate, yielding exactly **5 gates per step** (1 `AND`, 3 `XOR`, 1 `XNOR`, 0 `NOT`) for every standalone permutation (`P_640` = 3,200 gates, `P_1024` = 5,120 gates, `P_1152` = 5,760 gates, `P_1280` = 6,400 gates).
- **Exact lag-43 AND-depth envelope:** Because the latest nonlinear tap is $x_{t+85}$ (lag $128 - 85 = 43$), the multiplicative depth across $N$ steps satisfies $\mathrm{AD} = \lceil N / 43 \rceil$ (`AD = 15` for `P_640`, `24` for `P_1024`, `27` for `P_1152`, `30` for `P_1280`), while zero-state initialization removes the first 58 degenerate `AND` gates ($x_{t+70} = 0$ for $0 \le t \le 57$), giving exactly $2176 - 58 = 2,118$ `AND` gates for v1 init and $2944 - 58 = 2,886$ `AND` gates for TinyJAMBU-128v2 init.
- **Gate-depth scaling:** In the `min_gd` variants, linear taps with lag 37 ($x_{t+91}$) are algebraically expanded across the lag-43 nonlinear boundary, bringing gate depth close to the $2 \cdot \mathrm{AD}$ fan-in-2 lower bound (`GD = 104` at `AD = 50` for v1 init — a `2.66x` reduction from Mandal's `GD = 277`; and `GD = 140` at `AD = 68` for TinyJAMBU-128v2 init).

### 2. Grain-128AEADv2 Algebraic Structure & Complexity

No published Bristol/SLP Boolean circuit baseline exists for Grain-128AEADv2 in Mandal's UNB NIST-LWC catalog, `usnistgov/Circuits`, or Bristol Fashion MPC-Circuits (and Abidin, Pohle, and Preneel [4] note that stream/NLFSR finalists such as Grain-128AEAD and TinyJAMBU fall outside SPN arithmetic-circuit S-box evaluations). Relative to direct term-by-term evaluation of the Grain-128AEADv2 specification (14 `AND` gates per clock in the NFSR feedback $F_t$ plus 6 `AND` gates per clock in the pre-output filter $h_t$, i.e., 20 `AND` gates per clock):

| Circuit | Clocks | Direct Spec `AND` Count (20/clk) | This Release `AND` | `AND` Reduction | Total Gates | NOT | GD | AD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `grain128aeadv2_step32_normal` | 32 | 640 | **546** | `-14.7%` | 1,549 | **0** | **5** | **2** |
| `grain128aeadv2_step128_normal` | 128 | 2,560 | **2,036** | `-20.5%` | 6,015 | **0** | **17** | **8** |
| `grain128aeadv2_init512_min_gate` | 512 | 10,240 | **7,642** | `-25.4%` | **23,769** | **0** | **74** | **32** |
| `grain128aeadv2_init512_min_gd` | 512 | 10,240 | **7,642** | `-25.4%` | 24,530 | **0** | **67** | **32** |

Intrinsic algebraic identities realized by these circuits:
1. **Power-of-2 quadratic gap sharing in the Grain-128AEADv2 NFSR:** The seven quadratic monomials in $F_t$ span exact power-of-2 index gaps $\{1, 2, 4, 8, 16, 32, 64\}$: $(17,18)$, $(11,13)$, $(61,65)$, $(40,48)$, $(68,84)$, $(27,59)$, $(3,67)$. Every higher-degree monomial in $F_t$ factors directly over these shifted quadratic pairs:
   - $b_{t+22} b_{t+24} b_{t+25} = b_{t+22} \land (b_{t+24} \land b_{t+25})$ (reuses gap-1 quadratic pair),
   - $b_{t+70} b_{t+78} b_{t+82} = b_{t+70} \land (b_{t+78} \land b_{t+82})$ (reuses gap-4 quadratic pair),
   - $b_{t+88} b_{t+92} b_{t+93} b_{t+95} = (b_{t+88} \land b_{t+92}) \land (b_{t+93} \land b_{t+95})$ (reuses both gap-4 and gap-2 quadratic pairs at balanced multiplicative depth 2),
   reducing the asymptotic NFSR `AND` cost from 14 to **10 `AND` gates per clock**.
2. **Factored pre-output filter $h_t$:** Writing
   $$h_t = b_{t+12} s_{t+8} \oplus s_{t+13} s_{t+20} \oplus s_{t+60} s_{t+79} \oplus b_{t+95} \land (s_{t+42} \oplus (b_{t+12} \land s_{t+94}))$$
   reduces $h_t$ from 6 to **5 `AND` gates per clock** while keeping $b_{t+95}$ (lag 33) at depth `+1` on the outer `AND`.
3. **Cross-clock linear pair sharing & constant propagation:** The linear tap pair $b_k \oplus b_{k+30}$ is shared between $F_t$ (taps $26, 56$) and $y_t$ (taps $15, 45$), saving 1 `XOR` per overlapped clock; during the 512-clock initialization, the LFSR padding $s_{96..126} = 1, s_{127} = 0$ eliminates constant `AND` terms and folds all unit constants into `XNOR` gates with `0 NOT` gates.
4. **Degree-4 parallel depth floor:** For `grain128aeadv2_step32_normal`, all 32 clocks evaluate in parallel at **`AD = 2`** (matching the degree-4 lower bound $\lceil \log_2 4 \rceil = 2$) and **`GD = 5`**.

---

## Complete Circuit Inventory (`circuits/index.json`)

### TinyJAMBU Keyed Permutations (`state[128] || key[K] -> state'[128]`)

| Circuit | Inputs | Outputs | Total | AND | XOR | XNOR | NOT | GD | AD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `tinyjambu128_p640_min_gate` | 256 | 128 | 3,200 | 640 | 1,920 | 640 | 0 | 37 | 15 |
| `tinyjambu128_p640_min_gd` | 256 | 128 | 3,309 | 640 | 2,082 | 587 | 0 | 33 | 15 |
| `tinyjambu128_p1024_min_gate` | 256 | 128 | 5,120 | 1,024 | 3,072 | 1,024 | 0 | 57 | 24 |
| `tinyjambu128_p1024_min_gd` | 256 | 128 | 5,284 | 1,024 | 3,328 | 932 | 0 | 53 | 24 |
| `tinyjambu192_p640_min_gate` | 320 | 128 | 3,200 | 640 | 1,920 | 640 | 0 | 37 | 15 |
| `tinyjambu192_p1152_min_gate` | 320 | 128 | 5,760 | 1,152 | 3,456 | 1,152 | 0 | 64 | 27 |
| `tinyjambu192_p1152_min_gd` | 320 | 128 | 5,942 | 1,152 | 3,740 | 1,050 | 0 | 59 | 27 |
| `tinyjambu256_p640_min_gate` | 384 | 128 | 3,200 | 640 | 1,920 | 640 | 0 | 37 | 15 |
| `tinyjambu256_p1280_min_gate` | 384 | 128 | 6,400 | 1,280 | 3,840 | 1,280 | 0 | 71 | 30 |
| `tinyjambu256_p1280_min_gd` | 384 | 128 | 6,605 | 1,280 | 4,162 | 1,163 | 0 | 65 | 30 |

### TinyJAMBU Initializations (`key[K] || nonce[96] -> state[128]`)

| Circuit | Inputs | Outputs | Total | AND | XOR | XNOR | NOT | GD | AD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `tinyjambu128_v1_init_min_gate` | 224 | 128 | 10,599 | 2,118 | 6,446 | 2,035 | 0 | 120 | 50 |
| `tinyjambu128_v1_init_min_gd` | 224 | 128 | 12,990 | 2,118 | 9,269 | 1,603 | 0 | 104 | 50 |
| `tinyjambu128_v2_init_min_gate` | 224 | 128 | 14,439 | 2,886 | 8,750 | 2,803 | 0 | 161 | 68 |
| `tinyjambu128_v2_init_min_gd` | 224 | 128 | 17,878 | 2,886 | 12,799 | 2,193 | 0 | 140 | 68 |
| `tinyjambu192_v2_init_min_gate` | 288 | 128 | 15,153 | 3,014 | 9,208 | 2,931 | 0 | 168 | 71 |
| `tinyjambu256_v2_init_min_gate` | 352 | 128 | 15,793 | 3,142 | 9,592 | 3,059 | 0 | 175 | 74 |

### Grain-128AEADv2 (`NORMAL` Steps & Complete 512-Clock Initialization)

| Circuit | Inputs | Outputs | Total | AND | XOR | XNOR | NOT | GD | AD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `grain128aeadv2_step32_normal` | 256 | 96 | 1,549 | 546 | 1,003 | 0 | 0 | 5 | 2 |
| `grain128aeadv2_step128_normal` | 256 | 384 | 6,015 | 2,036 | 3,979 | 0 | 0 | 17 | 8 |
| `grain128aeadv2_init512_min_gate` | 224 | 384 | 23,769 | 7,642 | 15,958 | 169 | 0 | 74 | 32 |
| `grain128aeadv2_init512_min_gd` | 224 | 384 | 24,530 | 7,642 | 16,719 | 169 | 0 | 67 | 32 |

---

## Bit Ordering & File Format

All circuits are stored in plain-text straight-line program (`.slp`) format under `circuits/` with two-input gates (`AND`, `XOR`, `XNOR`), zero `NOT` gates, and zero dead gates:
- **TinyJAMBU permutations:** `x1..x128` = `state[0..127]` (LSB-first within each little-endian 32-bit word `state[0..3]`), `x129..x(128+K)` = `key[0..K-1]` (LSB-first); `y1..y128` = updated `state[0..127]`.
- **TinyJAMBU initializations:** `x1..xK` = `key[0..K-1]`, `x(K+1)..x(K+96)` = `nonce[0..95]` (LSB-first LE); `y1..y128` = initialized `state[0..127]`.
- **Grain-128AEADv2 `step32_normal`:** `x1..x128` = `lfsr[0..127]`, `x129..x256` = `nfsr[0..127]`; `y1..y32` = new `lfsr[96..127]`, `y33..y64` = new `nfsr[96..127]`, `y65..y96` = pre-output `y[0..31]`.
- **Grain-128AEADv2 `step128_normal`:** `x1..x128` = `lfsr[0..127]`, `x129..x256` = `nfsr[0..127]`; `y1..y128` = `lfsr'[0..127]`, `y129..y256` = `nfsr'[0..127]`, `y257..y384` = pre-output `y[0..127]`.
- **Grain-128AEADv2 `init512`:** `x1..x128` = `key[0..127]` (LSB-first per byte, matching the official NIST reference specification), `x129..x224` = `nonce[0..95]` (LSB-first per byte); `y1..y128` = `lfsr[0..127]`, `y129..y256` = `nfsr[0..127]`, `y257..y320` = `auth_acc[0..63]`, `y321..y384` = `auth_sr[0..63]`.

---

## Independent Verification

Run the zero-dependency Python verifier (Python 3.8+ standard library only) and SHA-256 checksums:

```bash
sha256sum -c SHA256SUMS
python3 verify_lwc_circuits.py
```

`verify_lwc_circuits.py` independently checks all 20 circuits for:
1. Exact gate counts (`total_gates`, `and`, `xor`, `xnor`, `not == 0`), gate depth (`GD`), `AND` depth (`AD`), and zero dead gates against `circuits/index.json`.
2. Bit-for-bit functional equivalence on 256 deterministic pseudo-random vectors (including all-zero and all-one inputs) per circuit.
3. End-to-end AEAD encryption directly through the published `.slp` circuits matching official NIST LWC Round 3 Finalist KATs (`LWC_AEAD_KAT_128_96.txt`, `LWC_AEAD_KAT_192_96.txt`, `LWC_AEAD_KAT_256_96.txt`) for `TinyJAMBU-128v2`, `TinyJAMBU-192v2`, `TinyJAMBU-256v2`, and `Grain-128AEADv2`, plus the TinyJAMBU-128 v1 initialization KAT.
4. Last-gate must-fail mutation control on every circuit.

---

## References

1. Hongjun Wu and Tao Huang, *"TinyJAMBU: A Family of Lightweight Authenticated Encryption Algorithms (Version 2)"*, NIST Lightweight Cryptography Standardization Process, Finalist Submission, May 2021.
2. Martin Hell, Thomas Johansson, Willi Meier, Jonathan Sönnerup, and Hirotaka Yoshida, *"Grain-128AEADv2: A Lightweight AEAD Stream Cipher"*, NIST Lightweight Cryptography Standardization Process, Finalist Submission, May 2021.
3. Kalikinkar Mandal, *"Boolean circuits for AE cores of NIST lightweight ciphers"*, University of New Brunswick (`https://www.cs.unb.ca/~kmandal/nistlwc/lwc_circuit.html`), file `circuits/tinyjambu128_init_circ.txt`.
4. Aysajan Abidin, Erik Pohle, and Bart Preneel, *"Arithmetic Circuit Implementations of S-boxes for SKINNY and PHOTON in MPC"*, Cryptology ePrint Archive, Paper 2023/1426, 2023.
