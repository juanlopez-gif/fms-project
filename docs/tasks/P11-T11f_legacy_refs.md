# P11-T11f — Publicación de las 17 ramas legacy/* (ejecución de P11-S1b-NF1)

Fecha: 2026-12-03. Operación aditiva, sin --force.

## Precondiciones (PASO 0)
```
gh repo view juanlopez-gif/fms-project --json visibility -q .visibility -> PRIVATE
sha256sum -c --quiet SHA256SUMS (~/fms_salvage_2026-12-02) -> rc=0
ops.jsonl previo: sin push_legacy_refs
Estado previo de origin: main, candidate/audit-2026-12-02 y 7 tags (sin legacy/*)
```

## Tabla de 17 refs (repo origen, ref destino, SHA)

| Origen | Ref destino | SHA |
|---|---|---|
| M | `refs/heads/legacy/auditoria-dic02/physical` | 735ba8bcee51b20b8726189639fa83157c8a7090 |
| M | `refs/heads/legacy/auditoria-dic02/release` | aeef2db0fe465a7fccb47fdd2edbe61f561e8381 |
| M | `refs/heads/legacy/auditoria-dic02/runtime` | e91cb8eca026d8a5fa4d6429f7486f7ce7df4e3b |
| M | `refs/heads/legacy/auditoria-dic02/science` | 082a2a5946f011435cd7fa97997642dbc31f1ea3 |
| M | `refs/heads/legacy/auditoria-dic02/sim` | d9c36d039bf78fc87e42ed05eb95248cb9b1e28a |
| M | `refs/heads/legacy/auditoria-dic02/super` | 041587830d60901749b82096352b126be1d6c977 |
| M | `refs/heads/legacy/mission-bounds` | 4a62a71bfbfba8a0dbf8f2ae4b3448ea99f88e04 |
| M | `refs/heads/legacy/mission-certification` | 43d17c789f57a70ffec29dc53422f95ae42da6db |
| M | `refs/heads/legacy/mission-engine` | bfdfeeb287c9fb655059abc250e540ad715b9585 |
| M | `refs/heads/legacy/mission-next` | 40205cef8edec5e434c7bd3dc7f37210b4805e68 |
| M | `refs/heads/legacy/mission-scale` | 79f33d24d12e3e0d1d0b18c436ba5c8f34b620e0 |
| M | `refs/heads/legacy/mission-tiny` | 25591bf1863031960768dd28617a0da6dcb9211b |
| M | `refs/heads/legacy/optimization-bounds` | 203e81fe48ab1eb2ca5d24530db4c4859349f34a |
| M | `refs/heads/legacy/optimization-collision-cache` | 85796e8dff7490d508ac666837a1deb102315506 |
| P | `refs/heads/legacy/parallel-bounds` | 5c179dafbf0ec8b975e97c4dd0c5855756ec8abb |
| P | `refs/heads/legacy/parallel-layout` | 826e4d18ecdd3c45f3bdf36e69eb40025e8edf2f |
| P | `refs/heads/legacy/parallel-perf` | ceeb9acca88651f314f69f3b9286710bdc027251 |

## Puerta de publicación (PASO 2)
```
blobs > 5 MB: ninguno (rc=0)
gitleaks git --no-banner --exit-code 3 --log-opts=--all: 138 commits scanned, no leaks found (rc=0)
```

## Push (PASO 3)
```
git push origin refs/heads/legacy/*:refs/heads/legacy/*  -> rc=0
To https://github.com/juanlopez-gif/fms-project.git
 * [new branch]      legacy/auditoria-dic02/physical -> legacy/auditoria-dic02/physical
 * [new branch]      legacy/auditoria-dic02/release -> legacy/auditoria-dic02/release
 * [new branch]      legacy/auditoria-dic02/runtime -> legacy/auditoria-dic02/runtime
 * [new branch]      legacy/auditoria-dic02/science -> legacy/auditoria-dic02/science
 * [new branch]      legacy/auditoria-dic02/sim -> legacy/auditoria-dic02/sim
 * [new branch]      legacy/auditoria-dic02/super -> legacy/auditoria-dic02/super
 * [new branch]      legacy/mission-bounds -> legacy/mission-bounds
 * [new branch]      legacy/mission-certification -> legacy/mission-certification
 * [new branch]      legacy/mission-engine -> legacy/mission-engine
 * [new branch]      legacy/mission-next -> legacy/mission-next
 * [new branch]      legacy/mission-scale -> legacy/mission-scale
 * [new branch]      legacy/mission-tiny -> legacy/mission-tiny
 * [new branch]      legacy/optimization-bounds -> legacy/optimization-bounds
 * [new branch]      legacy/optimization-collision-cache -> legacy/optimization-collision-cache
 * [new branch]      legacy/parallel-bounds -> legacy/parallel-bounds
 * [new branch]      legacy/parallel-layout -> legacy/parallel-layout
 * [new branch]      legacy/parallel-perf -> legacy/parallel-perf
```

## git ls-remote origin (PASO 4)
```
cb387eb9a619bfedcb7021b2b403396e48ff5ed2	HEAD
851f0d112c8ebeea9fdce8a06b01f7aa2cbda5f8	refs/heads/candidate/audit-2026-12-02
735ba8bcee51b20b8726189639fa83157c8a7090	refs/heads/legacy/auditoria-dic02/physical
aeef2db0fe465a7fccb47fdd2edbe61f561e8381	refs/heads/legacy/auditoria-dic02/release
e91cb8eca026d8a5fa4d6429f7486f7ce7df4e3b	refs/heads/legacy/auditoria-dic02/runtime
082a2a5946f011435cd7fa97997642dbc31f1ea3	refs/heads/legacy/auditoria-dic02/science
d9c36d039bf78fc87e42ed05eb95248cb9b1e28a	refs/heads/legacy/auditoria-dic02/sim
041587830d60901749b82096352b126be1d6c977	refs/heads/legacy/auditoria-dic02/super
4a62a71bfbfba8a0dbf8f2ae4b3448ea99f88e04	refs/heads/legacy/mission-bounds
43d17c789f57a70ffec29dc53422f95ae42da6db	refs/heads/legacy/mission-certification
bfdfeeb287c9fb655059abc250e540ad715b9585	refs/heads/legacy/mission-engine
40205cef8edec5e434c7bd3dc7f37210b4805e68	refs/heads/legacy/mission-next
79f33d24d12e3e0d1d0b18c436ba5c8f34b620e0	refs/heads/legacy/mission-scale
25591bf1863031960768dd28617a0da6dcb9211b	refs/heads/legacy/mission-tiny
203e81fe48ab1eb2ca5d24530db4c4859349f34a	refs/heads/legacy/optimization-bounds
85796e8dff7490d508ac666837a1deb102315506	refs/heads/legacy/optimization-collision-cache
5c179dafbf0ec8b975e97c4dd0c5855756ec8abb	refs/heads/legacy/parallel-bounds
826e4d18ecdd3c45f3bdf36e69eb40025e8edf2f	refs/heads/legacy/parallel-layout
ceeb9acca88651f314f69f3b9286710bdc027251	refs/heads/legacy/parallel-perf
cb387eb9a619bfedcb7021b2b403396e48ff5ed2	refs/heads/main
8720f98e6816616c8b63d1a77835449561721cfb	refs/tags/candidate-corregida11
851f0d112c8ebeea9fdce8a06b01f7aa2cbda5f8	refs/tags/candidate-corregida11^{}
7b3b549970fa8749490122b26129a6d9fb40629c	refs/tags/deployed-2026-12-02
c56bc8b5c321f131d4f4c5953047c0685273884e	refs/tags/deployed-2026-12-02^{}
20c2dfd3063d8d91c5048a8856eaae01407fb2fb	refs/tags/p10-accepted
ff8f5dd169d0bdcbeaf8aa5015f262478916cefb	refs/tags/p10-accepted^{}
547ce0495ba8d75bd517b43f981b3e5bdc4f5415	refs/tags/post-p10/alvik
7de81a9b1b30b13608d1827889a56be294e396ee	refs/tags/post-p10/alvik^{}
0b5a8c7096170b838770685062ee8ac7a089978b	refs/tags/post-p10/missions
65d60f2af1a70e2130a975cde7bd83f83641e3c8	refs/tags/post-p10/missions^{}
93c52cd5c5f150c7b28f501ce43c14c2231b66bd	refs/tags/post-p10/parallel
686128f9cce66dd838dd325e27df712b0175d3d6	refs/tags/post-p10/parallel^{}
955fb5d6728063427fee79750212072128f07b68	refs/tags/post-p10/portfolio
b5b89442a6e5d293bab030c6e7bb13e1f0b4928c	refs/tags/post-p10/portfolio^{}
```

## Ramas bundle-only de D-01 §2 que NO se publican
- optimization-animation 64fcb42c29762f6797a36ef365c67c16b958ac87
- optimization-portfolio 45f713c0489e82c4018dc915fe897a587406a6f1
- parallel-layout-cache-provenance 68f42cbaa84d2dd1a414bc9666205585eeac8121
- parallel-layout-canonical 8beb17733912af9b4c35b648e92b92244be01681
